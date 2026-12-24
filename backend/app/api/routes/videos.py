from __future__ import annotations

import json
from collections.abc import AsyncIterator
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Header, HTTPException, status
from fastapi.responses import StreamingResponse

from app.core.auth import (
    AuthenticatedUser,
    get_current_user,
    get_foundation_repo,
    get_operations_repo,
    require_org_membership,
)
from app.core.config import Settings, get_settings
from app.core.logging import correlation_id_ctx
from app.core.rate_limit import SlidingWindowRateLimiter
from app.db.operations_repo import (
    OperationsRepository,
    ProcessingJobRecord,
    VideoAssetRecord,
)
from app.db.repository import FoundationRepository
from app.schemas.phase2 import (
    AnalyzeVideoResponse,
    ProcessingJobResponse,
    VideoAssetResponse,
    VideoCompleteRequest,
    VideoUploadUrlRequest,
    VideoUploadUrlResponse,
)
from app.video.validation import (
    validate_magic_bytes_b64,
    validate_upload_limits,
    validate_video_extension_and_mime,
)

router = APIRouter(tags=["videos & jobs"])
_upload_limiter = SlidingWindowRateLimiter(max_requests=30, window_seconds=60)
_analyze_limiter = SlidingWindowRateLimiter(max_requests=20, window_seconds=60)


@router.post(
    "/videos/upload-url",
    response_model=VideoUploadUrlResponse,
    status_code=status.HTTP_201_CREATED,
)
async def request_upload_url(
    payload: VideoUploadUrlRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
    foundation_repo: FoundationRepository = Depends(get_foundation_repo),
    ops_repo: OperationsRepository = Depends(get_operations_repo),
) -> VideoUploadUrlResponse:
    _upload_limiter.check(f"upload:{user.id}")
    await require_org_membership(
        organization_id=payload.organization_id,
        allowed_roles=("admin",),
        user=user,
        repo=foundation_repo,
    )
    if payload.camera_id is not None:
        cam = await ops_repo.get_camera(payload.camera_id)
        if cam is None or cam.organization_id != payload.organization_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Camera does not belong to this organization.",
            )

    safe_name = validate_video_extension_and_mime(payload.filename, payload.media_type)
    validate_upload_limits(
        file_size_bytes=payload.file_size_bytes,
        max_upload_mb=settings.max_upload_mb,
        max_duration_sec=settings.max_video_duration_sec,
    )
    if payload.header_bytes_b64:
        validate_magic_bytes_b64(payload.header_bytes_b64, payload.media_type)

    video_id = uuid4()
    storage_path = f"{payload.organization_id}/videos/{video_id}/{safe_name}"
    await ops_repo.create_video_asset(
        VideoAssetRecord(
            id=video_id,
            organization_id=payload.organization_id,
            camera_id=payload.camera_id,
            storage_path=storage_path,
            original_filename=safe_name,
            media_type=payload.media_type,
            file_size_bytes=payload.file_size_bytes,
            is_demo=payload.is_demo,
            created_by=user.id,
        )
    )
    await foundation_repo.write_audit_log(
        organization_id=payload.organization_id,
        actor_user_id=user.id,
        action="video.upload_requested",
        resource_type="video_asset",
        resource_id=video_id,
        metadata={"media_type": payload.media_type, "bytes": payload.file_size_bytes},
    )

    upload_url = (
        f"{settings.supabase_url.rstrip('/')}/storage/v1/object/upload/sign/"
        f"{settings.supabase_storage_bucket}/{storage_path}"
        if settings.supabase_url
        else f"local://upload/{storage_path}"
    )
    return VideoUploadUrlResponse(
        video_id=video_id,
        storage_path=storage_path,
        upload_url=upload_url,
        expires_in_seconds=600,
    )


@router.post("/videos/{video_id}/complete", response_model=VideoAssetResponse)
async def complete_video_upload(
    video_id: UUID,
    payload: VideoCompleteRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
    foundation_repo: FoundationRepository = Depends(get_foundation_repo),
    ops_repo: OperationsRepository = Depends(get_operations_repo),
) -> VideoAssetResponse:
    video = await ops_repo.get_video_asset(video_id)
    if video is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Video not found.")
    await require_org_membership(
        organization_id=video.organization_id,
        allowed_roles=("admin",),
        user=user,
        repo=foundation_repo,
    )
    validate_upload_limits(
        file_size_bytes=video.file_size_bytes,
        max_upload_mb=settings.max_upload_mb,
        duration_seconds=payload.duration_seconds,
        max_duration_sec=settings.max_video_duration_sec,
    )
    updated = await ops_repo.update_video_asset(
        video_id,
        duration_seconds=payload.duration_seconds,
        fps=payload.fps,
        width=payload.width,
        height=payload.height,
        status="uploaded",
    )
    return VideoAssetResponse.model_validate(updated)


@router.get("/videos/{video_id}", response_model=VideoAssetResponse)
async def get_video_asset(
    video_id: UUID,
    user: AuthenticatedUser = Depends(get_current_user),
    foundation_repo: FoundationRepository = Depends(get_foundation_repo),
    ops_repo: OperationsRepository = Depends(get_operations_repo),
) -> VideoAssetResponse:
    video = await ops_repo.get_video_asset(video_id)
    if video is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Video not found.")
    await require_org_membership(
        organization_id=video.organization_id,
        allowed_roles=("admin", "reviewer"),
        user=user,
        repo=foundation_repo,
    )
    return VideoAssetResponse.model_validate(video)


@router.post(
    "/videos/{video_id}/analyze",
    response_model=AnalyzeVideoResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def analyze_video(
    video_id: UUID,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    user: AuthenticatedUser = Depends(get_current_user),
    foundation_repo: FoundationRepository = Depends(get_foundation_repo),
    ops_repo: OperationsRepository = Depends(get_operations_repo),
) -> AnalyzeVideoResponse:
    _analyze_limiter.check(f"analyze:{user.id}")
    video = await ops_repo.get_video_asset(video_id)
    if video is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Video not found.")
    await require_org_membership(
        organization_id=video.organization_id,
        allowed_roles=("admin",),
        user=user,
        repo=foundation_repo,
    )

    key = (idempotency_key or "").strip() or f"analyze:{video.organization_id}:{video_id}"
    existing = await ops_repo.get_job_by_idempotency_key(key)
    if existing is not None:
        if existing.organization_id != video.organization_id:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Idempotency-Key already used by another resource.",
            )
        return AnalyzeVideoResponse(
            job_id=existing.id,
            video_id=video_id,
            status=existing.status,
            stage=existing.stage,
            idempotency_key=existing.idempotency_key,
            deduplicated=True,
        )

    job = await ops_repo.create_job(
        ProcessingJobRecord(
            id=uuid4(),
            organization_id=video.organization_id,
            video_asset_id=video_id,
            job_type="analyze_video",
            idempotency_key=key,
            correlation_id=correlation_id_ctx.get(),
            status="queued",
            stage="validating",
            progress_pct=0,
        )
    )
    await ops_repo.update_video_asset(video_id, status="queued")
    return AnalyzeVideoResponse(
        job_id=job.id,
        video_id=video_id,
        status=job.status,
        stage=job.stage,
        idempotency_key=job.idempotency_key,
        deduplicated=False,
    )


@router.get("/jobs/{job_id}", response_model=ProcessingJobResponse)
async def get_job(
    job_id: UUID,
    user: AuthenticatedUser = Depends(get_current_user),
    foundation_repo: FoundationRepository = Depends(get_foundation_repo),
    ops_repo: OperationsRepository = Depends(get_operations_repo),
) -> ProcessingJobResponse:
    job = await ops_repo.get_job(job_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")
    await require_org_membership(
        organization_id=job.organization_id,
        allowed_roles=("admin", "reviewer"),
        user=user,
        repo=foundation_repo,
    )
    return ProcessingJobResponse.model_validate(job)


@router.get("/jobs/{job_id}/stream")
async def stream_job_status(
    job_id: UUID,
    user: AuthenticatedUser = Depends(get_current_user),
    foundation_repo: FoundationRepository = Depends(get_foundation_repo),
    ops_repo: OperationsRepository = Depends(get_operations_repo),
) -> StreamingResponse:
    """Server-Sent Events (SSE) endpoint emitting current job stage snapshot."""
    job = await ops_repo.get_job(job_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")
    await require_org_membership(
        organization_id=job.organization_id,
        allowed_roles=("admin", "reviewer"),
        user=user,
        repo=foundation_repo,
    )

    async def event_generator() -> AsyncIterator[str]:
        payload = ProcessingJobResponse.model_validate(job).model_dump(mode="json")
        yield f"event: stage\ndata: {json.dumps(payload)}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/jobs/{job_id}/cancel", response_model=ProcessingJobResponse)
async def cancel_job(
    job_id: UUID,
    user: AuthenticatedUser = Depends(get_current_user),
    foundation_repo: FoundationRepository = Depends(get_foundation_repo),
    ops_repo: OperationsRepository = Depends(get_operations_repo),
) -> ProcessingJobResponse:
    job = await ops_repo.get_job(job_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")
    await require_org_membership(
        organization_id=job.organization_id,
        allowed_roles=("admin",),
        user=user,
        repo=foundation_repo,
    )
    if job.status in {"completed", "failed", "cancelled"}:
        return ProcessingJobResponse.model_validate(job)
    updated = await ops_repo.update_job(job_id, status="cancelled")
    return ProcessingJobResponse.model_validate(updated)
