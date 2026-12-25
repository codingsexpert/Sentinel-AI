from __future__ import annotations

import json
from datetime import UTC, datetime

import httpx

from app.core.config import Settings
from app.core.logging import get_logger

logger = get_logger(__name__)

_redis_client: httpx.AsyncClient | None = None


def _get_client() -> httpx.AsyncClient:
    global _redis_client
    if _redis_client is None or _redis_client.is_closed:
        _redis_client = httpx.AsyncClient(
            timeout=3.0,
            limits=httpx.Limits(max_connections=12, max_keepalive_connections=6),
        )
    return _redis_client


async def close_redis_client() -> None:
    global _redis_client
    if _redis_client is not None and not _redis_client.is_closed:
        await _redis_client.aclose()
        _redis_client = None


def is_redis_configured(settings: Settings) -> bool:
    return bool(settings.upstash_redis_rest_url and settings.upstash_redis_rest_token)


def _headers(settings: Settings) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {settings.upstash_redis_rest_token}",
        "Content-Type": "application/json",
    }


async def _exec(settings: Settings, command: list[str | int | float]) -> object | None:
    """Run a single Upstash Redis REST command. Returns None when unconfigured or on error."""
    if not is_redis_configured(settings):
        return None
    url = settings.upstash_redis_rest_url.rstrip("/")
    try:
        resp = await _get_client().post(url, headers=_headers(settings), json=command)
        if resp.status_code != 200:
            return None
        return resp.json().get("result")
    except Exception:
        logger.warning("Upstash Redis command failed; falling back to local mode")
        return None


async def redis_check_rate_limit(
    settings: Settings,
    *,
    key: str,
    max_requests: int,
    window_seconds: int = 60,
) -> bool | None:
    """Atomic distributed rate-limit check via INCR + EXPIRE.

    Returns True (allowed), False (blocked), or None (Redis unavailable -> use local fallback).
    """
    full_key = f"sentinel:rl:{key}"
    count = await _exec(settings, ["INCR", full_key])
    if count is None:
        return None
    try:
        n = int(count)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    if n == 1:
        await _exec(settings, ["EXPIRE", full_key, window_seconds])
    return n <= max_requests


async def redis_add_daily_spend(settings: Settings, *, cost_usd: float) -> float | None:
    """Atomically increment UTC daily spend counter in Redis (survives serverless restarts)."""
    day = datetime.now(UTC).date().isoformat()
    key = f"sentinel:spend:{day}"
    result = await _exec(settings, ["INCRBYFLOAT", key, round(cost_usd, 6)])
    if result is None:
        return None
    await _exec(settings, ["EXPIRE", key, 172800])  # 48h TTL
    try:
        return round(float(result), 6)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None


async def redis_get_daily_spend(settings: Settings) -> float | None:
    day = datetime.now(UTC).date().isoformat()
    result = await _exec(settings, ["GET", f"sentinel:spend:{day}"])
    if result is None:
        return None
    try:
        return round(float(result), 6)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None


async def redis_cache_get(settings: Settings, key: str) -> dict | None:
    raw = await _exec(settings, ["GET", f"sentinel:cache:{key}"])
    if not isinstance(raw, str):
        return None
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else None
    except json.JSONDecodeError:
        return None


async def redis_cache_set(
    settings: Settings,
    key: str,
    value: dict,
    *,
    ttl_seconds: int = 120,
) -> bool:
    result = await _exec(
        settings,
        ["SET", f"sentinel:cache:{key}", json.dumps(value), "EX", ttl_seconds],
    )
    return result == "OK"
