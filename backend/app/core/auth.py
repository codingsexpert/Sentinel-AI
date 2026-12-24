from __future__ import annotations

from dataclasses import dataclass
from typing import Literal
from uuid import UUID

import httpx
import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import Settings, get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)
bearer_scheme = HTTPBearer(auto_error=False)

OrgRole = Literal["admin", "reviewer"]


@dataclass(frozen=True, slots=True)
class AuthenticatedUser:
    """Verified user identity extracted strictly from a validated JWT."""

    id: UUID
    email: str | None = None
    full_name: str | None = None
    access_token: str = ""


def decode_supabase_jwt(token: str, settings: Settings) -> AuthenticatedUser:
    """Verify a Supabase JWT locally using SUPABASE_JWT_SECRET (HS256)."""
    if not settings.supabase_jwt_secret:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="JWT verification secret is not configured.",
        )
    try:
        payload = jwt.decode(
            token,
            settings.supabase_jwt_secret,
            algorithms=["HS256"],
            audience="authenticated",
            options={"require": ["sub", "exp"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Access token has expired.",
        ) from exc
    except jwt.InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid access token.",
        ) from exc

    user_meta = payload.get("user_metadata") or {}
    try:
        user_id = UUID(str(payload["sub"]))
    except (ValueError, KeyError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid user identifier in access token.",
        ) from exc

    return AuthenticatedUser(
        id=user_id,
        email=payload.get("email"),
        full_name=user_meta.get("full_name"),
        access_token=token,
    )


async def verify_token_via_supabase_api(token: str, settings: Settings) -> AuthenticatedUser:
    """Fallback remote verification against Supabase Auth /auth/v1/user."""
    if not settings.supabase_url or not settings.supabase_anon_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication service is not configured.",
        )
    url = f"{settings.supabase_url.rstrip('/')}/auth/v1/user"
    headers = {
        "apikey": settings.supabase_anon_key,
        "Authorization": f"Bearer {token}",
    }
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            response = await client.get(url, headers=headers)
    except httpx.HTTPError as exc:
        logger.warning("Supabase auth verification request failed")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication provider temporarily unavailable.",
        ) from exc

    if response.status_code != 200:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token.",
        )

    data = response.json()
    meta = data.get("user_metadata") or {}
    return AuthenticatedUser(
        id=UUID(data["id"]),
        email=data.get("email"),
        full_name=meta.get("full_name"),
        access_token=token,
    )


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    settings: Settings = Depends(get_settings),
) -> AuthenticatedUser:
    """Extract and validate the authenticated user from Authorization Bearer header."""
    if (
        credentials is None
        or credentials.scheme.lower() != "bearer"
        or not credentials.credentials
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing bearer access token.",
        )
    token = credentials.credentials
    if settings.supabase_jwt_secret:
        return decode_supabase_jwt(token, settings)
    return await verify_token_via_supabase_api(token, settings)


def get_foundation_repo(request: Request):
    """Retrieve the configured FoundationRepository from app.state."""
    return request.app.state.foundation_repo


def get_operations_repo(request: Request):
    """Retrieve the configured OperationsRepository from app.state."""
    return request.app.state.operations_repo


async def require_org_membership(
    organization_id: UUID,
    allowed_roles: tuple[OrgRole, ...],
    user: AuthenticatedUser,
    repo,
) -> OrgRole:
    """Verify server-side membership and role for an organization."""
    membership = await repo.get_membership(organization_id=organization_id, user_id=user.id)
    if membership is None:
        # Return 403 consistently without leaking existence to outsiders
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have access to this organization.",
        )
    if membership.role not in allowed_roles:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient organization role for this action.",
        )
    return membership.role
