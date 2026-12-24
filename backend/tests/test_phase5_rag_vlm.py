from __future__ import annotations

import json
from uuid import uuid4

import pytest

from app.rag.hybrid_retriever import HybridPolicyRetriever, PolicyDocument
from app.vlm.adapter import MockVlmAdapter, parse_and_validate_vlm_json


def test_hybrid_rag_tenant_isolation_and_exact_sop_code_ranking():
    retriever = HybridPolicyRetriever()
    org_a, org_b = uuid4(), uuid4()

    p_general = PolicyDocument(
        id=uuid4(),
        organization_id=org_a,
        title="General Access Guidelines",
        policy_code="SOP-010",
        content=(
            "Staff entering warehouse areas should follow safety guidelines "
            "and wear high-visibility vests during all shifts."
        ),
    )
    p_exact = PolicyDocument(
        id=uuid4(),
        organization_id=org_a,
        title="After-Hours Restricted Area Protocol",
        policy_code="SOP-104",
        content=(
            "Zone A is restricted between 22:00 and 06:00 UTC. Any person detected "
            "requires human review before escalation."
        ),
    )
    p_other_org = PolicyDocument(
        id=uuid4(),
        organization_id=org_b,
        title="Secret Org B Policy",
        policy_code="SOP-104",
        content="SOP-104 confidential rule belonging strictly to Org B.",
    )
    p_inactive = PolicyDocument(
        id=uuid4(),
        organization_id=org_a,
        title="Deprecated Policy",
        policy_code="SOP-104-OLD",
        content="Old SOP-104 text no longer active.",
        is_active=False,
    )

    for p in (p_general, p_exact, p_other_org, p_inactive):
        retriever.index_policy(p)

    results = retriever.search(
        organization_id=org_a,
        query="SOP-104 restricted zone 22:00",
        top_k=5,
        mode="hybrid",
    )
    assert len(results) >= 1
    assert results[0].policy_code == "SOP-104"
    assert results[0].policy_id == p_exact.id
    # Strict org isolation + active version filter
    assert all(r.policy_id != p_other_org.id for r in results)
    assert all(r.policy_id != p_inactive.id for r in results)

    # Empty org returns zero results
    empty = retriever.search(organization_id=uuid4(), query="SOP-104")
    assert empty == []


def test_vlm_rejects_malformed_json_and_handles_missing_policy():
    with pytest.raises(ValueError, match="invalid JSON"):
        parse_and_validate_vlm_json("{not valid json")

    with pytest.raises(ValueError, match="schema validation"):
        parse_and_validate_vlm_json(json.dumps({"unexpected": True}))

    vlm = MockVlmAdapter()
    res = vlm.analyze(
        incident_summary="A person entered Restricted Bay A.",
        evidence_refs=[{"id": "ev-1", "label": "entry", "timestamp_offset_ms": 8200}],
        policy_chunks=[],
    )
    assert res.report.policy_matches == []
    assert any("no matching organization policy" in u.lower() for u in res.report.uncertainties)
    assert res.report.recommended_review == "human_review_required"
