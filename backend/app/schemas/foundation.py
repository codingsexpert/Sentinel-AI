from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

OrgRole = Literal["admin", "reviewer"]


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"
    service: str = "sentinelai-api"
    environment: str
    supabase_configured: bool
    vision_provider: str
    vlm_provider: str
    timestamp: datetime


class MeResponse(BaseModel):
    id: UUID
    email: str | None = None
    full_name: str | None = None
    organizations: list[OrganizationSummary] = Field(default_factory=list)


class OrganizationSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    slug: str
    role: OrgRole
    retention_days: int
    is_demo: bool = False
    created_at: datetime


class OrganizationCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    slug: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{1,62}$")
    retention_days: int = Field(default=30, ge=1, le=365)


class OrganizationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    slug: str
    retention_days: int
    is_demo: bool = False
    created_by: UUID
    created_at: datetime
    updated_at: datetime


class OrganizationMemberResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    user_id: UUID
    role: OrgRole
    full_name: str | None = None
    created_at: datetime


class AuditLogEntry(BaseModel):
    id: UUID
    organization_id: UUID
    actor_user_id: UUID | None = None
    action: str
    resource_type: str
    resource_id: UUID | None = None
    metadata: dict = Field(default_factory=dict)
    created_at: datetime


MeResponse.model_rebuild()
