from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from app.vlm.gemini import LiveGeminiResult, analyze_snapshot_tiered


@dataclass(frozen=True, slots=True)
class GatewayResult:
    result: LiveGeminiResult
    fallback_used: bool
    attempted_models: list[str]


_RETRYABLE_TOKENS = ("503", "429", "UNAVAILABLE", "RESOURCE_EXHAUSTED", "timeout", "Timeout")


def _is_retryable(exc: Exception) -> bool:
    msg = str(exc)
    return any(tok in msg for tok in _RETRYABLE_TOKENS)


async def analyze_with_fallback_gateway(
    *,
    image_bytes: bytes,
    mime_type: str,
    zone_name: str,
    trigger_reason: str,
    api_key: str,
    primary_model: str = "gemini-3.5-flash-lite",
    fallback_models: tuple[str, ...] = ("gemini-2.5-flash-lite",),
    escalation_model: str = "gemini-3.5-flash",
    temporal_mode: bool = False,
    allow_escalation: bool = True,
    max_retries_per_model: int = 1,
    tiered_fn: Callable[..., Awaitable[LiveGeminiResult]] | None = None,
) -> GatewayResult:
    """Resilient model router: retries transient 503/429 and fails over to backup model."""
    runner = tiered_fn or analyze_snapshot_tiered
    chain: list[str] = [primary_model]
    for fb in fallback_models:
        if fb and fb not in chain:
            chain.append(fb)

    attempted: list[str] = []
    last_exc: Exception | None = None

    for idx, model in enumerate(chain):
        for attempt in range(max_retries_per_model + 1):
            attempted.append(model)
            try:
                res = await runner(
                    image_bytes=image_bytes,
                    mime_type=mime_type,
                    zone_name=zone_name,
                    trigger_reason=trigger_reason,
                    api_key=api_key,
                    primary_model=model,
                    escalation_model=escalation_model,
                    temporal_mode=temporal_mode,
                    allow_escalation=allow_escalation and idx == 0,
                )
                return GatewayResult(
                    result=res,
                    fallback_used=idx > 0,
                    attempted_models=attempted,
                )
            except Exception as exc:
                last_exc = exc
                if not _is_retryable(exc):
                    raise
                if attempt < max_retries_per_model:
                    await asyncio.sleep(0.35 * (attempt + 1))

    assert last_exc is not None
    raise last_exc
