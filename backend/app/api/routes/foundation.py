from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, status

from app.core.auth import (
    AuthenticatedUser,
    get_current_user,
    get_foundation_repo,
    require_org_membership,
)
from app.db.repository import FoundationRepository
from app.schemas.foundation import (
    AuditLogEntry,
    MeResponse,
    OrganizationCreateRequest,
    OrganizationMemberResponse,
    OrganizationResponse,
    OrganizationSummary,
)

router = APIRouter(tags=["foundation"])


@router.get("/me", response_model=MeResponse)
async def get_me(
    user: AuthenticatedUser = Depends(get_current_user),
    repo: FoundationRepository = Depends(get_foundation_repo),
) -> MeResponse:
    memberships = await repo.list_user_organizations(user.id)
    orgs = [
        OrganizationSummary(
            id=org.id,
            name=org.name,
            slug=org.slug,
            role=role,
            retention_days=org.retention_days,
            is_demo=org.is_demo,
            created_at=org.created_at,
        )
        for org, role in memberships
    ]
    return MeResponse(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        organizations=orgs,
    )


@router.get("/organizations", response_model=list[OrganizationSummary])
async def list_organizations(
    user: AuthenticatedUser = Depends(get_current_user),
    repo: FoundationRepository = Depends(get_foundation_repo),
) -> list[OrganizationSummary]:
    memberships = await repo.list_user_organizations(user.id)
    return [
        OrganizationSummary(
            id=org.id,
            name=org.name,
            slug=org.slug,
            role=role,
            retention_days=org.retention_days,
            is_demo=org.is_demo,
            created_at=org.created_at,
        )
        for org, role in memberships
    ]


@router.post(
    "/organizations",
    response_model=OrganizationResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_organization(
    payload: OrganizationCreateRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    repo: FoundationRepository = Depends(get_foundation_repo),
) -> OrganizationResponse:
    org = await repo.create_organization(
        name=payload.name,
        slug=payload.slug,
        retention_days=payload.retention_days,
        created_by=user.id,
        creator_name=user.full_name,
    )
    return OrganizationResponse.model_validate(org)


@router.get(
    "/organizations/{organization_id}/members",
    response_model=list[OrganizationMemberResponse],
)
async def list_organization_members(
    organization_id: UUID,
    user: AuthenticatedUser = Depends(get_current_user),
    repo: FoundationRepository = Depends(get_foundation_repo),
) -> list[OrganizationMemberResponse]:
    await require_org_membership(
        organization_id=organization_id,
        allowed_roles=("admin", "reviewer"),
        user=user,
        repo=repo,
    )
    members = await repo.list_organization_members(organization_id)
    return [OrganizationMemberResponse.model_validate(member) for member in members]


@router.get(
    "/organizations/{organization_id}/audit-logs",
    response_model=list[AuditLogEntry],
)
async def list_organization_audit_logs(
    organization_id: UUID,
    user: AuthenticatedUser = Depends(get_current_user),
    repo: FoundationRepository = Depends(get_foundation_repo),
) -> list[AuditLogEntry]:
    await require_org_membership(
        organization_id=organization_id,
        allowed_roles=("admin",),
        user=user,
        repo=repo,
    )
    logs = await repo.list_audit_logs(organization_id)
    return [AuditLogEntry.model_validate(entry.__dict__) for entry in logs]
