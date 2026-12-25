from __future__ import annotations

import asyncio

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.infra.queue import publish_async_job
from app.infra.redis_store import (
    redis_add_daily_spend,
    redis_cache_get,
    redis_cache_set,
    redis_check_rate_limit,
)
from app.infra.tracing import RequestTracer, parse_traceparent
from app.main import create_app
from app.observability.prompt_registry import clear_prompt_cache, get_managed_system_prompt
from app.vlm.gateway import analyze_with_fallback_gateway
from app.vlm.gemini import LiveGeminiResult, LiveSnapshotAnalysisSchema


def test_fallback_gateway_fails_over_on_503() -> None:
    calls: list[str] = []

    async def _flaky_runner(**kwargs):
        model = kwargs["primary_model"]
        calls.append(model)
        if model == "gemini-3.5-flash-lite":
            raise RuntimeError("Gemini API HTTP 503: UNAVAILABLE")
        return LiveGeminiResult(
            provider="gemini",
            model_name=model,
            prompt_version="test",
            analysis=LiveSnapshotAnalysisSchema(summary="Fallback model succeeded."),
            input_tokens=300,
            output_tokens=50,
            latency_ms=120.0,
            estimated_cost_usd=0.00005,
        )

    async def _run() -> None:
        gw = await analyze_with_fallback_gateway(
            image_bytes=b"img",
            mime_type="image/jpeg",
            zone_name="Zone A",
            trigger_reason="test",
            api_key="test-key",
            primary_model="gemini-3.5-flash-lite",
            fallback_models=("gemini-2.5-flash-lite",),
            max_retries_per_model=1,
            tiered_fn=_flaky_runner,
        )
        assert gw.fallback_used is True
        assert gw.result.model_name == "gemini-2.5-flash-lite"
        assert calls == [
            "gemini-3.5-flash-lite",
            "gemini-3.5-flash-lite",
            "gemini-2.5-flash-lite",
        ]

    asyncio.run(_run())


def test_redis_store_rest_and_unconfigured_fallback(monkeypatch) -> None:
    empty_cfg = Settings(_env_file=None, app_env="test")

    async def _run_empty() -> None:
        assert await redis_check_rate_limit(empty_cfg, key="ip", max_requests=5) is None
        assert await redis_add_daily_spend(empty_cfg, cost_usd=0.01) is None
        assert await redis_cache_get(empty_cfg, "k") is None
        assert await redis_cache_set(empty_cfg, "k", {"a": 1}) is False

    asyncio.run(_run_empty())

    cfg = Settings(
        _env_file=None,
        app_env="test",
        upstash_redis_rest_url="https://example.upstash.io",
        upstash_redis_rest_token="tok",
    )

    class _FakeResp:
        def __init__(self, result):
            self.status_code = 200
            self._result = result

        def json(self):
            return {"result": self._result}

    sent: list[list] = []

    class _FakeClient:
        async def post(self, url, headers, json):  # noqa: A002
            sent.append(json)
            cmd = json[0]
            if cmd == "INCR":
                return _FakeResp(1)
            if cmd == "INCRBYFLOAT":
                return _FakeResp("0.0025")
            if cmd == "SET":
                return _FakeResp("OK")
            if cmd == "GET":
                return _FakeResp('{"ok": true}')
            return _FakeResp(1)

    monkeypatch.setattr("app.infra.redis_store._get_client", lambda: _FakeClient())

    async def _run_live() -> None:
        assert await redis_check_rate_limit(cfg, key="ip", max_requests=5) is True
        assert await redis_add_daily_spend(cfg, cost_usd=0.0025) == 0.0025
        assert await redis_cache_set(cfg, "k", {"ok": True}) is True
        assert await redis_cache_get(cfg, "k") == {"ok": True}

    asyncio.run(_run_live())
    assert any(c[0] == "EXPIRE" for c in sent)


def test_qstash_publisher_and_dedupe_header(monkeypatch) -> None:
    empty_cfg = Settings(_env_file=None, app_env="test")

    async def _run_empty() -> None:
        res = await publish_async_job(empty_cfg, destination_url="https://x.app/job", payload={})
        assert res["queued"] is False

    asyncio.run(_run_empty())

    cfg = Settings(
        _env_file=None,
        app_env="test",
        qstash_url="https://qstash.upstash.io",
        qstash_token="tok",
    )
    seen_headers: dict = {}

    class _FakeResp:
        status_code = 202
        content = b'{"messageId":"msg_123"}'

        def json(self):
            return {"messageId": "msg_123"}

    class _FakeClient:
        async def post(self, url, headers, json):  # noqa: A002
            seen_headers.update(headers)
            return _FakeResp()

    monkeypatch.setattr("app.infra.queue._get_client", lambda: _FakeClient())

    async def _run_live() -> None:
        res = await publish_async_job(
            cfg,
            destination_url="https://example.app/api/v1/worker",
            payload={"video_id": "v1"},
            deduplication_id="job-v1",
        )
        assert res == {"queued": True, "mode": "upstash_qstash", "message_id": "msg_123"}

    asyncio.run(_run_live())
    assert seen_headers["Upstash-Deduplication-Id"] == "job-v1"


def test_prompt_registry_and_w3c_tracer() -> None:
    clear_prompt_cache()
    cfg = Settings(_env_file=None, app_env="test")

    async def _run() -> None:
        p = await get_managed_system_prompt(cfg)
        assert p.source == "local"
        assert "Describe ONLY visible facts" in p.text

    asyncio.run(_run())

    tid = parse_traceparent("00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01")
    assert tid == "4bf92f3577b34da6a3ce929d0e0e4736"
    assert len(parse_traceparent("invalid")) == 32

    tracer = RequestTracer(trace_id=tid)
    with tracer.span("roi_crop"):
        pass
    assert "roi_crop;dur=" in tracer.to_server_timing_header()


def test_infra_status_endpoint_exposes_no_secrets() -> None:
    cfg = Settings(
        _env_file=None,
        app_env="test",
        vlm_api_key="super-secret-value",
        upstash_redis_rest_token="redis-secret-value",
    )
    app = create_app(settings=cfg)
    with TestClient(app) as client:
        resp = client.get("/api/v1/infra/status")
        assert resp.status_code == 200
        text = resp.text
        assert "super-secret-value" not in text
        assert "redis-secret-value" not in text
        body = resp.json()
        assert body["model_gateway"]["fallback_model"] == "gemini-2.5-flash-lite"
        assert body["ci_eval_gate"] == ".github/workflows/ci-eval-gate.yml"
        assert body["gpu_worker_spec"] == "backend/infra/modal_yolo_worker.py"
