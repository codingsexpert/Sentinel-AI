from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal, Protocol
from uuid import UUID, uuid4

from fastapi import HTTPException, status

from app.db.repository import utc_now
from app.schemas.phase2 import (
    CameraSourceType,
    CameraStatus,
    JobStage,
    JobStatus,
    JobType,
    Point2D,
    RuleConfiguration,
    RuleType,
    VideoStatus,
    ZoneShapeType,
    ZoneType,
)


@dataclass
class CameraRecord:
    id: UUID
    organization_id: UUID
    name: str
    location_label: str
    source_type: CameraSourceType
    status: CameraStatus = "active"
    is_demo: bool = False
    credential_reference: str | None = None
    created_at: datetime = field(default_factory=utc_now)
    updated_at: datetime = field(default_factory=utc_now)

    @property
    def has_credential_ref(self) -> bool:
        return bool(self.credential_reference)


@dataclass
class CameraZoneRecord:
    id: UUID
    camera_id: UUID
    organization_id: UUID
    name: str
    shape_type: ZoneShapeType
    zone_type: ZoneType
    coordinates: list[Point2D]
    created_at: datetime = field(default_factory=utc_now)
    updated_at: datetime = field(default_factory=utc_now)


@dataclass
class CameraRuleRecord:
    id: UUID
    organization_id: UUID
    camera_id: UUID
    zone_id: UUID | None
    name: str
    rule_type: RuleType
    configuration: RuleConfiguration
    enabled: bool = True
    created_at: datetime = field(default_factory=utc_now)
    updated_at: datetime = field(default_factory=utc_now)


@dataclass
class VideoAssetRecord:
    id: UUID
    organization_id: UUID
    camera_id: UUID | None
    storage_path: str
    original_filename: str
    media_type: Literal["video/mp4", "video/webm"]
    file_size_bytes: int
    created_by: UUID
    duration_seconds: float | None = None
    fps: float | None = None
    width: int | None = None
    height: int | None = None
    is_demo: bool = False
    status: VideoStatus = "uploaded"
    funnel_metrics: dict = field(default_factory=dict)
    created_at: datetime = field(default_factory=utc_now)
    updated_at: datetime = field(default_factory=utc_now)


@dataclass
class ProcessingJobRecord:
    id: UUID
    organization_id: UUID
    video_asset_id: UUID | None
    job_type: JobType
    idempotency_key: str
    correlation_id: str = "-"
    status: JobStatus = "queued"
    stage: JobStage = "validating"
    progress_pct: int = 0
    attempt_count: int = 0
    error_message: str | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    created_at: datetime = field(default_factory=utc_now)
    updated_at: datetime = field(default_factory=utc_now)


class OperationsRepository(Protocol):
    async def list_cameras(self, organization_id: UUID) -> list[CameraRecord]: ...
    async def get_camera(self, camera_id: UUID) -> CameraRecord | None: ...
    async def create_camera(self, record: CameraRecord) -> CameraRecord: ...
    async def update_camera(self, camera_id: UUID, **fields) -> CameraRecord: ...
    async def delete_camera(self, camera_id: UUID) -> None: ...

    async def list_zones(self, camera_id: UUID) -> list[CameraZoneRecord]: ...
    async def get_zone(self, zone_id: UUID) -> CameraZoneRecord | None: ...
    async def create_zone(self, record: CameraZoneRecord) -> CameraZoneRecord: ...
    async def delete_zone(self, zone_id: UUID) -> None: ...

    async def list_rules(self, camera_id: UUID) -> list[CameraRuleRecord]: ...
    async def get_rule(self, rule_id: UUID) -> CameraRuleRecord | None: ...
    async def create_rule(self, record: CameraRuleRecord) -> CameraRuleRecord: ...
    async def update_rule(self, rule_id: UUID, **fields) -> CameraRuleRecord: ...
    async def delete_rule(self, rule_id: UUID) -> None: ...

    async def create_video_asset(self, record: VideoAssetRecord) -> VideoAssetRecord: ...
    async def get_video_asset(self, video_id: UUID) -> VideoAssetRecord | None: ...
    async def update_video_asset(self, video_id: UUID, **fields) -> VideoAssetRecord: ...

    async def get_job_by_idempotency_key(self, key: str) -> ProcessingJobRecord | None: ...
    async def get_job(self, job_id: UUID) -> ProcessingJobRecord | None: ...
    async def create_job(self, record: ProcessingJobRecord) -> ProcessingJobRecord: ...
    async def update_job(self, job_id: UUID, **fields) -> ProcessingJobRecord: ...


class InMemoryOperationsRepository:
    """In-memory repository for fast local dev & deterministic CI tests."""

    def __init__(self) -> None:
        self.cameras: dict[UUID, CameraRecord] = {}
        self.zones: dict[UUID, CameraZoneRecord] = {}
        self.rules: dict[UUID, CameraRuleRecord] = {}
        self.videos: dict[UUID, VideoAssetRecord] = {}
        self.jobs: dict[UUID, ProcessingJobRecord] = {}
        self.jobs_by_key: dict[str, UUID] = {}

    async def list_cameras(self, organization_id: UUID) -> list[CameraRecord]:
        return sorted(
            [c for c in self.cameras.values() if c.organization_id == organization_id],
            key=lambda c: c.created_at,
            reverse=True,
        )

    async def get_camera(self, camera_id: UUID) -> CameraRecord | None:
        return self.cameras.get(camera_id)

    async def create_camera(self, record: CameraRecord) -> CameraRecord:
        self.cameras[record.id] = record
        return record

    async def update_camera(self, camera_id: UUID, **fields) -> CameraRecord:
        cam = self.cameras.get(camera_id)
        if cam is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Camera not found.")
        for key, value in fields.items():
            if value is not None:
                setattr(cam, key, value)
        cam.updated_at = utc_now()
        return cam

    async def delete_camera(self, camera_id: UUID) -> None:
        self.cameras.pop(camera_id, None)
        self.zones = {k: v for k, v in self.zones.items() if v.camera_id != camera_id}
        self.rules = {k: v for k, v in self.rules.items() if v.camera_id != camera_id}

    async def list_zones(self, camera_id: UUID) -> list[CameraZoneRecord]:
        return [z for z in self.zones.values() if z.camera_id == camera_id]

    async def get_zone(self, zone_id: UUID) -> CameraZoneRecord | None:
        return self.zones.get(zone_id)

    async def create_zone(self, record: CameraZoneRecord) -> CameraZoneRecord:
        self.zones[record.id] = record
        return record

    async def delete_zone(self, zone_id: UUID) -> None:
        self.zones.pop(zone_id, None)
        for rule in self.rules.values():
            if rule.zone_id == zone_id:
                rule.zone_id = None

    async def list_rules(self, camera_id: UUID) -> list[CameraRuleRecord]:
        return [r for r in self.rules.values() if r.camera_id == camera_id]

    async def get_rule(self, rule_id: UUID) -> CameraRuleRecord | None:
        return self.rules.get(rule_id)

    async def create_rule(self, record: CameraRuleRecord) -> CameraRuleRecord:
        self.rules[record.id] = record
        return record

    async def update_rule(self, rule_id: UUID, **fields) -> CameraRuleRecord:
        rule = self.rules.get(rule_id)
        if rule is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Rule not found.")
        for key, value in fields.items():
            if value is not None or key == "zone_id":
                setattr(rule, key, value)
        rule.updated_at = utc_now()
        return rule

    async def delete_rule(self, rule_id: UUID) -> None:
        self.rules.pop(rule_id, None)

    async def create_video_asset(self, record: VideoAssetRecord) -> VideoAssetRecord:
        self.videos[record.id] = record
        return record

    async def get_video_asset(self, video_id: UUID) -> VideoAssetRecord | None:
        return self.videos.get(video_id)

    async def update_video_asset(self, video_id: UUID, **fields) -> VideoAssetRecord:
        video = self.videos.get(video_id)
        if video is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Video not found.")
        for key, value in fields.items():
            if value is not None:
                setattr(video, key, value)
        video.updated_at = utc_now()
        return video

    async def get_job_by_idempotency_key(self, key: str) -> ProcessingJobRecord | None:
        job_id = self.jobs_by_key.get(key)
        return self.jobs.get(job_id) if job_id else None

    async def get_job(self, job_id: UUID) -> ProcessingJobRecord | None:
        return self.jobs.get(job_id)

    async def create_job(self, record: ProcessingJobRecord) -> ProcessingJobRecord:
        if record.idempotency_key in self.jobs_by_key:
            return self.jobs[self.jobs_by_key[record.idempotency_key]]
        self.jobs[record.id] = record
        self.jobs_by_key[record.idempotency_key] = record.id
        return record

    async def update_job(self, job_id: UUID, **fields) -> ProcessingJobRecord:
        job = self.jobs.get(job_id)
        if job is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")
        for key, value in fields.items():
            if value is not None:
                setattr(job, key, value)
        job.updated_at = utc_now()
        return job


def new_uuid() -> UUID:
    return uuid4()
