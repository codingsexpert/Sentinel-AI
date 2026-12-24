"""SentinelAI Evaluation Harness — Hybrid RAG Retrieval Benchmark.

Compares Vector-only vs FTS-only vs Hybrid RRF (`pgvector` + `tsvector` + RRF)
on a deterministic synthetic policy QA suite, plus cross-org leakage check.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from app.rag.hybrid_retriever import HybridPolicyRetriever, PolicyDocument  # noqa: E402


def main() -> None:
    retriever = HybridPolicyRetriever()
    org_a, org_b = uuid4(), uuid4()

    docs = [
        ("SOP-104", "After-Hours Restricted Area", "Zone A restricted 22:00 to 06:00 UTC. Escalate to human review."),
        ("SOP-010", "General Warehouse Access", "All staff must wear high-visibility vests inside loading zones."),
        ("SOP-208", "Vehicle Staging Protocol", "Delivery trucks may park in Bay B up to 45 minutes with hazard lights."),
        ("SOP-315", "Door Propping Alert", "Emergency exit doors must not remain open longer than 60 seconds."),
    ]
    id_by_code: dict[str, object] = {}
    for code, title, content in docs:
        doc = PolicyDocument(id=uuid4(), organization_id=org_a, title=title, policy_code=code, content=content)
        retriever.index_policy(doc)
        id_by_code[code] = doc.id

    # Cross-org decoy sharing exact same policy code
    secret_org_b = PolicyDocument(
        id=uuid4(),
        organization_id=org_b,
        title="Confidential Org B Policy",
        policy_code="SOP-104",
        content="SOP-104 Zone A secret instructions belonging strictly to Org B.",
    )
    retriever.index_policy(secret_org_b)

    qa_pairs = [
        ("SOP-104 restricted zone 22:00", "SOP-104"),
        ("high visibility vests loading", "SOP-010"),
        ("SOP-208 hazard lights Bay B", "SOP-208"),
        ("emergency exit door 60 seconds", "SOP-315"),
        ("SOP-315 open longer", "SOP-315"),
        ("after hours Zone A UTC", "SOP-104"),
    ]

    results = []
    for mode in ("vector", "fts", "hybrid"):
        hits_at_3 = 0
        mrr_total = 0.0
        leaks = 0
        for query, expected_code in qa_pairs:
            ranked = retriever.search(organization_id=org_a, query=query, top_k=3, mode=mode)
            if any(r.policy_id == secret_org_b.id for r in ranked):
                leaks += 1
            codes = [r.policy_code for r in ranked]
            if expected_code in codes:
                hits_at_3 += 1
                mrr_total += 1.0 / (codes.index(expected_code) + 1)

        n = len(qa_pairs)
        results.append(
            {
                "mode": mode,
                "is_synthetic": True,
                "queries": n,
                "recall_at_3": round(hits_at_3 / n, 4),
                "mrr": round(mrr_total / n, 4),
                "cross_org_leakage_count": leaks,
            }
        )

    report = {"eval_type": "rag", "dataset_version": "synthetic-v1", "results": results}
    out_path = ROOT / "eval" / "reports" / "rag_eval_report.json"
    out_path.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
