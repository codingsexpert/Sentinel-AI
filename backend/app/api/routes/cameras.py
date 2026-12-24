from __future__ import annotations

from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status

from app.core.auth import (
    AuthenticatedUser,
    get_current_user,
    get_foundation_repo,
    get_operations_repo,
    require_org_membership,
)
from app.db.operations_repo import (
    CameraRecord,
    CameraRuleRecord,
    CameraZoneRecord,
    OperationsRepository,
)
from app.db.repository import FoundationRepository
from app.schemas.phase2 import (
    CameraCreateRequest,
    CameraResponse,
    CameraRuleCreateRequest,
    CameraRuleResponse,
    CameraRuleUpdateRequest,
    CameraUpdateRequest,
    CameraZoneCreateRequest,
    CameraZoneResponse,
)

router = APIRouter(prefix="/cameras", tags=["cameras"])


def _to_camera_response(cam: CameraRecord) -> CameraResponse:
    return CameraResponse(
        id=cam.id,
        organization_id=cam.organization_id,
        name=cam.name,
        location_label=cam.location_label,
        source_type=cam.source_type,
        status=cam.status,
        is_demo=cam.is_demo,
        has_credential_ref=cam.has_credential_ref,
        created_at=cam.created_at,
        updated_at=cam.updated_at,
    )


async def _get_authorized_camera(
    camera_id: UUID,
    allowed_roles: tuple[str, ...],
    user: AuthenticatedUser,
    foundation_repo: FoundationRepository,
    ops_repo: OperationsRepository,
) -> CameraRecord:
    camera = await ops_repo.get_camera(camera_id)
    if camera is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Camera not found.")
    await require_org_membership(
        organization_id=camera.organization_id,
        allowed_roles=allowed_roles,  # type: ignore[arg-type]
        user=user,
        repo=foundation_repo,
    )
    return camera


@router.get("", response_model=list[CameraResponse])
async def list_cameras(
    organization_id: UUID = Query(...),
    user: AuthenticatedUser = Depends(get_current_user),
    foundation_repo: FoundationRepository = Depends(get_foundation_repo),
    ops_repo: OperationsRepository = Depends(get_operations_repo),
) -> list[CameraResponse]:
    await require_org_membership(
        organization_id=organization_id,
        allowed_roles=("admin", "reviewer"),
        user=user,
        repo=foundation_repo,
    )
    cameras = await ops_repo.list_cameras(organization_id)
    return [_to_camera_response(cam) for cam in cameras]


@router.post("", response_model=CameraResponse, status_code=status.HTTP_201_CREATED)
async def create_camera(
    payload: CameraCreateRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    foundation_repo: FoundationRepository = Depends(get_foundation_repo),
    ops_repo: OperationsRepository = Depends(get_operations_repo),
) -> CameraResponse:
    await require_org_membership(
        organization_id=payload.organization_id,
        allowed_roles=("admin",),
        user=user,
        repo=foundation_repo,
    )
    camera = await ops_repo.create_camera(
        CameraRecord(
            id=uuid4(),
            organization_id=payload.organization_id,
            name=payload.name.strip(),
            location_label=payload.location_label.strip(),
            source_type=payload.source_type,
            is_demo=payload.is_demo,
            credential_reference=payload.credential_reference,
        )
    )
    await foundation_repo.write_audit_log(
        organization_id=camera.organization_id,
        actor_user_id=user.id,
        action="camera.created",
        resource_type="camera",
        resource_id=camera.id,
        metadata={"source_type": camera.source_type, "is_demo": camera.is_demo},
    )
    return _to_camera_response(camera)


@router.get("/{camera_id}", response_model=CameraResponse)
async def get_camera(
    camera_id: UUID,
    user: AuthenticatedUser = Depends(get_current_user),
    foundation_repo: FoundationRepository = Depends(get_foundation_repo),
    ops_repo: OperationsRepository = Depends(get_operations_repo),
) -> CameraResponse:
    cam = await _get_authorized_camera(
        camera_id, ("admin", "reviewer"), user, foundation_repo, ops_repo
    )
    return _to_camera_response(cam)


@router.patch("/{camera_id}", response_model=CameraResponse)
async def update_camera(
    camera_id: UUID,
    payload: CameraUpdateRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    foundation_repo: FoundationRepository = Depends(get_foundation_repo),
    ops_repo: OperationsRepository = Depends(get_operations_repo),
) -> CameraResponse:
    cam = await _get_authorized_camera(
        camera_id, ("admin",), user, foundation_repo, ops_repo
    )
    updated = await ops_repo.update_camera(
        cam.id, **payload.model_dump(exclude_unset=True)
    )
    await foundation_repo.write_audit_log(
        organization_id=cam.organization_id,
        actor_user_id=user.id,
        action="camera.updated",
        resource_type="camera",
        resource_id=cam.id,
    )
    return _to_camera_response(updated)


@router.delete("/{camera_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_camera(
    camera_id: UUID,
    user: AuthenticatedUser = Depends(get_current_user),
    foundation_repo: FoundationRepository = Depends(get_foundation_repo),
    ops_repo: OperationsRepository = Depends(get_operations_repo),
) -> Response:
    cam = await _get_authorized_camera(
        camera_id, ("admin",), user, foundation_repo, ops_repo
    )
    await ops_repo.delete_camera(cam.id)
    await foundation_repo.write_audit_log(
        organization_id=cam.organization_id,
        actor_user_id=user.id,
        action="camera.deleted",
        resource_type="camera",
        resource_id=cam.id,
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{camera_id}/zones", response_model=list[CameraZoneResponse])
async def list_camera_zones(
    camera_id: UUID,
    user: AuthenticatedUser = Depends(get_current_user),
    foundation_repo: FoundationRepository = Depends(get_foundation_repo),
    ops_repo: OperationsRepository = Depends(get_operations_repo),
) -> list[CameraZoneResponse]:
    cam = await _get_authorized_camera(
        camera_id, ("admin", "reviewer"), user, foundation_repo, ops_repo
    )
    zones = await ops_repo.list_zones(cam.id)
    return [CameraZoneResponse.model_validate(z) for z in zones]


@router.post(
    "/{camera_id}/zones",
    response_model=CameraZoneResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_camera_zone(
    camera_id: UUID,
    payload: CameraZoneCreateRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    foundation_repo: FoundationRepository = Depends(get_foundation_repo),
    ops_repo: OperationsRepository = Depends(get_operations_repo),
) -> CameraZoneResponse:
    cam = await _get_authorized_camera(
        camera_id, ("admin",), user, foundation_repo, ops_repo
    )
    zone = await ops_repo.create_zone(
        CameraZoneRecord(
            id=uuid4(),
            camera_id=cam.id,
            organization_id=cam.organization_id,
            name=payload.name.strip(),
            shape_type=payload.shape_type,
            zone_type=payload.zone_type,
            coordinates=payload.coordinates,
        )
    )
    await foundation_repo.write_audit_log(
        organization_id=cam.organization_id,
        actor_user_id=user.id,
        action="camera_zone.created",
        resource_type="camera_zone",
        resource_id=zone.id,
        metadata={"shape_type": zone.shape_type, "zone_type": zone.zone_type},
    )
    return CameraZoneResponse.model_validate(zone)


@router.delete("/{camera_id}/zones/{zone_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_camera_zone(
    camera_id: UUID,
    zone_id: UUID,
    user: AuthenticatedUser = Depends(get_current_user),
    foundation_repo: FoundationRepository = Depends(get_foundation_repo),
    ops_repo: OperationsRepository = Depends(get_operations_repo),
) -> Response:
    cam = await _get_authorized_camera(
        camera_id, ("admin",), user, foundation_repo, ops_repo
    )
    zone = await ops_repo.get_zone(zone_id)
    if zone is None or zone.camera_id != cam.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Zone not found.")
    await ops_repo.delete_zone(zone_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{camera_id}/rules", response_model=list[CameraRuleResponse])
async def list_camera_rules(
    camera_id: UUID,
    user: AuthenticatedUser = Depends(get_current_user),
    foundation_repo: FoundationRepository = Depends(get_foundation_repo),
    ops_repo: OperationsRepository = Depends(get_operations_repo),
) -> list[CameraRuleResponse]:
    cam = await _get_authorized_camera(
        camera_id, ("admin", "reviewer"), user, foundation_repo, ops_repo
    )
    rules = await ops_repo.list_rules(cam.id)
    return [CameraRuleResponse.model_validate(r) for r in rules]


@router.post(
    "/{camera_id}/rules",
    response_model=CameraRuleResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_camera_rule(
    camera_id: UUID,
    payload: CameraRuleCreateRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    foundation_repo: FoundationRepository = Depends(get_foundation_repo),
    ops_repo: OperationsRepository = Depends(get_operations_repo),
) -> CameraRuleResponse:
    cam = await _get_authorized_camera(
        camera_id, ("admin",), user, foundation_repo, ops_repo
    )
    if payload.zone_id is not None:
        zone = await ops_repo.get_zone(payload.zone_id)
        if zone is None or zone.camera_id != cam.id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Referenced zone does not belong to this camera.",
            )
    rule = await ops_repo.create_rule(
        CameraRuleRecord(
            id=uuid4(),
            organization_id=cam.organization_id,
            camera_id=cam.id,
            zone_id=payload.zone_id,
            name=payload.name.strip(),
            rule_type=payload.rule_type,
            configuration=payload.configuration,
            enabled=payload.enabled,
        )
    )
    return CameraRuleResponse.model_validate(rule)


@router.patch("/{camera_id}/rules/{rule_id}", response_model=CameraRuleResponse)
async def update_camera_rule(
    camera_id: UUID,
    rule_id: UUID,
    payload: CameraRuleUpdateRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    foundation_repo: FoundationRepository = Depends(get_foundation_repo),
    ops_repo: OperationsRepository = Depends(get_operations_repo),
) -> CameraRuleResponse:
    cam = await _get_authorized_camera(
        camera_id, ("admin",), user, foundation_repo, ops_repo
    )
    rule = await ops_repo.get_rule(rule_id)
    if rule is None or rule.camera_id != cam.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Rule not found.")
    updated = await ops_repo.update_rule(
        rule_id, **payload.model_dump(exclude_unset=True)
    )
    return CameraRuleResponse.model_validate(updated)


@router.delete("/{camera_id}/rules/{rule_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_camera_rule(
    camera_id: UUID,
    rule_id: UUID,
    user: AuthenticatedUser = Depends(get_current_user),
    foundation_repo: FoundationRepository = Depends(get_foundation_repo),
    ops_repo: OperationsRepository = Depends(get_operations_repo),
) -> Response:
    cam = await _get_authorized_camera(
        camera_id, ("admin",), user, foundation_repo, ops_repo
    )
    rule = await ops_repo.get_rule(rule_id)
    if rule is None or rule.camera_id != cam.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Rule not found.")
    await ops_repo.delete_rule(rule_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
