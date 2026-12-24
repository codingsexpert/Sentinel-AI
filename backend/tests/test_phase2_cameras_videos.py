from __future__ import annotations

import base64
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import jwt
import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.db.operations_repo import InMemoryOperationsRepository
from app.db.repository import InMemoryFoundationRepository, MembershipRecord
from app.main import create_app

TEST_SECRET = "test-jwt-secret-key-at-least-32-bytes-long!"
VALID_MP4_HEADER = base64.b64encode(b"\x00\x00\x00\x20ftypisom\x00\x00\x02\x00").decode()
VALID_WEBM_HEADER = base64.b64encode(b"\x1a\x45\xdf\xa3\x9f\x42\x86\x81").decode()
FAKE_MP4_HEADER = base64.b64encode(b"NOT_A_REAL_VIDEO_FILE").decode()


def make_token(user_id: UUID, email: str = "admin@org.com") -> str:
    now = datetime.now(UTC)
    return jwt.encode(
        {
            "sub": str(user_id),
            "aud": "authenticated",
            "email": email,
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
    cfg = Settings(
        _env_file=None,
        app_env="test",
        supabase_jwt_secret=TEST_SECRET,
        max_upload_mb=10,
        max_video_duration_sec=60,
    )
    app = create_app(settings=cfg, foundation_repo=f_repo, operations_repo=o_repo)
    with TestClient(app) as client:
        yield client, f_repo, o_repo


def test_camera_zone_tripwire_crud_and_isolation(env):
    client, f_repo, _ = env
    admin_a, admin_b, reviewer_a = uuid4(), uuid4(), uuid4()
    ha = {"Authorization": f"Bearer {make_token(admin_a, 'a@org.com')}"}
    hb = {"Authorization": f"Bearer {make_token(admin_b, 'b@org.com')}"}
    hr = {"Authorization": f"Bearer {make_token(reviewer_a, 'r@org.com')}"}

    org_a = client.post(
        "/api/v1/organizations", json={"name": "Org A", "slug": "org-a"}, headers=ha
    ).json()["id"]
    f_repo.memberships[(UUID(org_a), reviewer_a)] = MembershipRecord(
        id=uuid4(), organization_id=UUID(org_a), user_id=reviewer_a, role="reviewer"
    )

    # Admin A creates camera; Reviewer cannot
    assert (
        client.post(
            "/api/v1/cameras",
            json={"organization_id": org_a, "name": "Gate 1"},
            headers=hr,
        ).status_code
        == 403
    )
    cam_res = client.post(
        "/api/v1/cameras",
        json={
            "organization_id": org_a,
            "name": "Warehouse Gate A",
            "location_label": "North Dock",
            "source_type": "upload",
            "credential_reference": "vault://cam-a",
        },
        headers=ha,
    )
    assert cam_res.status_code == 201
    cam = cam_res.json()
    assert cam["has_credential_ref"] is True
    assert "credential_reference" not in cam  # never leak secret reference string

    cam_id = cam["id"]

    # Cross-org denied
    assert client.get(f"/api/v1/cameras/{cam_id}", headers=hb).status_code == 403

    # Reviewer can read
    assert client.get(f"/api/v1/cameras/{cam_id}", headers=hr).status_code == 200

    # Invalid polygon (<3 points) and invalid tripwire (3 points) rejected
    assert (
        client.post(
            f"/api/v1/cameras/{cam_id}/zones",
            json={
                "name": "Bad Poly",
                "shape_type": "polygon",
                "coordinates": [{"x": 0.1, "y": 0.1}, {"x": 0.5, "y": 0.5}],
            },
            headers=ha,
        ).status_code
        == 422
    )
    assert (
        client.post(
            f"/api/v1/cameras/{cam_id}/zones",
            json={
                "name": "Bad Wire",
                "shape_type": "tripwire",
                "coordinates": [
                    {"x": 0.1, "y": 0.1},
                    {"x": 0.5, "y": 0.5},
                    {"x": 0.9, "y": 0.9},
                ],
            },
            headers=ha,
        ).status_code
        == 422
    )

    # Valid polygon + rule
    zone_res = client.post(
        f"/api/v1/cameras/{cam_id}/zones",
        json={
            "name": "Restricted Bay",
            "shape_type": "polygon",
            "zone_type": "restricted",
            "coordinates": [
                {"x": 0.2, "y": 0.4},
                {"x": 0.8, "y": 0.4},
                {"x": 0.8, "y": 0.9},
                {"x": 0.2, "y": 0.9},
            ],
        },
        headers=ha,
    )
    assert zone_res.status_code == 201
    zone_id = zone_res.json()["id"]

    rule_res = client.post(
        f"/api/v1/cameras/{cam_id}/rules",
        json={
            "zone_id": zone_id,
            "name": "After-hours entry",
            "rule_type": "restricted_zone_entry",
            "configuration": {"min_dwell_seconds": 2.0, "cooldown_seconds": 45.0},
        },
        headers=ha,
    )
    assert rule_res.status_code == 201


def test_video_magic_bytes_idempotency_sse_and_cancel(env):
    client, _, _ = env
    admin = uuid4()
    headers = {"Authorization": f"Bearer {make_token(admin)}"}
    org_id = client.post(
        "/api/v1/organizations", json={"name": "Demo Ops", "slug": "demo-ops"}, headers=headers
    ).json()["id"]

    # Fake MP4 rejected by magic-byte check
    bad = client.post(
        "/api/v1/videos/upload-url",
        json={
            "organization_id": org_id,
            "filename": "spoofed.mp4",
            "media_type": "video/mp4",
            "file_size_bytes": 1024,
            "header_bytes_b64": FAKE_MP4_HEADER,
        },
        headers=headers,
    )
    assert bad.status_code == 400
    assert "ftyp" in bad.json()["detail"].lower()

    # Valid WebM accepted
    webm = client.post(
        "/api/v1/videos/upload-url",
        json={
            "organization_id": org_id,
            "filename": "dock.webm",
            "media_type": "video/webm",
            "file_size_bytes": 2048,
            "header_bytes_b64": VALID_WEBM_HEADER,
        },
        headers=headers,
    )
    assert webm.status_code == 201

    # Oversized upload rejected
    big = client.post(
        "/api/v1/videos/upload-url",
        json={
            "organization_id": org_id,
            "filename": "huge.mp4",
            "media_type": "video/mp4",
            "file_size_bytes": 20 * 1024 * 1024,
            "header_bytes_b64": VALID_MP4_HEADER,
        },
        headers=headers,
    )
    assert big.status_code == 413

    # Valid MP4 upload + complete + duration validation
    up = client.post(
        "/api/v1/videos/upload-url",
        json={
            "organization_id": org_id,
            "filename": "../warehouse clip.mp4",
            "media_type": "video/mp4",
            "file_size_bytes": 4096,
            "header_bytes_b64": VALID_MP4_HEADER,
        },
        headers=headers,
    )
    assert up.status_code == 201
    vid = up.json()["video_id"]
    assert ".." not in up.json()["storage_path"]

    too_long = client.post(
        f"/api/v1/videos/{vid}/complete",
        json={"duration_seconds": 120.0},
        headers=headers,
    )
    assert too_long.status_code == 400

    ok = client.post(
        f"/api/v1/videos/{vid}/complete",
        json={"duration_seconds": 25.0, "fps": 30.0, "width": 1280, "height": 720},
        headers=headers,
    )
    assert ok.status_code == 200

    # Idempotent analyze returns same job_id
    j1 = client.post(
        f"/api/v1/videos/{vid}/analyze",
        headers={**headers, "Idempotency-Key": "run-001"},
    )
    j2 = client.post(
        f"/api/v1/videos/{vid}/analyze",
        headers={**headers, "Idempotency-Key": "run-001"},
    )
    assert j1.status_code == 202 and j2.status_code == 202
    assert j1.json()["job_id"] == j2.json()["job_id"]
    assert j1.json()["deduplicated"] is False
    assert j2.json()["deduplicated"] is True

    job_id = j1.json()["job_id"]

    # SSE stream emits stage event
    sse = client.get(f"/api/v1/jobs/{job_id}/stream", headers=headers)
    assert sse.status_code == 200
    assert "text/event-stream" in sse.headers["content-type"]
    assert "event: stage" in sse.text
    assert '"stage": "validating"' in sse.text

    # Cancel transitions queued -> cancelled
    cancelled = client.post(f"/api/v1/jobs/{job_id}/cancel", headers=headers)
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"
