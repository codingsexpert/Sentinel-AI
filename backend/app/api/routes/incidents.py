from __future__ import annotations

from collections import Counter
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

from app.core.auth import (
    AuthenticatedUser,
    get_current_user,
    get_foundation_repo,
    require_org_membership,
)
from app.core.config import Settings, get_settings
from app.db.incidents_repo import IncidentReviewRecord, IncidentsRepository
from app.db.repository import FoundationRepository
from app.schemas.phase4 import (
    FalsePositiveAnalyticsResponse,
    IncidentEvidenceResponse,
    IncidentResponse,
    IncidentReviewCreateRequest,
    IncidentReviewResponse,
    IncidentSeverity,
    IncidentStatus,
    NotificationResponse,
)

router = APIRouter(tags=["incidents & reviews"])


def get_incidents_repo(request: Request) -> IncidentsRepository:
    return request.app.state.incidents_repo


def _sign_path(storage_path: str, settings: Settings) -> str:
    if settings.supabase_url:
        return (
            f"{settings.supabase_url.rstrip('/')}/storage/v1/object/sign/"
            f"{settings.supabase_storage_bucket}/{storage_path}?expiresIn=900"
        )
    return f"local-signed://{storage_path}?ttl=900"


@router.get("/incidents", response_model=list[IncidentResponse])
async def list_incidents(
    organization_id: UUID = Query(...),
    status_filter: IncidentStatus | None = Query(default=None, alias="status"),
    severity: IncidentSeverity | None = Query(default=None),
    camera_id: UUID | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    user: AuthenticatedUser = Depends(get_current_user),
    foundation_repo: FoundationRepository = Depends(get_foundation_repo),
    incidents_repo: IncidentsRepository = Depends(get_incidents_repo),
) -> list[IncidentResponse]:
    await require_org_membership(
        organization_id=organization_id,
        allowed_roles=("admin", "reviewer"),
        user=user,
        repo=foundation_repo,
    )
    items = await incidents_repo.list_incidents(
        organization_id=organization_id,
        status_filter=status_filter,
        severity_filter=severity,
        camera_id=camera_id,
        limit=limit,
        offset=offset,
    )
    return [IncidentResponse.model_validate(item) for item in items]


@router.get("/incidents/{incident_id}", response_model=IncidentResponse)
async def get_incident(
    incident_id: UUID,
    user: AuthenticatedUser = Depends(get_current_user),
    foundation_repo: FoundationRepository = Depends(get_foundation_repo),
    incidents_repo: IncidentsRepository = Depends(get_incidents_repo),
) -> IncidentResponse:
    inc = await incidents_repo.get_incident(incident_id)
    if inc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Incident not found.")
    await require_org_membership(
        organization_id=inc.organization_id,
        allowed_roles=("admin", "reviewer"),
        user=user,
        repo=foundation_repo,
    )
    return IncidentResponse.model_validate(inc)


@router.get("/incidents/{incident_id}/evidence", response_model=list[IncidentEvidenceResponse])
async def list_incident_evidence(
    incident_id: UUID,
    user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
    foundation_repo: FoundationRepository = Depends(get_foundation_repo),
    incidents_repo: IncidentsRepository = Depends(get_incidents_repo),
) -> list[IncidentEvidenceResponse]:
    inc = await incidents_repo.get_incident(incident_id)
    if inc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Incident not found.")
    await require_org_membership(
        organization_id=inc.organization_id,
        allowed_roles=("admin", "reviewer"),
        user=user,
        repo=foundation_repo,
    )
    items = await incidents_repo.list_evidence(inc.id)
    return [
        IncidentEvidenceResponse(
            id=ev.id,
            incident_id=ev.incident_id,
            evidence_type=ev.evidence_type,
            storage_path=ev.storage_path,
            signed_url=_sign_path(ev.storage_path, settings),
            timestamp_offset_ms=ev.timestamp_offset_ms,
            is_blurred=ev.is_blurred,
            metadata=ev.metadata,
            created_at=ev.created_at,
        )
        for ev in items
    ]


@router.post(
    "/incidents/{incident_id}/review",
    response_model=IncidentReviewResponse,
    status_code=status.HTTP_201_CREATED,
)
async def review_incident(
    incident_id: UUID,
    payload: IncidentReviewCreateRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    foundation_repo: FoundationRepository = Depends(get_foundation_repo),
    incidents_repo: IncidentsRepository = Depends(get_incidents_repo),
) -> IncidentReviewResponse:
    inc = await incidents_repo.get_incident(incident_id)
    if inc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Incident not found.")
    await require_org_membership(
        organization_id=inc.organization_id,
        allowed_roles=("admin", "reviewer"),
        user=user,
        repo=foundation_repo,
    )

    review = await incidents_repo.add_review(
        IncidentReviewRecord(
            id=uuid4(),
            incident_id=inc.id,
            organization_id=inc.organization_id,
            reviewer_id=user.id,
            decision=payload.decision,
            dismiss_reason=payload.dismiss_reason,
            notes=payload.notes,
        )
    )
    new_status: IncidentStatus = (
        "confirmed"
        if payload.decision == "confirmed"
        else "dismissed"
        if payload.decision == "dismissed"
        else "needs_review"
    )
    await incidents_repo.update_incident_status(inc.id, new_status)
    await foundation_repo.write_audit_log(
        organization_id=inc.organization_id,
        actor_user_id=user.id,
        action="incident.reviewed",
        resource_type="incident",
        resource_id=inc.id,
        metadata={
            "decision": payload.decision,
            "dismiss_reason": payload.dismiss_reason,
            "new_status": new_status,
        },
    )
    return IncidentReviewResponse.model_validate(review)


@router.get("/analytics/false-positives", response_model=FalsePositiveAnalyticsResponse)
async def get_false_positive_analytics(
    organization_id: UUID = Query(...),
    user: AuthenticatedUser = Depends(get_current_user),
    foundation_repo: FoundationRepository = Depends(get_foundation_repo),
    incidents_repo: IncidentsRepository = Depends(get_incidents_repo),
) -> FalsePositiveAnalyticsResponse:
    await require_org_membership(
        organization_id=organization_id,
        allowed_roles=("admin", "reviewer"),
        user=user,
        repo=foundation_repo,
    )
    reviews = await incidents_repo.list_reviews_for_org(organization_id)
    confirmed = sum(1 for r in reviews if r.decision == "confirmed")
    dismissed = sum(1 for r in reviews if r.decision == "dismissed")
    reasons = Counter(r.dismiss_reason for r in reviews if r.dismiss_reason)
    denom = confirmed + dismissed
    precision = round(confirmed / denom, 4) if denom > 0 else None

    hints: list[str] = []
    if reasons.get("shadow_glare", 0) >= 2:
        hints.append(
            "Multiple 'shadow_glare' dismissals detected — consider raising "
            "confidence_threshold or enabling MOG2 shadow suppression."
        )
    if reasons.get("low_confidence", 0) >= 2:
        hints.append(
            "Multiple 'low_confidence' dismissals detected — consider raising "
            "rule min_dwell_seconds or confidence_threshold."
        )
    if reasons.get("wrong_zone", 0) >= 1:
        hints.append(
            "Verify polygon footpoint placement in the interactive Zone Drawer "
            "for camera perspective alignment."
        )

    return FalsePositiveAnalyticsResponse(
        organization_id=organization_id,
        total_reviewed=len(reviews),
        confirmed_count=confirmed,
        dismissed_count=dismissed,
        precision_estimate=precision,
        dismiss_reason_counts=dict(reasons),
        tuning_hints=hints,
    )


@router.get("/notifications", response_model=list[NotificationResponse])
async def list_notifications(
    organization_id: UUID = Query(...),
    user: AuthenticatedUser = Depends(get_current_user),
    foundation_repo: FoundationRepository = Depends(get_foundation_repo),
    incidents_repo: IncidentsRepository = Depends(get_incidents_repo),
) -> list[NotificationResponse]:
    await require_org_membership(
        organization_id=organization_id,
        allowed_roles=("admin", "reviewer"),
        user=user,
        repo=foundation_repo,
    )
    items = await incidents_repo.list_notifications(organization_id)
    return [NotificationResponse.model_validate(n) for n in items]


@router.post("/notifications/{notification_id}/read", response_model=NotificationResponse)
async def read_notification(
    notification_id: UUID,
    user: AuthenticatedUser = Depends(get_current_user),
    foundation_repo: FoundationRepository = Depends(get_foundation_repo),
    incidents_repo: IncidentsRepository = Depends(get_incidents_repo),
) -> NotificationResponse:
    notif = await incidents_repo.mark_notification_read(notification_id)
    await require_org_membership(
        organization_id=notif.organization_id,
        allowed_roles=("admin", "reviewer"),
        user=user,
        repo=foundation_repo,
    )
    return NotificationResponse.model_validate(notif)
