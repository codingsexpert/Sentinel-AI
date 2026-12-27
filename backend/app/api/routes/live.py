from __future__ import annotations

import base64
import re
from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field

from app.core.config import Settings, get_settings
from app.core.logging import get_logger
from app.core.rate_limit import SlidingWindowRateLimiter
from app.db.live_store import (
    fetch_persistent_daily_spend,
    list_persisted_live_incidents,
    persist_live_vlm_event,
    review_persisted_live_incident,
)
from app.infra.redis_store import (
    redis_add_daily_spend,
    redis_check_rate_limit,
    redis_get_daily_spend,
)
from app.infra.tracing import RequestTracer, parse_traceparent
from app.observability.langfuse_client import (
    emit_feedback_score,
    emit_trace_and_generation,
    is_langfuse_configured,
)
from app.video.roi_crop import crop_zone_with_margin
from app.vlm.budget import DailyBudgetGuard, VlmResponseCache, compute_dhash64
from app.vlm.finops import is_within_active_hours
from app.vlm.gateway import analyze_with_fallback_gateway
from app.vlm.gemini import (
    LiveSnapshotAnalysisSchema,
    analyze_snapshot_tiered,
)

logger = get_logger(__name__)
router = APIRouter(prefix="/live", tags=["live camera"])
_live_ip_limiter = SlidingWindowRateLimiter(max_requests=6, window_seconds=60)
_live_global_limiter = SlidingWindowRateLimiter(max_requests=12, window_seconds=60)
_feedback_ip_limiter = SlidingWindowRateLimiter(max_requests=20, window_seconds=60)
_response_cache = VlmResponseCache(max_entries=64, ttl_seconds=120, perceptual_max_distance=4)
_budget_guard = DailyBudgetGuard(daily_budget_usd=0.10)

_MAX_SNAPSHOT_BYTES = 750 * 1024  # 750 KB cost-control cap (compressed JPEGs are ~3-50 KB)


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",", 1)[0].strip() or "unknown"
    return request.client.host if request.client else "unknown"
_FORBIDDEN_RE = re.compile(
    r"\b(criminal intent|guilty|thief|shoplifter|identified as)\b", re.I
)


class ZoneRectPayload(BaseModel):
    x1: float = Field(ge=0.0, le=1.0)
    y1: float = Field(ge=0.0, le=1.0)
    x2: float = Field(ge=0.0, le=1.0)
    y2: float = Field(ge=0.0, le=1.0)


class LiveAnalyzeSnapshotRequest(BaseModel):
    image_base64: str = Field(min_length=20)
    mime_type: Literal["image/jpeg", "image/png"] = "image/jpeg"
    zone_name: str = Field(default="Mac Camera Zone", min_length=1, max_length=100)
    trigger_reason: str = Field(default="manual_capture", min_length=1, max_length=120)
    temporal_mode: bool = False
    allow_escalation: bool = True
    crop_to_zone: bool = False
    zone_rect: ZoneRectPayload | None = None


class LiveAnalyzeSnapshotResponse(BaseModel):
    provider: str
    model_name: str
    prompt_version: str
    analysis: LiveSnapshotAnalysisSchema
    safety_checked: bool
    cache_hit: bool = False
    cache_hit_kind: Literal["exact", "perceptual"] | None = None
    escalated: bool = False
    escalation_reason: str | None = None
    schedule_skipped: bool = False
    roi_cropped: bool = False
    media_resolution: str | None = None
    fallback_used: bool = False
    attempted_models: list[str] = Field(default_factory=list)
    span_timings_ms: dict[str, float] = Field(default_factory=dict)
    langfuse_trace_id: str | None = None
    persisted_incident_id: str | None = None
    input_tokens: int
    output_tokens: int
    latency_ms: float
    estimated_cost_usd: float


class LiveFeedbackRequest(BaseModel):
    trace_id: str = Field(min_length=4, max_length=128)
    decision: Literal["confirmed", "dismissed"]
    reason: str | None = Field(default=None, max_length=120)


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
            detail="Snapshot exceeds 750 KB cost-control limit.",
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
    """Return live FinOps spend (merged with persistent Supabase totals), cache & status."""
    _budget_guard.daily_budget_usd = settings.vlm_daily_budget_usd
    stats = _budget_guard.stats()
    persistent = await fetch_persistent_daily_spend(settings)
    if persistent is not None:
        total_cost = max(stats["total_cost_usd"], persistent["total_cost_usd"])
        stats.update(
            {
                "calls": max(stats["calls"], persistent["calls"]),
                "tokens_in": max(stats["tokens_in"], persistent["tokens_in"]),
                "tokens_out": max(stats["tokens_out"], persistent["tokens_out"]),
                "escalations_to_flash": max(
                    stats["escalations_to_flash"], persistent["escalations_to_flash"]
                ),
                "total_cost_usd": round(total_cost, 6),
                "remaining_budget_usd": max(
                    0.0, round(settings.vlm_daily_budget_usd - total_cost, 6)
                ),
            }
        )
    return {
        **stats,
        "langfuse_configured": is_langfuse_configured(settings),
        "persistent_spend_tracking": persistent is not None,
    }


@router.get("/incidents")
async def get_live_incidents(
    limit: int = 30,
    settings: Settings = Depends(get_settings),
) -> dict:
    """Return persisted live incidents from Supabase (empty list if none)."""
    rows = await list_persisted_live_incidents(settings, limit=limit)
    return {"items": rows, "persistent": settings.supabase_configured}


class LiveIncidentReviewRequest(BaseModel):
    decision: Literal["confirmed", "dismissed"]
    reason: str | None = Field(default=None, max_length=120)


@router.patch("/incidents/{incident_id}/review")
async def review_live_incident(
    incident_id: str,
    payload: LiveIncidentReviewRequest,
    request: Request,
    settings: Settings = Depends(get_settings),
) -> dict:
    """Persist human Confirm/Dismiss decision to Supabase."""
    _feedback_ip_limiter.check(_client_ip(request))
    if not re.fullmatch(r"[0-9a-fA-F-]{36}", incident_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid incident ID format.",
        )
    ok = await review_persisted_live_incident(
        settings,
        incident_id=incident_id,
        decision=payload.decision,
        reason=payload.reason,
    )
    if not ok:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Incident not found or Supabase persistence unavailable.",
        )
    return {"updated": True, "status": payload.decision}


@router.post("/feedback")
async def submit_live_feedback(
    payload: LiveFeedbackRequest,
    request: Request,
    settings: Settings = Depends(get_settings),
) -> dict:
    """Push human review Confirm (1.0) / Dismiss (0.0) score back to Langfuse."""
    _feedback_ip_limiter.check(_client_ip(request))
    score_val = 1.0 if payload.decision == "confirmed" else 0.0
    sent = await emit_feedback_score(
        settings=settings,
        trace_id=payload.trace_id,
        name="human_review",
        value=score_val,
        comment=payload.reason or payload.decision,
    )
    return {"recorded": True, "langfuse_synced": sent, "value": score_val}


@router.post("/analyze-snapshot", response_model=LiveAnalyzeSnapshotResponse)
async def analyze_live_snapshot(
    payload: LiveAnalyzeSnapshotRequest,
    request: Request,
    response: Response,
    settings: Settings = Depends(get_settings),
) -> LiveAnalyzeSnapshotResponse:
    """Analyze snapshot / 3-frame storyboard with fallback gateway, Redis, tracing & Langfuse."""
    tracer = RequestTracer(trace_id=parse_traceparent(request.headers.get("traceparent")))
    ip = _client_ip(request)
    redis_allowed = await redis_check_rate_limit(
        settings, key=f"live-ip:{ip}", max_requests=6, window_seconds=60
    )
    if redis_allowed is False:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded. Please retry shortly.",
        )
    if redis_allowed is None:
        _live_ip_limiter.check(ip)
    _live_global_limiter.check("live-global")
    _budget_guard.daily_budget_usd = settings.vlm_daily_budget_usd
    with tracer.span("decode"):
        image_bytes = _decode_and_validate_image(payload.image_base64, payload.mime_type)
    mime_type = payload.mime_type

    # 0. Active-hours schedule gate ($0 outside configured UTC monitoring window)
    if not is_within_active_hours(
        datetime.now(UTC),
        start_hour_utc=settings.vlm_active_start_utc,
        end_hour_utc=settings.vlm_active_end_utc,
    ):
        return LiveAnalyzeSnapshotResponse(
            provider="schedule_gate",
            model_name="skipped-outside-active-hours",
            prompt_version="finops-v1",
            analysis=LiveSnapshotAnalysisSchema(
                summary=(
                    "Skipped VLM analysis outside configured active UTC hours "
                    f"({settings.vlm_active_start_utc:02d}:00–"
                    f"{settings.vlm_active_end_utc:02d}:00 UTC)."
                ),
                visible_objects=[],
                observations=["Active-hours schedule gate kept VLM spend at $0."],
                uncertainties=[],
                scene_lighting="unknown",
                recommended_review="no_action_needed",
            ),
            safety_checked=True,
            schedule_skipped=True,
            input_tokens=0,
            output_tokens=0,
            latency_ms=0.0,
            estimated_cost_usd=0.0,
        )

    # 0b. Optional ROI / Zone cropping (skip for 3-frame temporal storyboard composites)
    roi_cropped = False
    if (
        payload.crop_to_zone
        and not payload.temporal_mode
        and payload.zone_rect is not None
        and payload.zone_rect.x2 > payload.zone_rect.x1
        and payload.zone_rect.y2 > payload.zone_rect.y1
    ):
        cropped_bytes = crop_zone_with_margin(
            image_bytes,
            x1=payload.zone_rect.x1,
            y1=payload.zone_rect.y1,
            x2=payload.zone_rect.x2,
            y2=payload.zone_rect.y2,
        )
        if cropped_bytes != image_bytes:
            image_bytes = cropped_bytes
            mime_type = "image/jpeg"
            roi_cropped = True

    if settings.vlm_provider == "gemini" and settings.vlm_api_key:
        primary_model = settings.vlm_model_name or "gemini-3.5-flash-lite"

        # 1. Two-tier cache: exact SHA-256 + 64-bit perceptual dHash
        # Scope cache by temporal mode so single-frame entries never hit 3-frame storyboards.
        cache_scope = f"{payload.zone_name}|{'temporal' if payload.temporal_mode else 'single'}"
        exact_key = _response_cache.fingerprint(image_bytes, cache_scope, primary_model)
        dhash = compute_dhash64(image_bytes)
        cached, hit_kind = _response_cache.lookup(
            exact_key=exact_key,
            dhash=dhash,
            zone_name=cache_scope,
            model_name=primary_model,
        )
        if cached is not None and hit_kind is not None:
            avoided = float(cached.get("_orig_cost_usd", 0.0))
            _budget_guard.record_cache_hit(avoided_cost_usd=avoided, kind=hit_kind)
            return LiveAnalyzeSnapshotResponse(
                **{k: v for k, v in cached.items() if k != "_orig_cost_usd"},
                cache_hit=True,
                cache_hit_kind=hit_kind,  # type: ignore[arg-type]
                estimated_cost_usd=0.0,
            )

        # 2. Hard daily spend circuit-breaker (in-memory + Redis + persistent Supabase)
        with tracer.span("budget_check"):
            redis_cost = await redis_get_daily_spend(settings)
            persistent = await fetch_persistent_daily_spend(settings)
        db_cost = float(persistent["total_cost_usd"]) if persistent is not None else 0.0
        effective_cost = max(_budget_guard.total_cost_usd, db_cost, redis_cost or 0.0)
        if not _budget_guard.has_budget() or effective_cost >= settings.vlm_daily_budget_usd:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=(
                    f"Daily VLM budget limit (${_budget_guard.daily_budget_usd:.2f}) reached. "
                    "Increase VLM_DAILY_BUDGET_USD in environment settings to resume."
                ),
            )

        try:
            with tracer.span("vlm_gateway"):
                gw = await analyze_with_fallback_gateway(
                    image_bytes=image_bytes,
                    mime_type=mime_type,
                    zone_name=payload.zone_name,
                    trigger_reason=payload.trigger_reason,
                    api_key=settings.vlm_api_key,
                    primary_model=primary_model,
                    escalation_model="gemini-3.5-flash",
                    temporal_mode=payload.temporal_mode,
                    allow_escalation=payload.allow_escalation and settings.vlm_allow_escalation,
                    tiered_fn=analyze_snapshot_tiered,
                )
            res = gw.result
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
            escalated=res.escalated,
        )

        # 4. Real Langfuse Cloud observability trace (never logs raw images or keys)
        trace_id = await emit_trace_and_generation(
            settings=settings,
            name="live_camera_triage",
            model_name=res.model_name,
            input_summary={
                "zone_name": payload.zone_name,
                "trigger_reason": payload.trigger_reason,
                "temporal_mode": payload.temporal_mode,
                "image_bytes": len(image_bytes),
            },
            output_summary=res.analysis.model_dump(),
            input_tokens=res.input_tokens,
            output_tokens=res.output_tokens,
            cost_usd=res.estimated_cost_usd,
            latency_ms=res.latency_ms,
            metadata={
                "escalated": res.escalated,
                "escalation_reason": res.escalation_reason,
                "safety_checked": not flagged,
                "prompt_version": res.prompt_version,
            },
        )

        # 5. Persist cost & incident record in Redis + Supabase (zero raw images stored)
        with tracer.span("persist"):
            await redis_add_daily_spend(settings, cost_usd=res.estimated_cost_usd)
            persisted_incident_id = await persist_live_vlm_event(
                settings,
                zone_name=payload.zone_name,
                trigger_reason=payload.trigger_reason,
                model_name=res.model_name,
                summary=res.analysis.summary,
                input_tokens=res.input_tokens,
                output_tokens=res.output_tokens,
                cost_usd=res.estimated_cost_usd,
                latency_ms=res.latency_ms,
                escalated=res.escalated,
                safety_checked=not flagged,
                langfuse_trace_id=trace_id,
            )

        response.headers["Server-Timing"] = tracer.to_server_timing_header()
        response.headers["X-Trace-Id"] = tracer.trace_id
        used_media_res = "MEDIA_RESOLUTION_MEDIUM" if res.escalated else "MEDIA_RESOLUTION_LOW"
        resp_dict = {
            "provider": res.provider,
            "model_name": res.model_name,
            "prompt_version": res.prompt_version,
            "analysis": res.analysis.model_dump(),
            "safety_checked": not flagged,
            "escalated": res.escalated,
            "escalation_reason": res.escalation_reason,
            "roi_cropped": roi_cropped,
            "media_resolution": used_media_res,
            "fallback_used": gw.fallback_used,
            "attempted_models": gw.attempted_models,
            "span_timings_ms": tracer.to_dict(),
            "langfuse_trace_id": trace_id,
            "persisted_incident_id": persisted_incident_id,
            "input_tokens": res.input_tokens,
            "output_tokens": res.output_tokens,
            "latency_ms": res.latency_ms,
        }
        _response_cache.set(
            exact_key,
            {**resp_dict, "_orig_cost_usd": res.estimated_cost_usd},
            avoided_cost_usd=res.estimated_cost_usd,
            zone_name=cache_scope,
            model_name=primary_model,
            dhash=dhash,
        )

        return LiveAnalyzeSnapshotResponse(
            **resp_dict,
            cache_hit=False,
            cache_hit_kind=None,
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
        cache_hit_kind=None,
        escalated=False,
        escalation_reason=None,
        langfuse_trace_id=None,
        input_tokens=0,
        output_tokens=0,
        latency_ms=0.0,
        estimated_cost_usd=0.0,
    )
