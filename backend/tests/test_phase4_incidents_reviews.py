from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import jwt
import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.db.incidents_repo import (
    IncidentEvidenceRecord,
    IncidentRecord,
    InMemoryIncidentsRepository,
)
from app.db.operations_repo import InMemoryOperationsRepository
from app.db.repository import InMemoryFoundationRepository, MembershipRecord
from app.main import create_app

TEST_SECRET = "test-jwt-secret-key-at-least-32-bytes-long!"


def make_token(user_id: UUID) -> str:
    now = datetime.now(UTC)
    return jwt.encode(
        {
            "sub": str(user_id),
            "aud": "authenticated",
            "iat": int(now.timestamp()),
            "exp": int((now + timedelta(minutes=30)).timestamp()),
        },
        TEST_SECRET,
        algorithm="HS256",
    )


@pytest.fixture
def env():
    f_repo = InMemoryFoundationRepository()
    o_repo = InMemoryOperationsRepository()
    i_repo = InMemoryIncidentsRepository()
    cfg = Settings(_env_file=None, app_env="test", supabase_jwt_secret=TEST_SECRET)
    app = create_app(
        settings=cfg,
        foundation_repo=f_repo,
        operations_repo=o_repo,
        incidents_repo=i_repo,
    )
    with TestClient(app) as client:
        yield client, f_repo, i_repo


def test_review_workflow_audit_and_false_positive_analytics(env):
    client, f_repo, i_repo = env
    admin, reviewer, outsider = uuid4(), uuid4(), uuid4()
    ha = {"Authorization": f"Bearer {make_token(admin)}"}
    hr = {"Authorization": f"Bearer {make_token(reviewer)}"}
    ho = {"Authorization": f"Bearer {make_token(outsider)}"}

    org_id = UUID(
        client.post(
            "/api/v1/organizations", json={"name": "Ops", "slug": "ops-1"}, headers=ha
        ).json()["id"]
    )
    f_repo.memberships[(org_id, reviewer)] = MembershipRecord(
        id=uuid4(), organization_id=org_id, user_id=reviewer, role="reviewer"
    )

    inc1 = IncidentRecord(
        id=uuid4(),
        organization_id=org_id,
        incident_type="restricted_zone_entry",
        severity="high",
        dedupe_key="cam1:r1:z1",
        started_at_ms=4000,
        ended_at_ms=8500,
        summary="Person lingered in Zone A for 4.5s.",
        confidence=0.82,
    )
    inc2 = IncidentRecord(
        id=uuid4(),
        organization_id=org_id,
        incident_type="restricted_zone_entry",
        severity="medium",
        dedupe_key="cam1:r1:z1-b",
        started_at_ms=14000,
        ended_at_ms=16000,
        summary="Possible shadow trigger.",
        confidence=0.48,
    )
    inc3 = IncidentRecord(
        id=uuid4(),
        organization_id=org_id,
        incident_type="restricted_zone_entry",
        severity="low",
        dedupe_key="cam1:r1:z1-c",
        started_at_ms=22000,
        ended_at_ms=23500,
        summary="Headlight reflection.",
        confidence=0.42,
    )
    i_repo.incidents[inc1.id] = inc1
    i_repo.incidents[inc2.id] = inc2
    i_repo.incidents[inc3.id] = inc3
    i_repo.evidence[inc1.id] = [
        IncidentEvidenceRecord(
            id=uuid4(),
            incident_id=inc1.id,
            organization_id=org_id,
            evidence_type="storyboard",
            storage_path=f"{org_id}/incidents/{inc1.id}/storyboard.jpg",
            timestamp_offset_ms=4000,
        )
    ]

    # Outsider cannot read incidents or evidence
    assert client.get(f"/api/v1/incidents/{inc1.id}", headers=ho).status_code == 403
    assert client.get(f"/api/v1/incidents/{inc1.id}/evidence", headers=ho).status_code == 403

    # Reviewer reads signed evidence URL
    ev = client.get(f"/api/v1/incidents/{inc1.id}/evidence", headers=hr)
    assert ev.status_code == 200
    assert "ttl=900" in ev.json()[0]["signed_url"]

    # Dismiss without reason rejected
    assert (
        client.post(
            f"/api/v1/incidents/{inc2.id}/review",
            json={"decision": "dismissed"},
            headers=hr,
        ).status_code
        == 422
    )

    # Confirm inc1, dismiss inc2 & inc3 as shadow_glare
    assert (
        client.post(
            f"/api/v1/incidents/{inc1.id}/review",
            json={"decision": "confirmed", "notes": "Verified entry."},
            headers=hr,
        ).status_code
        == 201
    )
    assert (
        client.post(
            f"/api/v1/incidents/{inc2.id}/review",
            json={"decision": "dismissed", "dismiss_reason": "shadow_glare"},
            headers=hr,
        ).status_code
        == 201
    )
    assert (
        client.post(
            f"/api/v1/incidents/{inc3.id}/review",
            json={"decision": "dismissed", "dismiss_reason": "shadow_glare"},
            headers=hr,
        ).status_code
        == 201
    )

    # Check FP analytics & tuning hint
    fp = client.get(f"/api/v1/analytics/false-positives?organization_id={org_id}", headers=hr)
    assert fp.status_code == 200
    body = fp.json()
    assert body["confirmed_count"] == 1
    assert body["dismissed_count"] == 2
    assert body["precision_estimate"] == pytest.approx(0.3333, rel=1e-3)
    assert any("shadow_glare" in hint for hint in body["tuning_hints"])

    # Audit log contains 3 review events
    audits = client.get(f"/api/v1/organizations/{org_id}/audit-logs", headers=ha).json()
    assert sum(1 for a in audits if a["action"] == "incident.reviewed") == 3
