from __future__ import annotations

import time
from dataclasses import dataclass

from app.core.config import Settings
from app.observability.langfuse_client import _get_client, is_langfuse_configured
from app.vlm.gemini import PROMPT_VERSION, SYSTEM_INSTRUCTIONS


@dataclass(frozen=True, slots=True)
class ManagedPrompt:
    text: str
    version: str
    source: str  # "langfuse" | "local"


_prompt_cache: dict[str, tuple[ManagedPrompt, float]] = {}
_PROMPT_TTL_SEC = 300.0


def clear_prompt_cache() -> None:
    _prompt_cache.clear()


async def get_managed_system_prompt(settings: Settings) -> ManagedPrompt:
    """Fetch versioned system prompt from Langfuse Prompt Management with 5m TTL cache.

    Falls back immediately to local SYSTEM_INSTRUCTIONS when unconfigured or offline.
    """
    prompt_name = settings.langfuse_prompt_name.strip() or "sentinelai-triage-system"
    if not is_langfuse_configured(settings):
        return ManagedPrompt(text=SYSTEM_INSTRUCTIONS, version=PROMPT_VERSION, source="local")

    now = time.monotonic()
    cached = _prompt_cache.get(prompt_name)
    if cached is not None and now < cached[1]:
        return cached[0]

    url = f"{settings.langfuse_host.rstrip('/')}/api/public/v2/prompts/{prompt_name}"
    try:
        resp = await _get_client().get(
            url,
            auth=(settings.langfuse_public_key, settings.langfuse_secret_key),
        )
        if resp.status_code == 200:
            data = resp.json() or {}
            text = str(data.get("prompt") or "").strip()
            ver = str(data.get("version") or "remote")
            if text:
                managed = ManagedPrompt(text=text, version=f"langfuse-v{ver}", source="langfuse")
                _prompt_cache[prompt_name] = (managed, now + _PROMPT_TTL_SEC)
                return managed
    except Exception:
        pass

    fallback = ManagedPrompt(text=SYSTEM_INSTRUCTIONS, version=PROMPT_VERSION, source="local")
    _prompt_cache[prompt_name] = (fallback, now + 60.0)
    return fallback
