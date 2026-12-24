from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import datetime
from uuid import uuid4

from app.rules.engine import CandidateIncident, RuleEngine, RuleSpec
from app.video.evidence_builder import StoryboardTile, build_storyboard_tiles
from app.video.motion_gate import MotionGate
from app.vision.detector import BaseDetector, FramePacket
from app.vision.tracker import ByteTrackAdapter


@dataclass
class PipelineFunnelMetrics:
    total_sampled_frames: int = 0
    motion_passed_frames: int = 0
    motion_skipped_frames: int = 0
    motion_skip_rate_pct: float = 0.0
    cv_inferred_frames: int = 0
    detections_count: int = 0
    candidate_events_raw: int = 0
    incidents_after_dedupe: int = 0
    vlm_calls: int = 0
    estimated_cost_usd: float = 0.0
    processing_duration_ms: float = 0.0

    def to_dict(self) -> dict:
        return {
            "total_sampled_frames": self.total_sampled_frames,
            "motion_passed_frames": self.motion_passed_frames,
            "motion_skipped_frames": self.motion_skipped_frames,
            "motion_skip_rate_pct": self.motion_skip_rate_pct,
            "cv_inferred_frames": self.cv_inferred_frames,
            "detections_count": self.detections_count,
            "candidate_events_raw": self.candidate_events_raw,
            "incidents_after_dedupe": self.incidents_after_dedupe,
            "vlm_calls": self.vlm_calls,
            "estimated_cost_usd": self.estimated_cost_usd,
            "processing_duration_ms": self.processing_duration_ms,
        }


@dataclass
class PipelineIncidentOutput:
    incident: CandidateIncident
    storyboard_tiles: list[StoryboardTile] = field(default_factory=list)


@dataclass
class PipelineResult:
    incidents: list[PipelineIncidentOutput]
    metrics: PipelineFunnelMetrics


class CascadeVideoPipeline:
    """Orchestrates Stage 0 (Motion Gate) -> Stage 1 (CV + ByteTrack + Rules) -> Evidence Prep."""

    def __init__(
        self,
        *,
        detector: BaseDetector,
        motion_gate_enabled: bool = True,
        motion_diff_threshold: float = 0.035,
        use_footpoint: bool = True,
    ) -> None:
        self.detector = detector
        self.motion_gate = MotionGate(
            diff_threshold=motion_diff_threshold,
            enabled=motion_gate_enabled,
        )
        self.tracker = ByteTrackAdapter()
        self.rule_engine = RuleEngine(use_footpoint=use_footpoint)

    def process_frames(
        self,
        frames: list[FramePacket],
        rules: list[RuleSpec],
        reference_utc: datetime | None = None,
    ) -> PipelineResult:
        t0 = time.perf_counter()
        metrics = PipelineFunnelMetrics()
        outputs: list[PipelineIncidentOutput] = []

        for frame in frames:
            gate = self.motion_gate.evaluate(frame)
            if not gate.passed:
                continue

            detections = self.detector.detect(frame)
            metrics.cv_inferred_frames += 1
            metrics.detections_count += len(detections)

            tracked = self.tracker.update(
                detections,
                frame_index=frame.frame_index,
                timestamp_ms=frame.timestamp_ms,
            )
            emitted = self.rule_engine.evaluate_frame(
                rules=rules,
                tracked_items=tracked,
                timestamp_ms=frame.timestamp_ms,
                reference_utc=reference_utc,
            )
            for candidate in emitted:
                tiles = build_storyboard_tiles(
                    incident_id=str(uuid4()),
                    event_start_ms=candidate.started_at_ms,
                    event_end_ms=candidate.ended_at_ms,
                )
                outputs.append(PipelineIncidentOutput(incident=candidate, storyboard_tiles=tiles))

        metrics.total_sampled_frames = self.motion_gate.total_frames
        metrics.motion_passed_frames = self.motion_gate.passed_frames
        metrics.motion_skipped_frames = self.motion_gate.skipped_frames
        metrics.motion_skip_rate_pct = self.motion_gate.skip_rate_pct
        metrics.candidate_events_raw = self.rule_engine.raw_candidate_hits
        metrics.incidents_after_dedupe = len(outputs)
        metrics.processing_duration_ms = round((time.perf_counter() - t0) * 1000.0, 3)

        return PipelineResult(incidents=outputs, metrics=metrics)
