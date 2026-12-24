from __future__ import annotations

import json
import time
from dataclasses import dataclass
from typing import Literal, Protocol

from pydantic import BaseModel, Field, ValidationError

PROMPT_VERSION = "v1.0.0-grounded-storyboard"


class VlmObservation(BaseModel):
    timestamp_offset_ms: int = Field(ge=0)
    description: str = Field(min_length=5, max_length=500)
    evidence_ids: list[str] = Field(default_factory=list)


class VlmPolicyMatch(BaseModel):
    policy_id: str
    policy_title: str
    chunk_id: str | None = None
    reason: str = Field(min_length=3, max_length=400)


class InvestigationReportSchema(BaseModel):
    """Strict structured output validated on every VLM call."""

    event_summary: str = Field(min_length=5, max_length=600)
    observations: list[VlmObservation] = Field(default_factory=list)
    policy_matches: list[VlmPolicyMatch] = Field(default_factory=list)
    uncertainties: list[str] = Field(default_factory=list)
    grounding_status: Literal["verified", "partial", "failed"] = "partial"
    recommended_review: Literal["human_review_required"] = "human_review_required"


@dataclass(frozen=True, slots=True)
class VlmCallResult:
    provider: str
    model_name: str
    prompt_version: str
    raw_text: str
    report: InvestigationReportSchema
    input_tokens: int
    output_tokens: int
    latency_ms: float
    estimated_cost_usd: float


class BaseVlmAdapter(Protocol):
    provider_name: str
    model_name: str

    def analyze(
        self,
        *,
        incident_summary: str,
        evidence_refs: list[dict],
        policy_chunks: list[dict],
        strict_retry: bool = False,
    ) -> VlmCallResult: ...


def parse_and_validate_vlm_json(raw_text: str) -> InvestigationReportSchema:
    """Strictly parse and validate VLM output; raises ValueError on malformed JSON."""
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.strip("`").removeprefix("json").strip()
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise ValueError(f"VLM returned invalid JSON: {exc}") from exc
    try:
        return InvestigationReportSchema.model_validate(data)
    except ValidationError as exc:
        raise ValueError(f"VLM JSON failed schema validation: {exc}") from exc


class MockVlmAdapter:
    """Deterministic storyboard VLM adapter for zero-key CI tests & local dev."""

    provider_name = "mock"
    model_name = "deterministic-storyboard-mock"

    def __init__(self, scripted_raw_responses: list[str] | None = None) -> None:
        self.scripted = list(scripted_raw_responses) if scripted_raw_responses else []
        self.call_count = 0

    def analyze(
        self,
        *,
        incident_summary: str,
        evidence_refs: list[dict],
        policy_chunks: list[dict],
        strict_retry: bool = False,
    ) -> VlmCallResult:
        t0 = time.perf_counter()
        self.call_count += 1

        if self.scripted:
            raw = self.scripted.pop(0)
        else:
            observations = [
                {
                    "timestamp_offset_ms": int(ev["timestamp_offset_ms"]),
                    "description": (
                        f"Visible frame {ev.get('label', 'snapshot')} captured during "
                        "the candidate rule window."
                    ),
                    "evidence_ids": [str(ev["id"])],
                }
                for ev in evidence_refs[:3]
            ]
            matches = (
                [
                    {
                        "policy_id": str(policy_chunks[0]["policy_id"]),
                        "policy_title": str(policy_chunks[0]["policy_title"]),
                        "chunk_id": str(policy_chunks[0]["chunk_id"]),
                        "reason": "Retrieved via Hybrid Search RRF matching the incident context.",
                    }
                ]
                if policy_chunks
                else []
            )
            uncertainties = [
                "Sampled storyboard covers only a bounded window; prior authorization "
                "cannot be established from video alone."
            ]
            if not policy_chunks:
                uncertainties.append("No matching organization policy was retrieved.")
            raw = json.dumps(
                {
                    "event_summary": incident_summary,
                    "observations": observations,
                    "policy_matches": matches,
                    "uncertainties": uncertainties,
                    "grounding_status": "partial",
                    "recommended_review": "human_review_required",
                }
            )

        report = parse_and_validate_vlm_json(raw)
        latency = round((time.perf_counter() - t0) * 1000.0, 3)
        return VlmCallResult(
            provider=self.provider_name,
            model_name=self.model_name,
            prompt_version=PROMPT_VERSION + ("-retry" if strict_retry else ""),
            raw_text=raw,
            report=report,
            input_tokens=420 + (80 if strict_retry else 0),
            output_tokens=160,
            latency_ms=latency,
            estimated_cost_usd=0.0,
        )
