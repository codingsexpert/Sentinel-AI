from __future__ import annotations

import base64
import json
import time
from dataclasses import dataclass

import httpx
from pydantic import BaseModel, Field, ValidationError

PROMPT_VERSION = "v1.0.0-live-gemini"

SYSTEM_INSTRUCTIONS = """
You are SentinelAI's visual evidence analyst for a security triage dashboard.
Rules you MUST follow strictly:
- Describe ONLY what is directly visible in the provided camera snapshot.
- NEVER identify any person by name, age, gender, race, or demographic attribute.
- NEVER infer emotion, personality, or criminal intent.
- Explicitly state uncertainties (lighting, occlusion, or context outside this single frame).
- Return ONLY valid JSON matching the exact schema requested.
""".strip()

USER_PROMPT_TEMPLATE = """
Analyze this camera snapshot captured from zone "{zone_name}" ({trigger_reason}).
Return JSON strictly with these keys:
{{
  "summary": "1-2 concise objective sentences describing what is visible.",
  "visible_objects": ["list of visible objects/items, e.g. person, chair, backpack, door"],
  "observations": ["bullet-level factual observations strictly visible in this frame"],
  "uncertainties": ["what cannot be determined from this single snapshot"],
  "scene_lighting": "good | dim | glare | unknown",
  "recommended_review": "human_review_required"
}}
""".strip()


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


def _estimate_gemini_flash_cost(input_tokens: int, output_tokens: int) -> float:
    # Approximate published Gemini 2.5 Flash pricing ($0.30/1M in, $2.50/1M out).
    return round((input_tokens * 0.30 + output_tokens * 2.50) / 1_000_000, 6)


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


async def analyze_snapshot_with_gemini(
    *,
    image_bytes: bytes,
    mime_type: str,
    zone_name: str,
    trigger_reason: str,
    api_key: str,
    model_name: str = "gemini-2.5-flash",
) -> LiveGeminiResult:
    """Call Gemini multimodal REST API (zero heavy SDK needed)."""
    if not api_key:
        raise RuntimeError("VLM_API_KEY is not configured in backend/.env.")

    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent"
    prompt = USER_PROMPT_TEMPLATE.format(zone_name=zone_name, trigger_reason=trigger_reason)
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
        "generationConfig": {
            "temperature": 0.1,
            "responseMimeType": "application/json",
            "maxOutputTokens": 600,
        },
    }

    t0 = time.perf_counter()
    async with httpx.AsyncClient(timeout=25.0) as client:
        response = await client.post(url, params={"key": api_key}, json=payload)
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
        estimated_cost_usd=_estimate_gemini_flash_cost(in_tok, out_tok),
    )
