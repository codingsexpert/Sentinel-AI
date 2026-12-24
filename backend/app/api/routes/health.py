from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends

from app.core.config import Settings, get_settings
from app.schemas.foundation import HealthResponse

router = APIRouter(tags=["system"])


@router.get("/health", response_model=HealthResponse)
async def health_check(settings: Settings = Depends(get_settings)) -> HealthResponse:
    return HealthResponse(
        environment=settings.app_env,
        supabase_configured=settings.supabase_configured,
        vision_provider=settings.vision_provider,
        vlm_provider=settings.vlm_provider,
        timestamp=datetime.now(UTC),
    )
