from __future__ import annotations

import httpx

from app.core.config import Settings
from app.core.logging import get_logger

logger = get_logger(__name__)

_qstash_client: httpx.AsyncClient | None = None


def _get_client() -> httpx.AsyncClient:
    global _qstash_client
    if _qstash_client is None or _qstash_client.is_closed:
        _qstash_client = httpx.AsyncClient(
            timeout=6.0,
            limits=httpx.Limits(max_connections=8, max_keepalive_connections=4),
        )
    return _qstash_client


async def close_qstash_client() -> None:
    global _qstash_client
    if _qstash_client is not None and not _qstash_client.is_closed:
        await _qstash_client.aclose()
        _qstash_client = None


def is_qstash_configured(settings: Settings) -> bool:
    return bool(settings.qstash_url and settings.qstash_token)


async def publish_async_job(
    settings: Settings,
    *,
    destination_url: str,
    payload: dict,
    deduplication_id: str | None = None,
    retries: int = 3,
) -> dict:
    """Publish a durable background job via Upstash QStash (retries + deduplication).

    Falls back to {"queued": False, "mode": "local"} when QStash is not configured.
    """
    if not is_qstash_configured(settings):
        return {"queued": False, "mode": "local_unconfigured"}

    publish_url = f"{settings.qstash_url.rstrip('/')}/v2/publish/{destination_url}"
    headers = {
        "Authorization": f"Bearer {settings.qstash_token}",
        "Content-Type": "application/json",
        "Upstash-Retries": str(max(0, min(5, retries))),
    }
    if deduplication_id:
        headers["Upstash-Deduplication-Id"] = deduplication_id[:128]

    try:
        resp = await _get_client().post(publish_url, headers=headers, json=payload)
        if resp.status_code in (200, 201, 202):
            body = resp.json() if resp.content else {}
            return {
                "queued": True,
                "mode": "upstash_qstash",
                "message_id": body.get("messageId"),
            }
        logger.warning(
            "QStash publish returned non-2xx",
            extra={"extra_fields": {"status_code": resp.status_code}},
        )
        return {"queued": False, "mode": "qstash_error", "status_code": resp.status_code}
    except Exception:
        logger.warning("QStash publish failed due to network error")
        return {"queued": False, "mode": "network_error"}
