"""SentinelAI Evaluation Harness — VLM Grounding & Hallucination Guardrail Benchmark.

Compares raw single-pass unverified output vs Cyclic Grounding-Checked Workflow
on adversarial cases (valid, recoverable hallucination, persistent hallucination).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from app.agents.grounding_verifier import verify_report_grounding  # noqa: E402
from app.agents.workflow import CyclicInvestigationWorkflow  # noqa: E402
from app.rag.hybrid_retriever import HybridPolicyRetriever, PolicyDocument  # noqa: E402
from app.vlm.adapter import MockVlmAdapter, parse_and_validate_vlm_json  # noqa: E402


def main() -> None:
    org_id = uuid4()
    retriever = HybridPolicyRetriever()
    retriever.index_policy(
        PolicyDocument(
            id=uuid4(),
            organization_id=org_id,
            title="After-Hours Restricted Area",
            policy_code="SOP-104",
            content="Zone A restricted 22:00 to 06:00 UTC. Escalate to human review.",
        )
    )

    bad_payload = json.dumps(
        {
            "event_summary": "A person entered Restricted Bay A.",
            "observations": [
                {
                    "timestamp_offset_ms": 8200,
                    "description": "Seen inside the bay.",
                    "evidence_ids": ["hallucinated-ev-999"],
                }
            ],
            "policy_matches": [],
            "uncertainties": [],
            "grounding_status": "verified",
            "recommended_review": "human_review_required",
        }
    )

    cases = [
        ("clean_grounded", []),
        ("recoverable_hallucination", [bad_payload]),
        ("persistent_hallucination", [bad_payload, bad_payload, bad_payload]),
    ]

    raw_passed = 0
    guarded_unsupported_leaked = 0
    guarded_recovered = 0
    total_retries = 0

    for _name, scripted in cases:
        ev_id = "ev-real-1"
        ev_refs = [{"id": ev_id, "label": "entry", "timestamp_offset_ms": 8200}]

        # Baseline: raw single-pass without verifier/retry
        raw_vlm = MockVlmAdapter(scripted_raw_responses=list(scripted))
        raw_res = raw_vlm.analyze(
            incident_summary="A person entered Restricted Bay A.",
            evidence_refs=ev_refs,
            policy_chunks=[],
        )
        raw_check = verify_report_grounding(
            report=parse_and_validate_vlm_json(raw_res.raw_text),
            valid_evidence_ids={ev_id},
            valid_policy_ids=set(),
            valid_chunk_ids=set(),
            clip_duration_ms=20000,
        )
        if raw_check.passed:
            raw_passed += 1

        # SentinelAI: cyclic workflow with deterministic grounding verifier
        guarded_vlm = MockVlmAdapter(scripted_raw_responses=list(scripted))
        wf = CyclicInvestigationWorkflow(retriever=retriever, vlm=guarded_vlm, max_retries=2)
        state = wf.run(
            incident_id=uuid4(),
            organization_id=org_id,
            incident_summary="A person entered Restricted Bay A.",
            clip_duration_ms=20000,
            evidence_refs=ev_refs,
            policy_query="SOP-104",
        )
        total_retries += state.retry_count
        if state.grounding_status == "verified":
            guarded_recovered += 1
        # Check whether ANY hallucinated evidence_id leaked into final saved report
        final_eids = {
            eid for obs in (state.report.observations if state.report else []) for eid in obs.evidence_ids
        }
        if "hallucinated-ev-999" in final_eids:
            guarded_unsupported_leaked += 1

    n = len(cases)
    report = {
        "eval_type": "vlm_grounding",
        "dataset_version": "synthetic-v1",
        "is_synthetic": True,
        "cases": n,
        "baseline_single_pass_grounded_rate": round(raw_passed / n, 4),
        "baseline_unsupported_leak_rate": round((n - raw_passed) / n, 4),
        "sentinelai_verified_rate": round(guarded_recovered / n, 4),
        "sentinelai_unsupported_leak_rate": round(guarded_unsupported_leaked / n, 4),
        "total_retries_triggered": total_retries,
    }
    out_path = ROOT / "eval" / "reports" / "vlm_grounding_report.json"
    out_path.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
