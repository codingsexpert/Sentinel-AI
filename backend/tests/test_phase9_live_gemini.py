from __future__ import annotations

import base64

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app

VALID_JPEG_B64 = base64.b64encode(b"\xff\xd8\xff\xe0\x00\x10JFIF" + b"\x00" * 32).decode()
FAKE_IMG_B64 = base64.b64encode(b"NOT_A_REAL_JPEG_IMAGE_DATA").decode()


def test_live_snapshot_validation_and_mock_fallback():
    cfg = Settings(_env_file=None, app_env="test", vlm_provider="mock", vlm_api_key="")
    app = create_app(settings=cfg)
    with TestClient(app) as client:
        # Reject fake JPEG bytes
        bad = client.post(
            "/api/v1/live/analyze-snapshot",
            json={"image_base64": FAKE_IMG_B64, "mime_type": "image/jpeg"},
        )
        assert bad.status_code == 400
        assert "jpeg" in bad.json()["detail"].lower()

        # Valid JPEG falls back honestly to mock when no key set
        ok = client.post(
            "/api/v1/live/analyze-snapshot",
            json={"image_base64": VALID_JPEG_B64, "mime_type": "image/jpeg"},
        )
        assert ok.status_code == 200
        body = ok.json()
        assert body["provider"] == "mock"
        assert body["analysis"]["recommended_review"] == "human_review_required"


def test_live_snapshot_calls_gemini_adapter_and_enforces_safety_filter(monkeypatch):
    from app.api.routes import live as live_route
    from app.vlm.gemini import LiveGeminiResult, LiveSnapshotAnalysisSchema

    async def fake_gemini(**_kwargs):
        return LiveGeminiResult(
            provider="gemini",
            model_name="gemini-2.5-flash",
            prompt_version="v1.0.0-live-gemini",
            analysis=LiveSnapshotAnalysisSchema(
                summary="A person entered with criminal intent.",
                visible_objects=["person"],
                observations=["Person visible near doorway."],
                uncertainties=["Single frame only."],
                scene_lighting="good",
            ),
            input_tokens=310,
            output_tokens=90,
            latency_ms=420.5,
            estimated_cost_usd=0.000318,
        )

    monkeypatch.setattr(live_route, "analyze_snapshot_with_gemini", fake_gemini)
    cfg = Settings(
        _env_file=None,
        app_env="test",
        vlm_provider="gemini",
        vlm_api_key="test-key",
        vlm_model_name="gemini-2.5-flash",
    )
    app = create_app(settings=cfg)
    with TestClient(app) as client:
        res = client.post(
            "/api/v1/live/analyze-snapshot",
            json={"image_base64": VALID_JPEG_B64, "mime_type": "image/jpeg"},
        )
        assert res.status_code == 200
        body = res.json()
        assert body["provider"] == "gemini"
        assert body["safety_checked"] is False
        assert "redacted" in body["analysis"]["summary"].lower()
        assert body["input_tokens"] == 310
        assert pytest.approx(body["estimated_cost_usd"], rel=1e-4) == 0.000318
