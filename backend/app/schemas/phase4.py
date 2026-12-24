from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

IncidentSeverity = Literal["low", "medium", "high", "critical"]
IncidentStatus = Literal[
    "new", "investigating", "needs_review", "confirmed", "dismissed", "resolved"
]
EvidenceType = Literal["snapshot", "clip", "storyboard", "frame_sequence"]
ReviewDecision = Literal["confirmed", "dismissed", "needs_more_information"]
DismissReason = Literal[
    "shadow_glare",
    "authorized_person",
    "wrong_zone",
    "low_confidence",
    "duplicate",
    "other",
]


class IncidentEvidenceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    incident_id: UUID
    evidence_type: EvidenceType
    storage_path: str
    signed_url: str | None = None
    timestamp_offset_ms: int | None = None
    is_blurred: bool = False
    metadata: dict = Field(default_factory=dict)
    created_at: datetime


class IncidentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    camera_id: UUID | None = None
    video_asset_id: UUID | None = None
    rule_id: UUID | None = None
    zone_id: UUID | None = None
    incident_type: str
    severity: IncidentSeverity
    status: IncidentStatus
    dedupe_key: str
    track_id: int | None = None
    started_at_ms: int
    ended_at_ms: int
    started_at: datetime
    ended_at: datetime
    summary: str
    confidence: float | None = None
    funnel_metrics: dict = Field(default_factory=dict)
    is_demo: bool = False
    created_at: datetime
    updated_at: datetime


class IncidentReviewCreateRequest(BaseModel):
    decision: ReviewDecision
    dismiss_reason: DismissReason | None = None
    notes: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def validate_dismiss_reason(self) -> IncidentReviewCreateRequest:
        if self.decision == "dismissed" and self.dismiss_reason is None:
            raise ValueError("dismiss_reason is required when decision is 'dismissed'.")
        return self


class IncidentReviewResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    incident_id: UUID
    organization_id: UUID
    reviewer_id: UUID
    decision: ReviewDecision
    dismiss_reason: DismissReason | None = None
    notes: str | None = None
    created_at: datetime


class FalsePositiveAnalyticsResponse(BaseModel):
    organization_id: UUID
    total_reviewed: int
    confirmed_count: int
    dismissed_count: int
    precision_estimate: float | None = None
    dismiss_reason_counts: dict[str, int] = Field(default_factory=dict)
    tuning_hints: list[str] = Field(default_factory=list)


class NotificationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    incident_id: UUID | None = None
    title: str
    message: str
    is_read: bool
    created_at: datetime
