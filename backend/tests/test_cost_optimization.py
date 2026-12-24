from __future__ import annotations

import base64

import pytest
from fastapi.testclient import TestClient

from app.api.routes import live as live_route
from app.core.config import Settings
from app.main import create_app
from app.vlm.budget import DailyBudgetGuard, VlmResponseCache
from app.vlm.gemini import LiveGeminiResult, LiveSnapshotAnalysisSchema, estimate_gemini_cost

VALID_JPEG_B64 = base64.b64encode(b"\xff\xd8\xff\xe0\x00\x10JFIF" + b"\x00" * 32).decode()


def test_flash_lite_is_significantly_cheaper_than_flash():
    lite_cost = estimate_gemini_cost("gemini-2.5-flash-lite", 1000, 300)
    flash_cost = estimate_gemini_cost("gemini-2.5-flash", 1000, 300)
    assert lite_cost < flash_cost / 3.0


def test_cache_dedupe_saves_vlm_call_and_budget_guard_blocks_over_limit(monkeypatch):
    call_counter = {"count": 0}

    async def fake_gemini(**_kwargs):
        call_counter["count"] += 1
        return LiveGeminiResult(
            provider="gemini",
            model_name="gemini-2.5-flash-lite",
            prompt_version="v1.1.0-cost-opt-gemini",
            analysis=LiveSnapshotAnalysisSchema(
                summary="One person visible inside the room.",
                visible_objects=["person"],
                observations=["Person standing near desk."],
                uncertainties=["Single frame."],
                scene_lighting="good",
            ),
            input_tokens=300,
            output_tokens=80,
            latency_ms=190.0,
            estimated_cost_usd=0.0005,
        )

    # Fresh isolated cache + tight budget ($0.0004 < single call $0.0005)
    monkeypatch.setattr(live_route, "analyze_snapshot_with_gemini", fake_gemini)
    monkeypatch.setattr(
        live_route, "_response_cache", VlmResponseCache(max_entries=8, ttl_seconds=60)
    )
    monkeypatch.setattr(live_route, "_budget_guard", DailyBudgetGuard(daily_budget_usd=0.0004))

    cfg = Settings(
        _env_file=None,
        app_env="test",
        vlm_provider="gemini",
        vlm_api_key="test-key",
        vlm_model_name="gemini-2.5-flash-lite",
        vlm_daily_budget_usd=0.0004,
    )
    app = create_app(settings=cfg)
    with TestClient(app) as client:
        # 1st call runs Gemini (cost 0.0005 >= budget 0.0004)
        r1 = client.post(
            "/api/v1/live/analyze-snapshot",
            json={"image_base64": VALID_JPEG_B64, "mime_type": "image/jpeg", "zone_name": "Desk"},
        )
        assert r1.status_code == 200
        assert r1.json()["cache_hit"] is False
        assert call_counter["count"] == 1

        # 2nd identical frame hits cache at $0.00 even when budget is full!
        r2 = client.post(
            "/api/v1/live/analyze-snapshot",
            json={"image_base64": VALID_JPEG_B64, "mime_type": "image/jpeg", "zone_name": "Desk"},
        )
        assert r2.status_code == 200
        assert r2.json()["cache_hit"] is True
        assert r2.json()["estimated_cost_usd"] == 0.0
        assert call_counter["count"] == 1

        # 3rd *new* frame is blocked by daily budget circuit-breaker (HTTP 429)
        r3 = client.post(
            "/api/v1/live/analyze-snapshot",
            json={"image_base64": VALID_JPEG_B64, "mime_type": "image/jpeg", "zone_name": "Door"},
        )
        assert r3.status_code == 429
        assert "budget" in r3.json()["detail"].lower()

        stats = client.get("/api/v1/live/cost-stats").json()
        assert stats["calls"] == 1
        assert stats["cache_hits"] == 1
        assert pytest.approx(stats["total_cost_usd"], rel=1e-4) == 0.0005
        assert pytest.approx(stats["saved_cost_usd"], rel=1e-4) == 0.0005
