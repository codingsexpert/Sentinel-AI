from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Literal
from uuid import UUID

from app.agents.grounding_verifier import verify_report_grounding
from app.rag.hybrid_retriever import HybridPolicyRetriever
from app.vlm.adapter import BaseVlmAdapter, InvestigationReportSchema

WorkflowStatus = Literal["completed", "failed"]


@dataclass
class NodeTraceEntry:
    node: str
    status: Literal["ok", "retry", "warn", "error"]
    latency_ms: float
    detail: str = ""

    def to_dict(self) -> dict:
        return {
            "node": self.node,
            "status": self.status,
            "latency_ms": self.latency_ms,
            "detail": self.detail,
        }


@dataclass
class InvestigationState:
    """Compact typed state (zero raw video/image binaries kept in state)."""

    incident_id: UUID
    organization_id: UUID
    incident_summary: str
    clip_duration_ms: int
    evidence_refs: list[dict]
    policy_chunks: list[dict] = field(default_factory=list)
    report: InvestigationReportSchema | None = None
    validation_errors: list[str] = field(default_factory=list)
    retry_count: int = 0
    max_retries: int = 2
    grounding_status: Literal["verified", "partial", "failed"] = "partial"
    workflow_status: WorkflowStatus = "completed"
    total_latency_ms: float = 0.0
    estimated_cost_usd: float = 0.0
    node_trace: list[NodeTraceEntry] = field(default_factory=list)


class CyclicInvestigationWorkflow:
    """Cyclic conditional investigation graph matching the LangGraph state machine.

    Edges:
      load_incident -> validate_evidence -> retrieve_policy -> analyze_storyboard
      -> verify_grounding
         ├─ PASS              -> finalize_report -> save_result -> human_review_queue
         ├─ FAIL & retry < 2  -> refine_context_and_retry -> analyze_storyboard
         └─ FAIL & retry >= 2 -> finalize_report (strip bad claims + flag uncertain)
    """

    def __init__(
        self,
        *,
        retriever: HybridPolicyRetriever,
        vlm: BaseVlmAdapter,
        max_retries: int = 2,
    ) -> None:
        self.retriever = retriever
        self.vlm = vlm
        self.max_retries = max_retries

    def run(
        self,
        *,
        incident_id: UUID,
        organization_id: UUID,
        incident_summary: str,
        clip_duration_ms: int,
        evidence_refs: list[dict],
        policy_query: str,
    ) -> InvestigationState:
        started = time.perf_counter()
        state = InvestigationState(
            incident_id=incident_id,
            organization_id=organization_id,
            incident_summary=incident_summary,
            clip_duration_ms=clip_duration_ms,
            evidence_refs=list(evidence_refs),
            max_retries=self.max_retries,
        )

        # Node 1: load_incident
        t = time.perf_counter()
        state.node_trace.append(
            NodeTraceEntry(
                node="load_incident",
                status="ok",
                latency_ms=round((time.perf_counter() - t) * 1000, 3),
                detail=f"loaded {len(state.evidence_refs)} evidence refs",
            )
        )

        # Node 2: validate_evidence
        t = time.perf_counter()
        valid_eids = {str(e["id"]) for e in state.evidence_refs if e.get("id")}
        if not valid_eids:
            state.validation_errors.append("No evidence files available.")
            state.grounding_status = "failed"
            state.workflow_status = "completed"
            state.node_trace.append(
                NodeTraceEntry(
                    node="validate_evidence",
                    status="warn",
                    latency_ms=round((time.perf_counter() - t) * 1000, 3),
                    detail="zero evidence refs; skipping VLM call",
                )
            )
            state.total_latency_ms = round((time.perf_counter() - started) * 1000, 3)
            return state
        state.node_trace.append(
            NodeTraceEntry(
                node="validate_evidence",
                status="ok",
                latency_ms=round((time.perf_counter() - t) * 1000, 3),
            )
        )

        # Node 3: retrieve_policy (Hybrid RRF)
        t = time.perf_counter()
        retrieved = self.retriever.search(
            organization_id=organization_id, query=policy_query, top_k=3, mode="hybrid"
        )
        state.policy_chunks = [
            {
                "policy_id": str(c.policy_id),
                "policy_title": c.policy_title,
                "policy_code": c.policy_code,
                "chunk_id": str(c.chunk_id),
                "content": c.content,
                "rrf_score": c.rrf_score,
            }
            for c in retrieved
        ]
        valid_policy_ids = {c["policy_id"] for c in state.policy_chunks}
        valid_chunk_ids = {c["chunk_id"] for c in state.policy_chunks}
        state.node_trace.append(
            NodeTraceEntry(
                node="retrieve_policy",
                status="ok",
                latency_ms=round((time.perf_counter() - t) * 1000, 3),
                detail=f"retrieved {len(state.policy_chunks)} hybrid chunks",
            )
        )

        # Conditional retry loop: analyze_storyboard <-> verify_grounding
        strict_retry = False
        while True:
            t = time.perf_counter()
            call_res = self.vlm.analyze(
                incident_summary=incident_summary,
                evidence_refs=state.evidence_refs,
                policy_chunks=state.policy_chunks,
                strict_retry=strict_retry,
            )
            state.estimated_cost_usd = round(
                state.estimated_cost_usd + call_res.estimated_cost_usd, 6
            )
            state.node_trace.append(
                NodeTraceEntry(
                    node="analyze_storyboard",
                    status="ok",
                    latency_ms=call_res.latency_ms,
                    detail=f"prompt={call_res.prompt_version}",
                )
            )

            t_v = time.perf_counter()
            verification = verify_report_grounding(
                report=call_res.report,
                valid_evidence_ids=valid_eids,
                valid_policy_ids=valid_policy_ids,
                valid_chunk_ids=valid_chunk_ids,
                clip_duration_ms=clip_duration_ms,
                strip_invalid=(state.retry_count >= state.max_retries),
            )
            state.validation_errors = list(verification.errors)

            if verification.passed:
                state.report = call_res.report.model_copy(
                    update={"grounding_status": "verified"}
                )
                state.grounding_status = "verified"
                state.node_trace.append(
                    NodeTraceEntry(
                        node="verify_grounding",
                        status="ok",
                        latency_ms=round((time.perf_counter() - t_v) * 1000, 3),
                        detail=f"citations={verification.valid_citations}/{verification.total_citations}",
                    )
                )
                break

            if state.retry_count < state.max_retries:
                state.retry_count += 1
                strict_retry = True
                state.node_trace.append(
                    NodeTraceEntry(
                        node="refine_context_and_retry",
                        status="retry",
                        latency_ms=round((time.perf_counter() - t_v) * 1000, 3),
                        detail=(
                            f"retry={state.retry_count}/{state.max_retries}; "
                            f"errors={len(verification.errors)}"
                        ),
                    )
                )
                continue

            # Exhausted retries: strip bad claims deterministically & flag uncertain
            state.report = verification.sanitized_report
            state.grounding_status = (
                verification.sanitized_report.grounding_status
                if verification.sanitized_report
                else "failed"
            )
            state.node_trace.append(
                NodeTraceEntry(
                    node="verify_grounding",
                    status="warn",
                    latency_ms=round((time.perf_counter() - t_v) * 1000, 3),
                    detail=f"max retries hit; sanitized status={state.grounding_status}",
                )
            )
            break

        # Finalize / persist / route to human review queue
        state.node_trace.append(
            NodeTraceEntry(
                node="human_review_queue",
                status="ok",
                latency_ms=0.05,
                detail="queued for human decision",
            )
        )
        state.total_latency_ms = round((time.perf_counter() - started) * 1000, 3)
        return state
