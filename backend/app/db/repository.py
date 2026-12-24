from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Protocol
from uuid import UUID, uuid4

import httpx
from fastapi import HTTPException, status

from app.core.config import Settings
from app.schemas.foundation import OrgRole


def utc_now() -> datetime:
    return datetime.now(UTC)


@dataclass
class OrganizationRecord:
    id: UUID
    name: str
    slug: str
    retention_days: int
    created_by: UUID
    is_demo: bool = False
    created_at: datetime = field(default_factory=utc_now)
    updated_at: datetime = field(default_factory=utc_now)


@dataclass
class MembershipRecord:
    id: UUID
    organization_id: UUID
    user_id: UUID
    role: OrgRole
    full_name: str | None = None
    created_at: datetime = field(default_factory=utc_now)


@dataclass
class AuditLogRecord:
    id: UUID
    organization_id: UUID
    actor_user_id: UUID | None
    action: str
    resource_type: str
    resource_id: UUID | None
    metadata: dict = field(default_factory=dict)
    created_at: datetime = field(default_factory=utc_now)


class FoundationRepository(Protocol):
    async def list_user_organizations(
        self, user_id: UUID
    ) -> list[tuple[OrganizationRecord, OrgRole]]: ...

    async def get_membership(
        self, organization_id: UUID, user_id: UUID
    ) -> MembershipRecord | None: ...

    async def create_organization(
        self,
        *,
        name: str,
        slug: str,
        retention_days: int,
        created_by: UUID,
        creator_name: str | None = None,
    ) -> OrganizationRecord: ...

    async def list_organization_members(
        self, organization_id: UUID
    ) -> list[MembershipRecord]: ...

    async def write_audit_log(
        self,
        *,
        organization_id: UUID,
        actor_user_id: UUID | None,
        action: str,
        resource_type: str,
        resource_id: UUID | None = None,
        metadata: dict | None = None,
    ) -> AuditLogRecord: ...

    async def list_audit_logs(self, organization_id: UUID) -> list[AuditLogRecord]: ...


class InMemoryFoundationRepository:
    """In-memory repository for zero-external-dependency local tests and CI."""

    def __init__(self) -> None:
        self.organizations: dict[UUID, OrganizationRecord] = {}
        self.memberships: dict[tuple[UUID, UUID], MembershipRecord] = {}
        self.audit_logs: list[AuditLogRecord] = []

    async def list_user_organizations(
        self, user_id: UUID
    ) -> list[tuple[OrganizationRecord, OrgRole]]:
        results: list[tuple[OrganizationRecord, OrgRole]] = []
        for (org_id, member_user_id), membership in self.memberships.items():
            if member_user_id == user_id and org_id in self.organizations:
                results.append((self.organizations[org_id], membership.role))
        return sorted(results, key=lambda item: item[0].created_at, reverse=True)

    async def get_membership(
        self, organization_id: UUID, user_id: UUID
    ) -> MembershipRecord | None:
        return self.memberships.get((organization_id, user_id))

    async def create_organization(
        self,
        *,
        name: str,
        slug: str,
        retention_days: int,
        created_by: UUID,
        creator_name: str | None = None,
    ) -> OrganizationRecord:
        if any(org.slug == slug for org in self.organizations.values()):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An organization with this slug already exists.",
            )
        now = utc_now()
        org = OrganizationRecord(
            id=uuid4(),
            name=name.strip(),
            slug=slug,
            retention_days=retention_days,
            created_by=created_by,
            created_at=now,
            updated_at=now,
        )
        self.organizations[org.id] = org
        membership = MembershipRecord(
            id=uuid4(),
            organization_id=org.id,
            user_id=created_by,
            role="admin",
            full_name=creator_name,
            created_at=now,
        )
        self.memberships[(org.id, created_by)] = membership
        await self.write_audit_log(
            organization_id=org.id,
            actor_user_id=created_by,
            action="organization.created",
            resource_type="organization",
            resource_id=org.id,
            metadata={"slug": slug},
        )
        return org

    async def list_organization_members(
        self, organization_id: UUID
    ) -> list[MembershipRecord]:
        return [
            m for (org_id, _), m in self.memberships.items() if org_id == organization_id
        ]

    async def write_audit_log(
        self,
        *,
        organization_id: UUID,
        actor_user_id: UUID | None,
        action: str,
        resource_type: str,
        resource_id: UUID | None = None,
        metadata: dict | None = None,
    ) -> AuditLogRecord:
        entry = AuditLogRecord(
            id=uuid4(),
            organization_id=organization_id,
            actor_user_id=actor_user_id,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            metadata=metadata or {},
            created_at=utc_now(),
        )
        self.audit_logs.append(entry)
        return entry

    async def list_audit_logs(self, organization_id: UUID) -> list[AuditLogRecord]:
        return [
            entry for entry in self.audit_logs if entry.organization_id == organization_id
        ]


class SupabaseFoundationRepository:
    """Thin PostgREST repository using server-side service role key only."""

    def __init__(self, settings: Settings) -> None:
        self.base_url = f"{settings.supabase_url.rstrip('/')}/rest/v1"
        headers = {
            "apikey": settings.supabase_service_role_key,
            "Content-Type": "application/json",
            "Prefer": "return=representation",
        }
        # New `sb_secret_` keys work with `apikey` alone; legacy JWT keys also take Bearer.
        if not settings.supabase_service_role_key.startswith("sb_secret_"):
            headers["Authorization"] = f"Bearer {settings.supabase_service_role_key}"
        self.headers = headers
        # Reuse a single pooled AsyncClient across queries (avoids TCP/TLS handshake per call).
        self._client = httpx.AsyncClient(
            timeout=8.0,
            limits=httpx.Limits(max_connections=20, max_keepalive_connections=10),
            headers=headers,
        )

    async def aclose(self) -> None:
        if not self._client.is_closed:
            await self._client.aclose()

    async def _request(self, method: str, path: str, **kwargs) -> httpx.Response:
        response = await self._client.request(method, f"{self.base_url}/{path}", **kwargs)
        if response.status_code == 409:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Resource conflict (duplicate slug or constraint).",
            )
        if response.status_code >= 400:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Database operation failed.",
            )
        return response

    async def list_user_organizations(
        self, user_id: UUID
    ) -> list[tuple[OrganizationRecord, OrgRole]]:
        res = await self._request(
            "GET",
            "organization_members",
            params={
                "user_id": f"eq.{user_id}",
                "select": (
                    "role,organizations(id,name,slug,retention_days,"
                    "is_demo,created_by,created_at,updated_at)"
                ),
            },
        )
        rows = res.json()
        results: list[tuple[OrganizationRecord, OrgRole]] = []
        for row in rows:
            org_data = row.get("organizations")
            if not org_data:
                continue
            results.append(
                (
                    OrganizationRecord(
                        id=UUID(org_data["id"]),
                        name=org_data["name"],
                        slug=org_data["slug"],
                        retention_days=org_data["retention_days"],
                        is_demo=bool(org_data.get("is_demo", False)),
                        created_by=UUID(org_data["created_by"]),
                        created_at=datetime.fromisoformat(org_data["created_at"]),
                        updated_at=datetime.fromisoformat(org_data["updated_at"]),
                    ),
                    row["role"],
                )
            )
        return results

    async def get_membership(
        self, organization_id: UUID, user_id: UUID
    ) -> MembershipRecord | None:
        res = await self._request(
            "GET",
            "organization_members",
            params={
                "organization_id": f"eq.{organization_id}",
                "user_id": f"eq.{user_id}",
                "select": "id,organization_id,user_id,role,created_at",
                "limit": "1",
            },
        )
        rows = res.json()
        if not rows:
            return None
        row = rows[0]
        return MembershipRecord(
            id=UUID(row["id"]),
            organization_id=UUID(row["organization_id"]),
            user_id=UUID(row["user_id"]),
            role=row["role"],
            created_at=datetime.fromisoformat(row["created_at"]),
        )

    async def create_organization(
        self,
        *,
        name: str,
        slug: str,
        retention_days: int,
        created_by: UUID,
        creator_name: str | None = None,
    ) -> OrganizationRecord:
        res = await self._request(
            "POST",
            "organizations",
            json={
                "name": name.strip(),
                "slug": slug,
                "retention_days": retention_days,
                "created_by": str(created_by),
                "is_demo": False,
            },
        )
        row = res.json()[0]
        org = OrganizationRecord(
            id=UUID(row["id"]),
            name=row["name"],
            slug=row["slug"],
            retention_days=row["retention_days"],
            is_demo=bool(row.get("is_demo", False)),
            created_by=UUID(row["created_by"]),
            created_at=datetime.fromisoformat(row["created_at"]),
            updated_at=datetime.fromisoformat(row["updated_at"]),
        )
        await self._request(
            "POST",
            "organization_members",
            json={
                "organization_id": str(org.id),
                "user_id": str(created_by),
                "role": "admin",
            },
        )
        await self.write_audit_log(
            organization_id=org.id,
            actor_user_id=created_by,
            action="organization.created",
            resource_type="organization",
            resource_id=org.id,
            metadata={"slug": slug},
        )
        return org

    async def list_organization_members(
        self, organization_id: UUID
    ) -> list[MembershipRecord]:
        res = await self._request(
            "GET",
            "organization_members",
            params={
                "organization_id": f"eq.{organization_id}",
                "select": "id,organization_id,user_id,role,created_at,profiles(full_name)",
            },
        )
        rows = res.json()
        return [
            MembershipRecord(
                id=UUID(row["id"]),
                organization_id=UUID(row["organization_id"]),
                user_id=UUID(row["user_id"]),
                role=row["role"],
                full_name=(row.get("profiles") or {}).get("full_name"),
                created_at=datetime.fromisoformat(row["created_at"]),
            )
            for row in rows
        ]

    async def write_audit_log(
        self,
        *,
        organization_id: UUID,
        actor_user_id: UUID | None,
        action: str,
        resource_type: str,
        resource_id: UUID | None = None,
        metadata: dict | None = None,
    ) -> AuditLogRecord:
        res = await self._request(
            "POST",
            "audit_logs",
            json={
                "organization_id": str(organization_id),
                "actor_user_id": str(actor_user_id) if actor_user_id else None,
                "action": action,
                "resource_type": resource_type,
                "resource_id": str(resource_id) if resource_id else None,
                "metadata": metadata or {},
            },
        )
        row = res.json()[0]
        return AuditLogRecord(
            id=UUID(row["id"]),
            organization_id=UUID(row["organization_id"]),
            actor_user_id=UUID(row["actor_user_id"]) if row.get("actor_user_id") else None,
            action=row["action"],
            resource_type=row["resource_type"],
            resource_id=UUID(row["resource_id"]) if row.get("resource_id") else None,
            metadata=row.get("metadata") or {},
            created_at=datetime.fromisoformat(row["created_at"]),
        )

    async def list_audit_logs(self, organization_id: UUID) -> list[AuditLogRecord]:
        res = await self._request(
            "GET",
            "audit_logs",
            params={
                "organization_id": f"eq.{organization_id}",
                "order": "created_at.desc",
                "select": (
                    "id,organization_id,actor_user_id,action,"
                    "resource_type,resource_id,metadata,created_at"
                ),
            },
        )
        return [
            AuditLogRecord(
                id=UUID(row["id"]),
                organization_id=UUID(row["organization_id"]),
                actor_user_id=UUID(row["actor_user_id"]) if row.get("actor_user_id") else None,
                action=row["action"],
                resource_type=row["resource_type"],
                resource_id=UUID(row["resource_id"]) if row.get("resource_id") else None,
                metadata=row.get("metadata") or {},
                created_at=datetime.fromisoformat(row["created_at"]),
            )
            for row in res.json()
        ]
