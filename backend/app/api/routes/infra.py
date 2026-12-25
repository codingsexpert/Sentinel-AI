from __future__ import annotations

from fastapi import APIRouter, Depends

from app.core.config import Settings, get_settings
from app.infra.queue import is_qstash_configured
from app.infra.redis_store import is_redis_configured
from app.observability.langfuse_client import is_langfuse_configured

router = APIRouter(prefix="/infra", tags=["ai infrastructure"])


@router.get("/status")
async def get_ai_infra_status(settings: Settings = Depends(get_settings)) -> dict:
    """Report which AI Infrastructure layers are active vs local fallback (no secrets)."""
    return {
        "model_gateway": {
            "mode": "ai_gateway" if settings.ai_gateway_base_url else "direct_multi_model_fallback",
            "primary_model": settings.vlm_model_name or "gemini-3.5-flash-lite",
            "fallback_model": "gemini-2.5-flash-lite",
            "escalation_allowed": settings.vlm_allow_escalation,
        },
        "distributed_redis": {
            "provider": (
                "upstash_redis_rest" if is_redis_configured(settings) else "in_memory_fallback"
            ),
            "configured": is_redis_configured(settings),
        },
        "async_queue": {
            "provider": (
                "upstash_qstash" if is_qstash_configured(settings) else "local_sync_fallback"
            ),
            "configured": is_qstash_configured(settings),
        },
        "persistent_database": {
            "provider": "supabase_pgvector_rls" if settings.supabase_configured else "in_memory",
            "configured": settings.supabase_configured,
        },
        "observability_and_prompts": {
            "provider": "langfuse_cloud" if is_langfuse_configured(settings) else "disabled",
            "tracing_enabled": is_langfuse_configured(settings),
            "prompt_name": settings.langfuse_prompt_name or "sentinelai-triage-system",
            "span_tracing": "w3c_server_timing",
        },
        "finops_guardrails": {
            "daily_budget_usd": settings.vlm_daily_budget_usd,
            "active_hours_utc": (
                f"{settings.vlm_active_start_utc:02d}-{settings.vlm_active_end_utc:02d}"
                if settings.vlm_active_start_utc is not None
                and settings.vlm_active_end_utc is not None
                else "24x7"
            ),
            "roi_crop_supported": True,
            "perceptual_dhash_cache": True,
        },
        "gpu_worker_spec": "backend/infra/modal_yolo_worker.py",
        "ci_eval_gate": ".github/workflows/ci-eval-gate.yml",
    }
