from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Protocol
from uuid import UUID

from fastapi import HTTPException, status

from app.db.repository import utc_now
from app.schemas.phase4 import (
    DismissReason,
    EvidenceType,
    IncidentSeverity,
    IncidentStatus,
    ReviewDecision,
)


@dataclass
class IncidentRecord:
    id: UUID
    organization_id: UUID
    incident_type: str
    severity: IncidentSeverity
    dedupe_key: str
    started_at_ms: int
    ended_at_ms: int
    summary: str
    camera_id: UUID | None = None
    video_asset_id: UUID | None = None
    rule_id: UUID | None = None
    zone_id: UUID | None = None
    status: IncidentStatus = "needs_review"
    track_id: int | None = None
    confidence: float | None = None
    funnel_metrics: dict = field(default_factory=dict)
    is_demo: bool = False
    started_at: datetime = field(default_factory=utc_now)
    ended_at: datetime = field(default_factory=utc_now)
    created_at: datetime = field(default_factory=utc_now)
    updated_at: datetime = field(default_factory=utc_now)


@dataclass
class IncidentEvidenceRecord:
    id: UUID
    incident_id: UUID
    organization_id: UUID
    evidence_type: EvidenceType
    storage_path: str
    timestamp_offset_ms: int | None = None
    is_blurred: bool = False
    metadata: dict = field(default_factory=dict)
    created_at: datetime = field(default_factory=utc_now)


@dataclass
class IncidentReviewRecord:
    id: UUID
    incident_id: UUID
    organization_id: UUID
    reviewer_id: UUID
    decision: ReviewDecision
    dismiss_reason: DismissReason | None = None
    notes: str | None = None
    created_at: datetime = field(default_factory=utc_now)


@dataclass
class NotificationRecord:
    id: UUID
    organization_id: UUID
    title: str
    message: str
    incident_id: UUID | None = None
    user_id: UUID | None = None
    is_read: bool = False
    created_at: datetime = field(default_factory=utc_now)


class IncidentsRepository(Protocol):
    async def list_incidents(
        self,
        organization_id: UUID,
        status_filter: IncidentStatus | None = None,
        severity_filter: IncidentSeverity | None = None,
        camera_id: UUID | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[IncidentRecord]: ...

    async def get_incident(self, incident_id: UUID) -> IncidentRecord | None: ...
    async def create_incident(self, record: IncidentRecord) -> IncidentRecord: ...
    async def update_incident_status(
        self, incident_id: UUID, new_status: IncidentStatus
    ) -> IncidentRecord: ...

    async def list_evidence(self, incident_id: UUID) -> list[IncidentEvidenceRecord]: ...
    async def add_evidence(self, record: IncidentEvidenceRecord) -> IncidentEvidenceRecord: ...

    async def add_review(self, record: IncidentReviewRecord) -> IncidentReviewRecord: ...
    async def list_reviews_for_org(
        self, organization_id: UUID
    ) -> list[IncidentReviewRecord]: ...
    async def list_reviews_for_incident(
        self, incident_id: UUID
    ) -> list[IncidentReviewRecord]: ...

    async def add_notification(self, record: NotificationRecord) -> NotificationRecord: ...
    async def list_notifications(self, organization_id: UUID) -> list[NotificationRecord]: ...
    async def mark_notification_read(self, notification_id: UUID) -> NotificationRecord: ...


class InMemoryIncidentsRepository:
    def __init__(self) -> None:
        self.incidents: dict[UUID, IncidentRecord] = {}
        self.evidence: dict[UUID, list[IncidentEvidenceRecord]] = {}
        self.reviews: list[IncidentReviewRecord] = []
        self.notifications: dict[UUID, NotificationRecord] = {}

    async def list_incidents(
        self,
        organization_id: UUID,
        status_filter: IncidentStatus | None = None,
        severity_filter: IncidentSeverity | None = None,
        camera_id: UUID | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[IncidentRecord]:
        items = [i for i in self.incidents.values() if i.organization_id == organization_id]
        if status_filter:
            items = [i for i in items if i.status == status_filter]
        if severity_filter:
            items = [i for i in items if i.severity == severity_filter]
        if camera_id:
            items = [i for i in items if i.camera_id == camera_id]
        items.sort(key=lambda i: i.started_at, reverse=True)
        return items[offset : offset + limit]

    async def get_incident(self, incident_id: UUID) -> IncidentRecord | None:
        return self.incidents.get(incident_id)

    async def create_incident(self, record: IncidentRecord) -> IncidentRecord:
        self.incidents[record.id] = record
        return record

    async def update_incident_status(
        self, incident_id: UUID, new_status: IncidentStatus
    ) -> IncidentRecord:
        inc = self.incidents.get(incident_id)
        if inc is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Incident not found.")
        inc.status = new_status
        inc.updated_at = utc_now()
        return inc

    async def list_evidence(self, incident_id: UUID) -> list[IncidentEvidenceRecord]:
        return list(self.evidence.get(incident_id, []))

    async def add_evidence(self, record: IncidentEvidenceRecord) -> IncidentEvidenceRecord:
        self.evidence.setdefault(record.incident_id, []).append(record)
        return record

    async def add_review(self, record: IncidentReviewRecord) -> IncidentReviewRecord:
        self.reviews.append(record)
        return record

    async def list_reviews_for_org(self, organization_id: UUID) -> list[IncidentReviewRecord]:
        return [r for r in self.reviews if r.organization_id == organization_id]

    async def list_reviews_for_incident(self, incident_id: UUID) -> list[IncidentReviewRecord]:
        return [r for r in self.reviews if r.incident_id == incident_id]

    async def add_notification(self, record: NotificationRecord) -> NotificationRecord:
        self.notifications[record.id] = record
        return record

    async def list_notifications(self, organization_id: UUID) -> list[NotificationRecord]:
        return sorted(
            [n for n in self.notifications.values() if n.organization_id == organization_id],
            key=lambda n: n.created_at,
            reverse=True,
        )

    async def mark_notification_read(self, notification_id: UUID) -> NotificationRecord:
        notif = self.notifications.get(notification_id)
        if notif is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Notification not found."
            )
        notif.is_read = True
        return notif
