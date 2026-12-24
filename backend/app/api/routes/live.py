from __future__ import annotations

import base64
import re
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.core.config import Settings, get_settings
from app.core.logging import get_logger
from app.core.rate_limit import SlidingWindowRateLimiter
from app.vlm.budget import DailyBudgetGuard, VlmResponseCache
from app.vlm.gemini import (
    LiveSnapshotAnalysisSchema,
    analyze_snapshot_with_gemini,
)

logger = get_logger(__name__)
router = APIRouter(prefix="/live", tags=["live camera"])
_live_limiter = SlidingWindowRateLimiter(max_requests=15, window_seconds=60)
_response_cache = VlmResponseCache(max_entries=64, ttl_seconds=120)
_budget_guard = DailyBudgetGuard(daily_budget_usd=0.25)

_MAX_SNAPSHOT_BYTES = 2 * 1024 * 1024  # 2 MB cap (cost + bandwidth guard)
_FORBIDDEN_RE = re.compile(
    r"\b(criminal intent|guilty|thief|shoplifter|identified as)\b", re.I
)


class LiveAnalyzeSnapshotRequest(BaseModel):
    image_base64: str = Field(min_length=20)
    mime_type: Literal["image/jpeg", "image/png"] = "image/jpeg"
    zone_name: str = Field(default="Mac Camera Zone", min_length=1, max_length=100)
    trigger_reason: str = Field(default="manual_capture", min_length=1, max_length=120)


class LiveAnalyzeSnapshotResponse(BaseModel):
    provider: str
    model_name: str
    prompt_version: str
    analysis: LiveSnapshotAnalysisSchema
    safety_checked: bool
    cache_hit: bool = False
    input_tokens: int
    output_tokens: int
    latency_ms: float
    estimated_cost_usd: float


def _decode_and_validate_image(raw_b64: str, mime_type: str) -> bytes:
    cleaned = (
        raw_b64.split(",", 1)[1]
        if raw_b64.startswith("data:") and "," in raw_b64
        else raw_b64
    )
    try:
        data = base64.b64decode(cleaned, validate=True)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Malformed base64 image payload.",
        ) from exc

    if len(data) > _MAX_SNAPSHOT_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail="Snapshot exceeds 2 MB cost-control limit.",
        )
    if mime_type == "image/jpeg" and not data.startswith(b"\xff\xd8\xff"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid JPEG magic bytes.",
        )
    if mime_type == "image/png" and not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid PNG magic bytes.",
        )
    return data


@router.get("/cost-stats")
async def get_live_cost_stats(settings: Settings = Depends(get_settings)) -> dict:
    """Return live daily VLM spend, cache savings, and remaining budget."""
    _budget_guard.daily_budget_usd = settings.vlm_daily_budget_usd
    return _budget_guard.stats()


@router.post("/analyze-snapshot", response_model=LiveAnalyzeSnapshotResponse)
async def analyze_live_snapshot(
    payload: LiveAnalyzeSnapshotRequest,
    settings: Settings = Depends(get_settings),
) -> LiveAnalyzeSnapshotResponse:
    """Analyze a live Mac webcam snapshot with cache dedupe, budget guard, and Gemini VLM."""
    _live_limiter.check("live-global")
    _budget_guard.daily_budget_usd = settings.vlm_daily_budget_usd
    image_bytes = _decode_and_validate_image(payload.image_base64, payload.mime_type)

    if settings.vlm_provider == "gemini" and settings.vlm_api_key:
        model = settings.vlm_model_name or "gemini-2.5-flash-lite"

        # 1. Zero-cost cache check for identical snapshots within TTL window
        cache_key = _response_cache.fingerprint(image_bytes, payload.zone_name, model)
        cached = _response_cache.get(cache_key)
        if cached is not None:
            avoided = float(cached.get("_orig_cost_usd", 0.0))
            _budget_guard.record_cache_hit(avoided_cost_usd=avoided)
            return LiveAnalyzeSnapshotResponse(
                **{k: v for k, v in cached.items() if k != "_orig_cost_usd"},
                cache_hit=True,
                estimated_cost_usd=0.0,
            )

        # 2. Hard daily spend circuit-breaker
        if not _budget_guard.has_budget():
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=(
                    f"Daily VLM budget limit (${_budget_guard.daily_budget_usd:.2f}) reached. "
                    "Increase VLM_DAILY_BUDGET_USD in backend/.env to resume."
                ),
            )

        try:
            res = await analyze_snapshot_with_gemini(
                image_bytes=image_bytes,
                mime_type=payload.mime_type,
                zone_name=payload.zone_name,
                trigger_reason=payload.trigger_reason,
                api_key=settings.vlm_api_key,
                model_name=model,
            )
        except Exception as exc:
            logger.warning("Live Gemini analysis failed", extra={"extra_fields": {"err": str(exc)}})
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"VLM analysis failed: {exc}",
            ) from exc

        # 3. Deterministic ADR 003 safety guard
        flagged = bool(_FORBIDDEN_RE.search(res.analysis.summary))
        if flagged:
            res.analysis.summary = (
                "Visual observation redacted by safety filter "
                "(prohibited intent/identity phrasing)."
            )
            res.analysis.uncertainties.append(
                "Original summary triggered deterministic ADR 003 safety guard."
            )

        _budget_guard.record_call(
            input_tokens=res.input_tokens,
            output_tokens=res.output_tokens,
            cost_usd=res.estimated_cost_usd,
        )

        resp_dict = {
            "provider": res.provider,
            "model_name": res.model_name,
            "prompt_version": res.prompt_version,
            "analysis": res.analysis.model_dump(),
            "safety_checked": not flagged,
            "input_tokens": res.input_tokens,
            "output_tokens": res.output_tokens,
            "latency_ms": res.latency_ms,
        }
        _response_cache.set(
            cache_key,
            {**resp_dict, "_orig_cost_usd": res.estimated_cost_usd},
            avoided_cost_usd=res.estimated_cost_usd,
        )

        return LiveAnalyzeSnapshotResponse(
            **resp_dict,
            cache_hit=False,
            estimated_cost_usd=res.estimated_cost_usd,
        )

    return LiveAnalyzeSnapshotResponse(
        provider="mock",
        model_name="offline-mock",
        prompt_version="mock-v1",
        analysis=LiveSnapshotAnalysisSchema(
            summary="Snapshot received in offline mock mode (no live VLM key configured).",
            visible_objects=[],
            observations=["Configure VLM_PROVIDER=gemini and VLM_API_KEY in backend/.env."],
            uncertainties=["No vision model executed."],
            scene_lighting="unknown",
            recommended_review="human_review_required",
        ),
        safety_checked=True,
        cache_hit=False,
        input_tokens=0,
        output_tokens=0,
        latency_ms=0.0,
        estimated_cost_usd=0.0,
    )
