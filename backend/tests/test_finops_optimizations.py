from __future__ import annotations

import asyncio
import io
from datetime import UTC, datetime

import httpx
from PIL import Image

from app.rag.gemini_embeddings import (
    clear_embedding_cache,
    embed_text_gemini,
    should_skip_reranker,
)
from app.video.roi_crop import crop_zone_with_margin
from app.vlm.budget import compute_dhash64
from app.vlm.finops import (
    build_batch_request_line,
    build_context_cache_payload,
    is_within_active_hours,
)


def _make_jpeg(width: int = 640, height: int = 360, color: tuple[int, int, int] = (40, 80, 120)):
    buf = io.BytesIO()
    Image.new("RGB", (width, height), color=color).save(buf, format="JPEG", quality=80)
    return buf.getvalue()


def test_embedding_cache_avoids_duplicate_http_call(monkeypatch) -> None:
    clear_embedding_cache()
    calls = {"count": 0}

    class _FakeResp:
        status_code = 200

        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict:
            return {"embedding": {"values": [0.1] * 768}}

    class _FakeClient:
        async def post(self, url: str, headers: dict, json: dict) -> _FakeResp:  # noqa: A002
            calls["count"] += 1
            assert headers.get("x-goog-api-key") == "test-key"
            assert json["outputDimensionality"] == 768
            return _FakeResp()

    monkeypatch.setattr("app.rag.gemini_embeddings._get_client", lambda: _FakeClient())

    async def _run() -> None:
        v1, hit1 = await embed_text_gemini(text="SOP-104  Restricted Zone", api_key="test-key")
        v2, hit2 = await embed_text_gemini(text="sop-104 restricted zone", api_key="test-key")
        assert len(v1) == 768
        assert v1 == v2
        assert hit1 is False
        assert hit2 is True
        assert calls["count"] == 1

    asyncio.run(_run())
    clear_embedding_cache()


def test_should_skip_reranker_cases() -> None:
    assert should_skip_reranker([]) == "single_candidate"
    assert should_skip_reranker([{"rrf_score": 0.03}]) == "single_candidate"
    assert (
        should_skip_reranker([{"rrf_score": 0.03}, {"rrf_score": 0.0}]) == "clear_rrf_winner"
    )
    assert (
        should_skip_reranker([{"rrf_score": 0.032}, {"rrf_score": 0.020}], dominance_ratio=1.25)
        == "score_gap_1.60x"
    )
    assert (
        should_skip_reranker([{"rrf_score": 0.030}, {"rrf_score": 0.028}], dominance_ratio=1.25)
        is None
    )


def test_crop_zone_with_margin_shrinks_and_clamps() -> None:
    raw = _make_jpeg(800, 450)
    cropped = crop_zone_with_margin(
        raw,
        x1=0.25,
        y1=0.20,
        x2=0.75,
        y2=0.80,
        margin_pct=0.20,
        max_width=400,
    )
    with Image.open(io.BytesIO(cropped)) as img:
        assert img.width == 400
        assert img.height < 450

    # Extreme out-of-bounds margins clamp cleanly without crashing
    clamped = crop_zone_with_margin(raw, x1=0.0, y1=0.0, x2=1.0, y2=1.0, margin_pct=0.5)
    with Image.open(io.BytesIO(clamped)) as img2:
        assert img2.width <= 512

    # Invalid bytes safely fall back to input
    assert crop_zone_with_margin(b"not-an-image", x1=0.2, y1=0.2, x2=0.8, y2=0.8) == b"not-an-image"


def test_is_within_active_hours_daytime_overnight_and_disabled() -> None:
    assert (
        is_within_active_hours(
            datetime(2026, 1, 1, 12, 0, tzinfo=UTC), start_hour_utc=None, end_hour_utc=None
        )
        is True
    )
    assert (
        is_within_active_hours(
            datetime(2026, 1, 1, 10, 0, tzinfo=UTC), start_hour_utc=9, end_hour_utc=17
        )
        is True
    )
    assert (
        is_within_active_hours(
            datetime(2026, 1, 1, 18, 0, tzinfo=UTC), start_hour_utc=9, end_hour_utc=17
        )
        is False
    )
    # Overnight window: 22:00 -> 06:00 UTC
    assert (
        is_within_active_hours(
            datetime(2026, 1, 1, 23, 30, tzinfo=UTC), start_hour_utc=22, end_hour_utc=6
        )
        is True
    )
    assert (
        is_within_active_hours(
            datetime(2026, 1, 1, 3, 15, tzinfo=UTC), start_hour_utc=22, end_hour_utc=6
        )
        is True
    )
    assert (
        is_within_active_hours(
            datetime(2026, 1, 1, 14, 0, tzinfo=UTC), start_hour_utc=22, end_hour_utc=6
        )
        is False
    )


def test_finops_batch_and_context_cache_payloads() -> None:
    raw = _make_jpeg(64, 64)
    line = build_batch_request_line(
        custom_id="clip-1",
        image_bytes=raw,
        mime_type="image/jpeg",
        prompt="Summarize visible objects.",
    )
    assert line["key"] == "clip-1"
    assert line["request"]["generationConfig"]["mediaResolution"] == "MEDIA_RESOLUTION_LOW"
    assert line["request"]["contents"][0]["parts"][1]["inline_data"]["mime_type"] == "image/jpeg"

    ctx = build_context_cache_payload(
        model_name="gemini-3.5-flash-lite",
        system_instruction="Be objective.",
        policy_corpus="SOP-104 restricted 22:00-06:00 UTC.",
        ttl_seconds=1800,
    )
    assert ctx["model"] == "models/gemini-3.5-flash-lite"
    assert ctx["ttl"] == "1800s"


def test_dhash64_no_pillow_deprecation() -> None:
    # Ensure compute_dhash64 works cleanly with Pillow 13 get_flattened_data()
    h = compute_dhash64(_make_jpeg(128, 72))
    assert isinstance(h, int)
    assert isinstance(httpx.Limits(max_connections=1), httpx.Limits)


def test_live_route_rate_limit_payload_cap_and_escalation_lock(monkeypatch) -> None:
    import base64

    from fastapi.testclient import TestClient

    from app.api.routes import live as live_route
    from app.core.config import Settings
    from app.main import create_app
    from app.vlm.gemini import LiveGeminiResult, LiveSnapshotAnalysisSchema

    captured_allow: list[bool] = []

    async def _fake_tiered(**kwargs):
        captured_allow.append(bool(kwargs.get("allow_escalation")))
        return LiveGeminiResult(
            provider="gemini",
            model_name="gemini-3.5-flash-lite",
            prompt_version="test",
            analysis=LiveSnapshotAnalysisSchema(summary="Objective test scene."),
            input_tokens=300,
            output_tokens=40,
            latency_ms=100.0,
            estimated_cost_usd=0.000046,
        )

    monkeypatch.setattr(live_route, "analyze_snapshot_tiered", _fake_tiered)
    live_route._live_ip_limiter._buckets.clear()
    live_route._live_global_limiter._buckets.clear()
    live_route._response_cache._store.clear()

    cfg = Settings(
        _env_file=None,
        app_env="test",
        vlm_provider="gemini",
        vlm_api_key="test-key",
        vlm_model_name="gemini-3.5-flash-lite",
        vlm_daily_budget_usd=0.05,
        vlm_allow_escalation=False,
    )
    app = create_app(settings=cfg)
    small_jpeg = base64.b64encode(_make_jpeg(64, 64)).decode()
    oversized = base64.b64encode(b"\xff\xd8\xff\xe0" + b"\x00" * (760 * 1024)).decode()

    with TestClient(app) as client:
        # 1. Server-side vlm_allow_escalation=False overrides client request True
        r1 = client.post(
            "/api/v1/live/analyze-snapshot",
            headers={"x-forwarded-for": "10.0.0.1"},
            json={"image_base64": small_jpeg, "mime_type": "image/jpeg", "allow_escalation": True},
        )
        assert r1.status_code == 200
        assert captured_allow == [False]

        # 2. Payload > 750 KB rejected with HTTP 413
        r_big = client.post(
            "/api/v1/live/analyze-snapshot",
            headers={"x-forwarded-for": "10.0.0.2"},
            json={"image_base64": oversized, "mime_type": "image/jpeg"},
        )
        assert r_big.status_code == 413

        # 3. Per-IP rate limit blocks after 6 calls/min
        for _ in range(5):
            r = client.post(
                "/api/v1/live/analyze-snapshot",
                headers={"x-forwarded-for": "10.0.0.1"},
                json={"image_base64": small_jpeg, "mime_type": "image/jpeg"},
            )
            assert r.status_code == 200
        r_limited = client.post(
            "/api/v1/live/analyze-snapshot",
            headers={"x-forwarded-for": "10.0.0.1"},
            json={"image_base64": small_jpeg, "mime_type": "image/jpeg"},
        )
        assert r_limited.status_code == 429

    live_route._live_ip_limiter._buckets.clear()
    live_route._live_global_limiter._buckets.clear()


def test_zero_daily_budget_acts_as_kill_switch() -> None:
    from app.vlm.budget import DailyBudgetGuard

    guard = DailyBudgetGuard(daily_budget_usd=0.0)
    assert guard.has_budget() is False
