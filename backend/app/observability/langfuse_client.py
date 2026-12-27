from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

import httpx

from app.core.config import Settings
from app.core.logging import get_logger

logger = get_logger(__name__)

_langfuse_client: httpx.AsyncClient | None = None


def _get_client() -> httpx.AsyncClient:
    global _langfuse_client
    if _langfuse_client is None or _langfuse_client.is_closed:
        _langfuse_client = httpx.AsyncClient(
            timeout=8.0,
            limits=httpx.Limits(max_connections=8, max_keepalive_connections=4),
        )
    return _langfuse_client


async def close_langfuse_client() -> None:
    global _langfuse_client
    if _langfuse_client is not None and not _langfuse_client.is_closed:
        await _langfuse_client.aclose()
        _langfuse_client = None


def is_langfuse_configured(settings: Settings) -> bool:
    return bool(
        settings.langfuse_public_key
        and settings.langfuse_secret_key
        and settings.langfuse_host
    )


def build_trace_batch(
    *,
    trace_id: str,
    name: str,
    model_name: str,
    input_summary: dict,
    output_summary: dict,
    input_tokens: int,
    output_tokens: int,
    cost_usd: float,
    latency_ms: float,
    metadata: dict | None = None,
) -> dict:
    """Build a Langfuse ingestion batch payload (never includes raw images or secrets)."""
    now = datetime.now(UTC).isoformat()
    gen_id = str(uuid4())
    return {
        "batch": [
            {
                "id": str(uuid4()),
                "type": "trace-create",
                "timestamp": now,
                "body": {
                    "id": trace_id,
                    "name": name,
                    "input": input_summary,
                    "output": output_summary,
                    "metadata": {**(metadata or {}), "latency_ms": latency_ms},
                    "tags": ["sentinelai", "live-triage", model_name],
                },
            },
            {
                "id": str(uuid4()),
                "type": "generation-create",
                "timestamp": now,
                "body": {
                    "id": gen_id,
                    "traceId": trace_id,
                    "name": f"vlm:{model_name}",
                    "model": model_name,
                    "input": input_summary,
                    "output": output_summary,
                    "usage": {
                        "input": input_tokens,
                        "output": output_tokens,
                        "total": input_tokens + output_tokens,
                        "unit": "TOKENS",
                        "totalCost": cost_usd,
                    },
                    "metadata": {"latency_ms": latency_ms},
                },
            },
        ]
    }


async def emit_trace_and_generation(
    *,
    settings: Settings,
    name: str,
    model_name: str,
    input_summary: dict,
    output_summary: dict,
    input_tokens: int,
    output_tokens: int,
    cost_usd: float,
    latency_ms: float,
    metadata: dict | None = None,
    trace_id: str | None = None,
) -> str | None:
    """Fire-and-safe Langfuse Cloud trace emission. Returns trace_id on success."""
    if not is_langfuse_configured(settings):
        return None
    tid = trace_id or str(uuid4())
    payload = build_trace_batch(
        trace_id=tid,
        name=name,
        model_name=model_name,
        input_summary=input_summary,
        output_summary=output_summary,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        cost_usd=cost_usd,
        latency_ms=latency_ms,
        metadata=metadata,
    )
    url = f"{settings.langfuse_host.rstrip('/')}/api/public/ingestion"
    try:
        client = _get_client()
        resp = await client.post(
            url,
            auth=(settings.langfuse_public_key, settings.langfuse_secret_key),
            json=payload,
        )
        if resp.status_code < 300:
            return tid
        logger.warning(
            "Langfuse trace ingestion non-2xx",
            extra={
                "extra_fields": {
                    "status_code": resp.status_code,
                    "detail": resp.text[:200],
                }
            },
        )
    except Exception as exc:
        logger.warning(
            "Langfuse trace emission skipped due to network error",
            extra={"extra_fields": {"err": str(exc)[:160]}},
        )
    return None


async def emit_feedback_score(
    *,
    settings: Settings,
    trace_id: str,
    name: str = "human_review",
    value: float,
    comment: str | None = None,
) -> bool:
    """Push reviewer Confirm (1.0) / Dismiss (0.0) feedback score back to Langfuse."""
    if not is_langfuse_configured(settings) or not trace_id:
        return False
    url = f"{settings.langfuse_host.rstrip('/')}/api/public/scores"
    body: dict = {
        "traceId": trace_id,
        "name": name,
        "value": value,
        "dataType": "NUMERIC",
    }
    if comment:
        body["comment"] = comment[:240]
    try:
        client = _get_client()
        resp = await client.post(
            url,
            auth=(settings.langfuse_public_key, settings.langfuse_secret_key),
            json=body,
        )
        return resp.status_code < 300
    except Exception:
        logger.warning("Langfuse feedback score skipped due to network error")
        return False
