from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import jwt
import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.db.repository import InMemoryFoundationRepository, MembershipRecord
from app.main import create_app

TEST_SECRET = "test-jwt-secret-key-at-least-32-bytes-long!"


def make_token(
    user_id: UUID,
    email: str = "user@example.com",
    full_name: str = "Test User",
    expired: bool = False,
    secret: str = TEST_SECRET,
) -> str:
    now = datetime.now(UTC)
    exp = now - timedelta(minutes=5) if expired else now + timedelta(minutes=30)
    payload = {
        "sub": str(user_id),
        "aud": "authenticated",
        "email": email,
        "user_metadata": {"full_name": full_name},
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
    }
    return jwt.encode(payload, secret, algorithm="HS256")


@pytest.fixture
def test_context():
    repo = InMemoryFoundationRepository()
    settings = Settings(
        _env_file=None,
        app_env="test",
        supabase_jwt_secret=TEST_SECRET,
        cors_origins="http://localhost:3000",
    )
    app = create_app(settings=settings, foundation_repo=repo)
    with TestClient(app) as client:
        yield client, repo


def test_health_check_and_correlation_id(test_context):
    client, _ = test_context
    res = client.get("/api/v1/health", headers={"X-Correlation-ID": "req-123"})
    assert res.status_code == 200
    assert res.headers["X-Correlation-ID"] == "req-123"
    body = res.json()
    assert body["status"] == "ok"
    assert body["vision_provider"] == "mock"
    assert body["vlm_provider"] == "mock"


def test_auth_rejects_missing_invalid_and_expired_tokens(test_context):
    client, _ = test_context
    user_id = uuid4()

    # Missing
    assert client.get("/api/v1/me").status_code == 401

    # Invalid signature
    bad_token = make_token(user_id, secret="wrong-secret-key-at-least-32-bytes!!")
    assert (
        client.get("/api/v1/me", headers={"Authorization": f"Bearer {bad_token}"}).status_code
        == 401
    )

    # Expired
    expired_token = make_token(user_id, expired=True)
    res = client.get("/api/v1/me", headers={"Authorization": f"Bearer {expired_token}"})
    assert res.status_code == 401
    assert "expired" in res.json()["detail"].lower()


def test_cross_org_isolation_and_role_enforcement(test_context):
    client, repo = test_context
    user_a = uuid4()
    user_b = uuid4()
    reviewer_a = uuid4()

    headers_a = {"Authorization": f"Bearer {make_token(user_a, 'a@org.com', 'Admin A')}"}
    headers_b = {"Authorization": f"Bearer {make_token(user_b, 'b@org.com', 'Admin B')}"}
    headers_rev = {"Authorization": f"Bearer {make_token(reviewer_a, 'r@org.com', 'Reviewer A')}"}

    # User A creates Org A
    res_a = client.post(
        "/api/v1/organizations",
        json={"name": "Warehouse North", "slug": "warehouse-north", "retention_days": 30},
        headers=headers_a,
    )
    assert res_a.status_code == 201
    org_a_id = UUID(res_a.json()["id"])

    # User B creates Org B
    res_b = client.post(
        "/api/v1/organizations",
        json={"name": "Retail South", "slug": "retail-south", "retention_days": 14},
        headers=headers_b,
    )
    assert res_b.status_code == 201
    org_b_id = UUID(res_b.json()["id"])

    # Duplicate slug rejected
    dup = client.post(
        "/api/v1/organizations",
        json={"name": "Dup", "slug": "warehouse-north"},
        headers=headers_b,
    )
    assert dup.status_code == 409

    # /me returns ONLY each user's own organization
    me_a = client.get("/api/v1/me", headers=headers_a).json()
    assert [o["slug"] for o in me_a["organizations"]] == ["warehouse-north"]
    assert me_a["organizations"][0]["role"] == "admin"

    me_b = client.get("/api/v1/me", headers=headers_b).json()
    assert [o["slug"] for o in me_b["organizations"]] == ["retail-south"]

    # Cross-org isolation: User B cannot read Org A's members or audit logs
    assert (
        client.get(f"/api/v1/organizations/{org_a_id}/members", headers=headers_b).status_code
        == 403
    )
    assert (
        client.get(f"/api/v1/organizations/{org_a_id}/audit-logs", headers=headers_b).status_code
        == 403
    )
    assert (
        client.get(f"/api/v1/organizations/{org_b_id}/members", headers=headers_a).status_code
        == 403
    )

    # Reviewer in Org A can read members, cannot read admin-only audit logs
    repo.memberships[(org_a_id, reviewer_a)] = MembershipRecord(
        id=uuid4(),
        organization_id=org_a_id,
        user_id=reviewer_a,
        role="reviewer",
        full_name="Reviewer A",
    )
    assert (
        client.get(f"/api/v1/organizations/{org_a_id}/members", headers=headers_rev).status_code
        == 200
    )
    assert (
        client.get(f"/api/v1/organizations/{org_a_id}/audit-logs", headers=headers_rev).status_code
        == 403
    )

    # Admin A can read audit log containing organization.created
    logs_res = client.get(f"/api/v1/organizations/{org_a_id}/audit-logs", headers=headers_a)
    assert logs_res.status_code == 200
    assert logs_res.json()[0]["action"] == "organization.created"


def test_runtime_config_fails_fast_in_production():
    settings = Settings(
        _env_file=None,
        app_env="production",
        supabase_url="",
        supabase_service_role_key="",
    )
    with pytest.raises(RuntimeError, match="SUPABASE_URL"):
        settings.validate_for_runtime()
