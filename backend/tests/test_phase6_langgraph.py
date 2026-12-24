from __future__ import annotations

import json
from uuid import uuid4

from app.agents.workflow import CyclicInvestigationWorkflow
from app.rag.hybrid_retriever import HybridPolicyRetriever, PolicyDocument
from app.vlm.adapter import MockVlmAdapter


def _build_retriever(org_id):
    retriever = HybridPolicyRetriever()
    retriever.index_policy(
        PolicyDocument(
            id=uuid4(),
            organization_id=org_id,
            title="After-Hours Restricted Area Protocol",
            policy_code="SOP-104",
            content="Zone A is restricted between 22:00 and 06:00 UTC. Escalate to human review.",
        )
    )
    return retriever


def test_cyclic_workflow_verifies_grounded_report_without_retry():
    org_id = uuid4()
    vlm = MockVlmAdapter()
    wf = CyclicInvestigationWorkflow(retriever=_build_retriever(org_id), vlm=vlm, max_retries=2)
    state = wf.run(
        incident_id=uuid4(),
        organization_id=org_id,
        incident_summary="A person remained inside Restricted Bay A for 3.2s.",
        clip_duration_ms=20000,
        evidence_refs=[{"id": "ev-1", "label": "entry", "timestamp_offset_ms": 8200}],
        policy_query="SOP-104 restricted zone",
    )
    assert state.grounding_status == "verified"
    assert state.retry_count == 0
    assert vlm.call_count == 1
    assert state.validation_errors == []
    assert any(n.node == "human_review_queue" for n in state.node_trace)


def test_cyclic_workflow_retries_on_hallucinated_citation_then_recovers():
    org_id = uuid4()
    bad_response = json.dumps(
        {
            "event_summary": "A person entered with criminal intent.",
            "observations": [
                {
                    "timestamp_offset_ms": 99999,  # out of bounds
                    "description": "Seen near doorway.",
                    "evidence_ids": ["fake-evidence-id"],  # hallucinated ID
                }
            ],
            "policy_matches": [],
            "uncertainties": [],
            "grounding_status": "verified",
            "recommended_review": "human_review_required",
        }
    )
    # First call hallucinates; second call (auto-generated valid mock) recovers!
    vlm = MockVlmAdapter(scripted_raw_responses=[bad_response])
    wf = CyclicInvestigationWorkflow(retriever=_build_retriever(org_id), vlm=vlm, max_retries=2)
    state = wf.run(
        incident_id=uuid4(),
        organization_id=org_id,
        incident_summary="A person entered Restricted Bay A.",
        clip_duration_ms=20000,
        evidence_refs=[{"id": "ev-real-1", "label": "entry", "timestamp_offset_ms": 8200}],
        policy_query="SOP-104",
    )
    assert vlm.call_count == 2
    assert state.retry_count == 1
    assert state.grounding_status == "verified"
    assert any(n.node == "refine_context_and_retry" for n in state.node_trace)


def test_cyclic_workflow_caps_retries_and_strips_persistent_hallucinations():
    org_id = uuid4()
    persistent_bad = json.dumps(
        {
            "event_summary": "Person lingered near zone.",
            "observations": [
                {
                    "timestamp_offset_ms": 5000,
                    "description": "Unverified claim.",
                    "evidence_ids": ["nonexistent-id"],
                }
            ],
            "policy_matches": [],
            "uncertainties": [],
            "grounding_status": "verified",
            "recommended_review": "human_review_required",
        }
    )
    vlm = MockVlmAdapter(scripted_raw_responses=[persistent_bad, persistent_bad, persistent_bad])
    wf = CyclicInvestigationWorkflow(retriever=_build_retriever(org_id), vlm=vlm, max_retries=2)
    state = wf.run(
        incident_id=uuid4(),
        organization_id=org_id,
        incident_summary="Person entered zone.",
        clip_duration_ms=20000,
        evidence_refs=[{"id": "ev-1", "label": "entry", "timestamp_offset_ms": 5000}],
        policy_query="SOP-104",
    )
    # Initial + 2 retries = 3 total calls max (no infinite loop!)
    assert vlm.call_count == 3
    assert state.retry_count == 2
    assert state.grounding_status == "failed"
    assert state.report is not None
    assert state.report.observations == []
    assert any("stripped" in u.lower() for u in state.report.uncertainties)
