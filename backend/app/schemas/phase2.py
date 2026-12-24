from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

CameraSourceType = Literal["upload", "demo", "rtsp"]
CameraStatus = Literal["active", "inactive", "error", "processing"]
ZoneShapeType = Literal["polygon", "tripwire"]
ZoneType = Literal["restricted", "loading", "entrance"]
RuleType = Literal[
    "restricted_zone_entry",
    "after_hours_presence",
    "line_crossing",
    "dwell_loitering",
]
TripwireDirection = Literal["any", "enter", "exit"]
VideoStatus = Literal["uploaded", "queued", "processing", "completed", "failed"]
JobType = Literal["analyze_video", "investigate_incident", "index_policy"]
JobStatus = Literal["queued", "running", "completed", "failed", "cancelled"]
JobStage = Literal[
    "validating",
    "motion_gate",
    "cv_tracking",
    "rules",
    "evidence",
    "rag",
    "vlm",
    "verifying",
    "done",
]


class Point2D(BaseModel):
    """Normalized image coordinate in [0.0, 1.0]."""

    x: float = Field(ge=0.0, le=1.0)
    y: float = Field(ge=0.0, le=1.0)


class CameraCreateRequest(BaseModel):
    organization_id: UUID
    name: str = Field(min_length=2, max_length=120)
    location_label: str = Field(default="", max_length=160)
    source_type: CameraSourceType = "upload"
    is_demo: bool = False
    # Never accept plaintext RTSP passwords; store reference keys only.
    credential_reference: str | None = Field(default=None, max_length=128)


class CameraUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    location_label: str | None = Field(default=None, max_length=160)
    status: CameraStatus | None = None
    credential_reference: str | None = Field(default=None, max_length=128)


class CameraResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    name: str
    location_label: str
    source_type: CameraSourceType
    status: CameraStatus
    is_demo: bool
    has_credential_ref: bool = False
    created_at: datetime
    updated_at: datetime


class CameraZoneCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    shape_type: ZoneShapeType
    zone_type: ZoneType = "restricted"
    coordinates: list[Point2D]

    @model_validator(mode="after")
    def validate_shape_points(self) -> CameraZoneCreateRequest:
        if self.shape_type == "polygon" and len(self.coordinates) < 3:
            raise ValueError("A polygon zone requires at least 3 points.")
        if self.shape_type == "tripwire" and len(self.coordinates) != 2:
            raise ValueError("A virtual tripwire requires exactly 2 points.")
        return self


class CameraZoneResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    camera_id: UUID
    organization_id: UUID
    name: str
    shape_type: ZoneShapeType
    zone_type: ZoneType
    coordinates: list[Point2D]
    created_at: datetime
    updated_at: datetime


class RuleSchedule(BaseModel):
    """UTC closed-hours / active window schedule."""

    enabled: bool = False
    start_hour_utc: int = Field(default=22, ge=0, le=23)
    end_hour_utc: int = Field(default=6, ge=0, le=23)
    days_of_week: list[int] = Field(default_factory=lambda: [0, 1, 2, 3, 4, 5, 6])


class RuleConfiguration(BaseModel):
    target_classes: list[str] = Field(default_factory=lambda: ["person"])
    confidence_threshold: float = Field(default=0.45, ge=0.1, le=0.99)
    min_dwell_seconds: float = Field(default=1.5, ge=0.0, le=120.0)
    cooldown_seconds: float = Field(default=30.0, ge=0.0, le=3600.0)
    hysteresis_frames: int = Field(default=3, ge=1, le=30)
    direction: TripwireDirection = "enter"
    schedule: RuleSchedule = Field(default_factory=RuleSchedule)


class CameraRuleCreateRequest(BaseModel):
    zone_id: UUID | None = None
    name: str = Field(min_length=2, max_length=120)
    rule_type: RuleType
    configuration: RuleConfiguration = Field(default_factory=RuleConfiguration)
    enabled: bool = True


class CameraRuleUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    zone_id: UUID | None = None
    configuration: RuleConfiguration | None = None
    enabled: bool | None = None


class CameraRuleResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    camera_id: UUID
    zone_id: UUID | None = None
    name: str
    rule_type: RuleType
    configuration: RuleConfiguration
    enabled: bool
    created_at: datetime
    updated_at: datetime


class VideoUploadUrlRequest(BaseModel):
    organization_id: UUID
    camera_id: UUID | None = None
    filename: str = Field(min_length=1, max_length=200)
    media_type: Literal["video/mp4", "video/webm"]
    file_size_bytes: int = Field(gt=0)
    header_bytes_b64: str | None = Field(
        default=None,
        description="Optional Base64-encoded first 16+ bytes for pre-upload magic-byte validation.",
    )
    is_demo: bool = False


class VideoUploadUrlResponse(BaseModel):
    video_id: UUID
    storage_path: str
    upload_url: str
    expires_in_seconds: int = 600


class VideoCompleteRequest(BaseModel):
    duration_seconds: float | None = Field(default=None, gt=0)
    fps: float | None = Field(default=None, gt=0, le=120)
    width: int | None = Field(default=None, gt=0, le=7680)
    height: int | None = Field(default=None, gt=0, le=4320)


class VideoAssetResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    camera_id: UUID | None = None
    storage_path: str
    original_filename: str
    media_type: Literal["video/mp4", "video/webm"]
    file_size_bytes: int
    duration_seconds: float | None = None
    fps: float | None = None
    width: int | None = None
    height: int | None = None
    is_demo: bool
    status: VideoStatus
    funnel_metrics: dict = Field(default_factory=dict)
    created_by: UUID
    created_at: datetime
    updated_at: datetime


class AnalyzeVideoResponse(BaseModel):
    job_id: UUID
    video_id: UUID
    status: JobStatus
    stage: JobStage
    idempotency_key: str
    deduplicated: bool = False


class ProcessingJobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    video_asset_id: UUID | None = None
    job_type: JobType
    status: JobStatus
    stage: JobStage
    progress_pct: int
    idempotency_key: str
    correlation_id: str
    attempt_count: int
    error_message: str | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
