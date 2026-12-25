from __future__ import annotations

import base64
import json
import time
from dataclasses import dataclass

import httpx
from pydantic import BaseModel, Field, ValidationError

PROMPT_VERSION = "v1.3.0-gemini-3.5-tiered"

SYSTEM_INSTRUCTIONS = (
    "Visual triage analyst. Describe ONLY visible facts. "
    "No names, demographics, emotion, or criminal intent. "
    "Note uncertainties briefly. Output JSON only."
)

USER_PROMPT_TEMPLATE = (
    'Zone "{zone_name}" ({trigger_reason}). {temporal_hint}Return JSON keys: '
    "summary (1 sentence), visible_objects (string[]), observations (string[]), "
    "uncertainties (string[]), scene_lighting (good|dim|glare|unknown), "
    'recommended_review ("human_review_required").'
)

TEMPORAL_HINT = (
    "This is a 3-frame side-by-side temporal storyboard labeled t-2s, t0, t+2s. "
    "Describe observable movement direction/change across frames (e.g., entering, lingering, "
    "exiting, or static). "
)

# Published/tier per-1M-token rates (USD): (input, output)
MODEL_PRICING_PER_1M: dict[str, tuple[float, float]] = {
    "gemini-3.5-flash-lite": (0.10, 0.40),
    "gemini-3.5-flash": (0.30, 2.50),
    "gemini-2.5-flash-lite": (0.10, 0.40),
    "gemini-flash-lite-latest": (0.10, 0.40),
    "gemini-2.5-flash": (0.30, 2.50),
    "gemini-flash-latest": (0.30, 2.50),
}

_shared_client: httpx.AsyncClient | None = None


def _get_client() -> httpx.AsyncClient:
    global _shared_client
    if _shared_client is None or _shared_client.is_closed:
        _shared_client = httpx.AsyncClient(
            timeout=25.0,
            limits=httpx.Limits(max_connections=10, max_keepalive_connections=5),
        )
    return _shared_client


class LiveSnapshotAnalysisSchema(BaseModel):
    summary: str = Field(min_length=5, max_length=600)
    visible_objects: list[str] = Field(default_factory=list)
    observations: list[str] = Field(default_factory=list)
    uncertainties: list[str] = Field(default_factory=list)
    scene_lighting: str = "unknown"
    recommended_review: str = "human_review_required"


@dataclass(frozen=True, slots=True)
class LiveGeminiResult:
    provider: str
    model_name: str
    prompt_version: str
    analysis: LiveSnapshotAnalysisSchema
    input_tokens: int
    output_tokens: int
    latency_ms: float
    estimated_cost_usd: float
    escalated: bool = False
    escalation_reason: str | None = None


def estimate_gemini_cost(model_name: str, input_tokens: int, output_tokens: int) -> float:
    in_rate, out_rate = MODEL_PRICING_PER_1M.get(model_name, (0.30, 2.50))
    return round((input_tokens * in_rate + output_tokens * out_rate) / 1_000_000, 6)


def parse_live_analysis_json(raw_text: str) -> LiveSnapshotAnalysisSchema:
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.strip("`").removeprefix("json").strip()
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Gemini returned invalid JSON: {exc}") from exc
    try:
        return LiveSnapshotAnalysisSchema.model_validate(data)
    except ValidationError as exc:
        raise ValueError(f"Gemini JSON failed schema validation: {exc}") from exc


def should_escalate_to_flash(analysis: LiveSnapshotAnalysisSchema) -> str | None:
    """FinOps routing policy: escalate cheap flash-lite -> flash only when ambiguous."""
    if analysis.scene_lighting in {"dim", "glare", "unknown"}:
        return f"lighting={analysis.scene_lighting}"
    if len(analysis.uncertainties) >= 3:
        return "high_uncertainty"
    return None


async def analyze_snapshot_with_gemini(
    *,
    image_bytes: bytes,
    mime_type: str,
    zone_name: str,
    trigger_reason: str,
    api_key: str,
    model_name: str = "gemini-3.5-flash-lite",
    temporal_mode: bool = False,
    media_resolution: str = "MEDIA_RESOLUTION_LOW",
) -> LiveGeminiResult:
    """Cost-optimized Gemini multimodal REST call (pooled HTTP + header auth + low media res)."""
    if not api_key:
        raise RuntimeError("VLM_API_KEY is not configured in backend/.env.")

    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent"
    prompt = USER_PROMPT_TEMPLATE.format(
        zone_name=zone_name,
        trigger_reason=trigger_reason,
        temporal_hint=TEMPORAL_HINT if temporal_mode else "",
    )
    is_lite = "lite" in model_name.lower()
    gen_config: dict = {
        "temperature": 0.1,
        "responseMimeType": "application/json",
        # Non-lite models (e.g. gemini-3.5-flash) spend reasoning tokens inside maxOutputTokens;
        # use 1024 so structured JSON isn't truncated to ~10 tokens.
        "maxOutputTokens": 450 if is_lite else 1024,
        "mediaResolution": media_resolution,
    }
    if "2.5-flash" in model_name:
        gen_config["thinkingConfig"] = {"thinkingBudget": 0}

    payload = {
        "system_instruction": {"parts": [{"text": SYSTEM_INSTRUCTIONS}]},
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
        "generationConfig": gen_config,
    }

    t0 = time.perf_counter()
    client = _get_client()
    response = await client.post(
        url,
        headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
        json=payload,
    )
    latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)

    if response.status_code != 200:
        detail = response.text[:300]
        raise RuntimeError(f"Gemini API HTTP {response.status_code}: {detail}")

    body = response.json()
    candidates = body.get("candidates") or []
    if not candidates:
        raise RuntimeError("Gemini returned no candidates.")
    parts = (candidates[0].get("content") or {}).get("parts") or []
    raw_text = "".join(p.get("text", "") for p in parts if isinstance(p, dict))
    analysis = parse_live_analysis_json(raw_text)

    usage = body.get("usageMetadata") or {}
    in_tok = int(usage.get("promptTokenCount") or 0)
    out_tok = int(usage.get("candidatesTokenCount") or 0)

    return LiveGeminiResult(
        provider="gemini",
        model_name=model_name,
        prompt_version=PROMPT_VERSION,
        analysis=analysis,
        input_tokens=in_tok,
        output_tokens=out_tok,
        latency_ms=latency_ms,
        estimated_cost_usd=estimate_gemini_cost(model_name, in_tok, out_tok),
    )


async def analyze_snapshot_tiered(
    *,
    image_bytes: bytes,
    mime_type: str,
    zone_name: str,
    trigger_reason: str,
    api_key: str,
    primary_model: str = "gemini-3.5-flash-lite",
    escalation_model: str = "gemini-3.5-flash",
    temporal_mode: bool = False,
    allow_escalation: bool = True,
) -> LiveGeminiResult:
    """Run cheap flash-lite first; escalate to flash only on dim/glare/ambiguous scenes."""
    first = await analyze_snapshot_with_gemini(
        image_bytes=image_bytes,
        mime_type=mime_type,
        zone_name=zone_name,
        trigger_reason=trigger_reason,
        api_key=api_key,
        model_name=primary_model,
        temporal_mode=temporal_mode,
        media_resolution="MEDIA_RESOLUTION_LOW",
    )
    if not allow_escalation or primary_model == escalation_model:
        return first

    reason = should_escalate_to_flash(first.analysis)
    if reason is None:
        return first

    try:
        second = await analyze_snapshot_with_gemini(
            image_bytes=image_bytes,
            mime_type=mime_type,
            zone_name=zone_name,
            trigger_reason=f"{trigger_reason} [escalated:{reason}]",
            api_key=api_key,
            model_name=escalation_model,
            temporal_mode=temporal_mode,
            media_resolution="MEDIA_RESOLUTION_MEDIUM",
        )
    except Exception:
        # Graceful degradation: return primary flash-lite answer if escalation fails
        return first

    return LiveGeminiResult(
        provider=second.provider,
        model_name=second.model_name,
        prompt_version=second.prompt_version,
        analysis=second.analysis,
        input_tokens=first.input_tokens + second.input_tokens,
        output_tokens=first.output_tokens + second.output_tokens,
        latency_ms=round(first.latency_ms + second.latency_ms, 2),
        estimated_cost_usd=round(first.estimated_cost_usd + second.estimated_cost_usd, 6),
        escalated=True,
        escalation_reason=reason,
    )
