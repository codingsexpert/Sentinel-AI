from __future__ import annotations

import time
from datetime import UTC, datetime
from uuid import uuid4

import httpx

from app.core.config import Settings
from app.core.logging import get_logger

logger = get_logger(__name__)

_store_client: httpx.AsyncClient | None = None
_cached_org: tuple[str, float] | None = None
_ORG_CACHE_TTL_SEC = 300.0


def _get_client() -> httpx.AsyncClient:
    global _store_client
    if _store_client is None or _store_client.is_closed:
        _store_client = httpx.AsyncClient(
            timeout=8.0,
            limits=httpx.Limits(max_connections=12, max_keepalive_connections=6),
        )
    return _store_client


async def close_live_store_client() -> None:
    global _store_client
    if _store_client is not None and not _store_client.is_closed:
        await _store_client.aclose()
        _store_client = None


def _headers(settings: Settings, *, return_rep: bool = False) -> dict[str, str]:
    h = {
        "apikey": settings.supabase_service_role_key,
        "Content-Type": "application/json",
    }
    if not settings.supabase_service_role_key.startswith("sb_secret_"):
        h["Authorization"] = f"Bearer {settings.supabase_service_role_key}"
    if return_rep:
        h["Prefer"] = "return=representation"
    return h


def _utc_day_start_iso() -> str:
    now = datetime.now(UTC)
    return datetime(now.year, now.month, now.day, tzinfo=UTC).isoformat()


async def get_demo_org_id(settings: Settings) -> str | None:
    """Resolve and cache the demo organization UUID from Supabase."""
    global _cached_org
    if not settings.supabase_configured:
        return None
    now = time.monotonic()
    if _cached_org is not None and now < _cached_org[1]:
        return _cached_org[0]

    url = f"{settings.supabase_url.rstrip('/')}/rest/v1/organizations"
    try:
        resp = await _get_client().get(
            url,
            headers=_headers(settings),
            params={"is_demo": "eq.true", "select": "id", "limit": "1"},
        )
        if resp.status_code == 200:
            rows = resp.json() or []
            if rows:
                org_id = str(rows[0]["id"])
                _cached_org = (org_id, now + _ORG_CACHE_TTL_SEC)
                return org_id
    except Exception:
        logger.warning("Failed to resolve demo organization from Supabase")
    return None


async def fetch_persistent_daily_spend(settings: Settings) -> dict | None:
    """Aggregate today's UTC VLM spend across all serverless instances via Supabase audit_logs."""
    org_id = await get_demo_org_id(settings)
    if not org_id:
        return None

    url = f"{settings.supabase_url.rstrip('/')}/rest/v1/audit_logs"
    try:
        resp = await _get_client().get(
            url,
            headers=_headers(settings),
            params={
                "organization_id": f"eq.{org_id}",
                "action": "eq.live_vlm_call",
                "created_at": f"gte.{_utc_day_start_iso()}",
                "select": "metadata",
                "limit": "1000",
            },
        )
        if resp.status_code != 200:
            return None
        rows = resp.json() or []
        calls = 0
        tokens_in = 0
        tokens_out = 0
        total_cost = 0.0
        escalations = 0
        for row in rows:
            meta = row.get("metadata") or {}
            calls += 1
            tokens_in += int(meta.get("input_tokens") or 0)
            tokens_out += int(meta.get("output_tokens") or 0)
            total_cost += float(meta.get("cost_usd") or 0.0)
            if meta.get("escalated"):
                escalations += 1
        return {
            "calls": calls,
            "tokens_in": tokens_in,
            "tokens_out": tokens_out,
            "total_cost_usd": round(total_cost, 6),
            "escalations_to_flash": escalations,
        }
    except Exception:
        logger.warning("Failed to read persistent daily spend from Supabase")
        return None


async def persist_live_vlm_event(
    settings: Settings,
    *,
    zone_name: str,
    trigger_reason: str,
    model_name: str,
    summary: str,
    input_tokens: int,
    output_tokens: int,
    cost_usd: float,
    latency_ms: float,
    escalated: bool,
    safety_checked: bool,
    langfuse_trace_id: str | None = None,
) -> str | None:
    """Persist a live VLM call into Supabase audit_logs + incidents (no raw image stored)."""
    org_id = await get_demo_org_id(settings)
    if not org_id:
        return None

    base = f"{settings.supabase_url.rstrip('/')}/rest/v1"
    client = _get_client()
    incident_id: str | None = None

    try:
        inc_resp = await client.post(
            f"{base}/incidents",
            headers=_headers(settings, return_rep=True),
            json={
                "organization_id": org_id,
                "incident_type": "live_snapshot_triage",
                "severity": "medium",
                "status": "needs_review",
                "dedupe_key": f"live-{uuid4().hex[:12]}",
                "started_at_ms": 0,
                "ended_at_ms": 0,
                "summary": summary[:600],
                "funnel_metrics": {
                    "zone_name": zone_name,
                    "trigger_reason": trigger_reason,
                    "model_name": model_name,
                    "input_tokens": input_tokens,
                    "output_tokens": output_tokens,
                    "estimated_cost_usd": cost_usd,
                    "latency_ms": latency_ms,
                    "safety_checked": safety_checked,
                    "langfuse_trace_id": langfuse_trace_id,
                },
                "is_demo": True,
            },
        )
        if inc_resp.status_code in (200, 201):
            created = inc_resp.json() or []
            if created:
                incident_id = str(created[0]["id"])
    except Exception:
        logger.warning("Failed to persist live incident in Supabase")

    try:
        await client.post(
            f"{base}/audit_logs",
            headers=_headers(settings),
            json={
                "organization_id": org_id,
                "action": "live_vlm_call",
                "resource_type": "vlm_snapshot",
                "resource_id": incident_id,
                "metadata": {
                    "zone_name": zone_name,
                    "model_name": model_name,
                    "input_tokens": input_tokens,
                    "output_tokens": output_tokens,
                    "cost_usd": cost_usd,
                    "latency_ms": latency_ms,
                    "escalated": escalated,
                    "langfuse_trace_id": langfuse_trace_id,
                },
            },
        )
    except Exception:
        logger.warning("Failed to persist live VLM audit cost row in Supabase")

    return incident_id


async def list_persisted_live_incidents(settings: Settings, *, limit: int = 30) -> list[dict]:
    """Read real persisted live incidents from Supabase for /incidents and /dashboard."""
    org_id = await get_demo_org_id(settings)
    if not org_id:
        return []
    url = f"{settings.supabase_url.rstrip('/')}/rest/v1/incidents"
    try:
        resp = await _get_client().get(
            url,
            headers=_headers(settings),
            params={
                "organization_id": f"eq.{org_id}",
                "order": "created_at.desc",
                "limit": str(max(1, min(100, limit))),
                "select": "id,incident_type,severity,status,summary,funnel_metrics,created_at",
            },
        )
        if resp.status_code == 200:
            return resp.json() or []
    except Exception:
        logger.warning("Failed to fetch persisted incidents from Supabase")
    return []


async def review_persisted_live_incident(
    settings: Settings,
    *,
    incident_id: str,
    decision: str,
    reason: str | None = None,
) -> bool:
    """Update incident review status (confirmed / dismissed) in Supabase."""
    org_id = await get_demo_org_id(settings)
    if not org_id or decision not in {"confirmed", "dismissed"}:
        return False
    base = f"{settings.supabase_url.rstrip('/')}/rest/v1"
    client = _get_client()
    try:
        resp = await client.patch(
            f"{base}/incidents",
            headers=_headers(settings),
            params={"id": f"eq.{incident_id}", "organization_id": f"eq.{org_id}"},
            json={"status": decision},
        )
        if resp.status_code not in (200, 204):
            return False
        await client.post(
            f"{base}/audit_logs",
            headers=_headers(settings),
            json={
                "organization_id": org_id,
                "action": f"incident_{decision}",
                "resource_type": "incident",
                "resource_id": incident_id,
                "metadata": {"reason": reason} if reason else {},
            },
        )
        return True
    except Exception:
        logger.warning("Failed to update incident review status in Supabase")
        return False
