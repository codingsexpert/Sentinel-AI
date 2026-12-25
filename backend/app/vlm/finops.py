from __future__ import annotations

import base64
from datetime import datetime


def is_within_active_hours(
    now_utc: datetime,
    *,
    start_hour_utc: int | None,
    end_hour_utc: int | None,
) -> bool:
    """Return False during authorized open hours so VLM cost stays strictly $0."""
    if start_hour_utc is None or end_hour_utc is None:
        return True
    if start_hour_utc == end_hour_utc:
        return True
    hour = now_utc.hour
    if start_hour_utc < end_hour_utc:
        return start_hour_utc <= hour < end_hour_utc
    # Overnight window (e.g., 22:00 -> 06:00 UTC)
    return hour >= start_hour_utc or hour < end_hour_utc


def build_batch_request_line(
    *,
    custom_id: str,
    image_bytes: bytes,
    mime_type: str,
    prompt: str,
    media_resolution: str = "MEDIA_RESOLUTION_LOW",
) -> dict:
    """Build a Gemini Batch API JSONL entry (~50% cheaper for overnight clip triage)."""
    return {
        "key": custom_id,
        "request": {
            "contents": [
                {
                    "parts": [
                        {"text": prompt},
                        {
                            "inline_data": {
                                "mime_type": mime_type,
                                "data": base64.b64encode(image_bytes).decode("ascii"),
                            }
                        },
                    ]
                }
            ],
            "generationConfig": {
                "temperature": 0.1,
                "responseMimeType": "application/json",
                "maxOutputTokens": 360,
                "mediaResolution": media_resolution,
            },
        },
    }


def build_context_cache_payload(
    *,
    model_name: str,
    system_instruction: str,
    policy_corpus: str,
    ttl_seconds: int = 3600,
) -> dict:
    """Build Gemini Context Caching payload (~75-90% input discount on repeated SOP prompts)."""
    return {
        "model": f"models/{model_name}",
        "displayName": "sentinelai-sop-cache",
        "systemInstruction": {"parts": [{"text": system_instruction}]},
        "contents": [{"role": "user", "parts": [{"text": policy_corpus}]}],
        "ttl": f"{ttl_seconds}s",
    }
