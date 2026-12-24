from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.vlm.adapter import InvestigationReportSchema

# Phrases forbidden by SentinelAI privacy & ethics ADR 003.
_FORBIDDEN_PATTERNS = [
    re.compile(r"\b(criminal intent|guilty|suspect identified as|thief|shoplifter)\b", re.I),
    re.compile(r"\b(age \d{2}|emotion(?:al)? state|angry|nervous|race|ethnicity)\b", re.I),
]


@dataclass
class GroundingVerificationResult:
    passed: bool
    errors: list[str] = field(default_factory=list)
    total_citations: int = 0
    valid_citations: int = 0
    sanitized_report: InvestigationReportSchema | None = None

    @property
    def grounding_rate(self) -> float:
        if self.total_citations == 0:
            return 1.0 if self.passed else 0.0
        return round(self.valid_citations / self.total_citations, 4)


def verify_report_grounding(
    *,
    report: InvestigationReportSchema,
    valid_evidence_ids: set[str],
    valid_policy_ids: set[str],
    valid_chunk_ids: set[str],
    clip_duration_ms: int,
    strip_invalid: bool = False,
) -> GroundingVerificationResult:
    """Deterministic Python verifier — never blindly trusts LLM citations or claims."""
    errors: list[str] = []
    total_citations = 0
    valid_citations = 0

    kept_observations = []
    for idx, obs in enumerate(report.observations):
        obs_ok = True
        if obs.timestamp_offset_ms < 0 or obs.timestamp_offset_ms > clip_duration_ms:
            errors.append(
                f"Observation[{idx}] timestamp {obs.timestamp_offset_ms}ms out of bounds "
                f"[0, {clip_duration_ms}]."
            )
            obs_ok = False

        kept_eids: list[str] = []
        if not obs.evidence_ids:
            errors.append(f"Observation[{idx}] cites no evidence_id.")
            obs_ok = False
        for eid in obs.evidence_ids:
            total_citations += 1
            if eid in valid_evidence_ids:
                valid_citations += 1
                kept_eids.append(eid)
            else:
                errors.append(f"Observation[{idx}] cites unknown evidence_id '{eid}'.")
                obs_ok = False

        for pattern in _FORBIDDEN_PATTERNS:
            if pattern.search(obs.description):
                errors.append(f"Observation[{idx}] contains prohibited intent/identity claim.")
                obs_ok = False

        if strip_invalid:
            if kept_eids and obs.timestamp_offset_ms <= clip_duration_ms:
                kept_observations.append(obs.model_copy(update={"evidence_ids": kept_eids}))
        elif obs_ok:
            kept_observations.append(obs)

    for pattern in _FORBIDDEN_PATTERNS:
        if pattern.search(report.event_summary):
            errors.append("event_summary contains prohibited intent/identity claim.")

    kept_policies = []
    for idx, pm in enumerate(report.policy_matches):
        total_citations += 1
        policy_ok = pm.policy_id in valid_policy_ids
        chunk_ok = pm.chunk_id is None or pm.chunk_id in valid_chunk_ids
        if policy_ok and chunk_ok:
            valid_citations += 1
            kept_policies.append(pm)
        else:
            errors.append(
                f"policy_matches[{idx}] references unretrieved policy/chunk "
                f"({pm.policy_id}/{pm.chunk_id})."
            )

    passed = len(errors) == 0
    sanitized: InvestigationReportSchema | None = None
    if strip_invalid:
        uncertainties = list(report.uncertainties)
        if errors:
            uncertainties.append(
                "One or more ungrounded citations were stripped by the deterministic verifier; "
                "human review is required."
            )
        sanitized = report.model_copy(
            update={
                "observations": kept_observations,
                "policy_matches": kept_policies,
                "uncertainties": uncertainties,
                "grounding_status": "verified"
                if passed
                else ("partial" if kept_observations else "failed"),
                "recommended_review": "human_review_required",
            }
        )

    return GroundingVerificationResult(
        passed=passed,
        errors=errors,
        total_citations=total_citations,
        valid_citations=valid_citations,
        sanitized_report=sanitized,
    )
