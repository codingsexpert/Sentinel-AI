"""SentinelAI Evaluation Harness — CV Cascade & Rule Accuracy Benchmark.

Evaluates Baseline (no motion gate, bbox center, no dwell/cooldown) vs
SentinelAI (Motion Gate + ByteTrack + Footpoint + Dwell/Cooldown) on a
deterministic **synthetic** scenario suite. Clearly labeled synthetic until
replaced with labeled real CCTV clips.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from app.rules.engine import RuleSpec, ZoneSpec  # noqa: E402
from app.schemas.phase2 import Point2D, RuleConfiguration  # noqa: E402
from app.video.pipeline import CascadeVideoPipeline  # noqa: E402
from app.vision.detector import Detection, FramePacket, MockDetector  # noqa: E402


def _make_zone() -> ZoneSpec:
    return ZoneSpec(
        id=uuid4(),
        name="Restricted Bay A",
        shape_type="polygon",
        coordinates=[
            Point2D(x=0.2, y=0.5),
            Point2D(x=0.8, y=0.5),
            Point2D(x=0.8, y=0.95),
            Point2D(x=0.2, y=0.95),
        ],
    )


def _build_synthetic_scenarios():
    scenarios = []
    # 1. Static empty hallway (expected: 0 incidents)
    scenarios.append(
        (
            "static_empty",
            [FramePacket(i, i * 500, motion_signature=[0.1] * 8) for i in range(20)],
            {},
            0,
        )
    )
    # 2. Foreground passerby — head/center overlaps zone, feet outside (expected: 0 incidents)
    scripted_pass: dict[int, list[Detection]] = {}
    frames_pass = []
    for i in range(10):
        frames_pass.append(FramePacket(i, i * 500, motion_signature=[0.1 + i * 0.08] * 8))
        if 2 <= i <= 7:
            scripted_pass[i] = [Detection("person", 0.85, (0.4, 0.25, 0.6, 0.99), 0)]
    scenarios.append(("foreground_passerby", frames_pass, scripted_pass, 0))

    # 3. Real lingering intrusion — 6 frames (3s) inside zone (expected: 1 incident)
    scripted_intr: dict[int, list[Detection]] = {}
    frames_intr = []
    for i in range(16):
        sig = [0.1] * 8 if i < 6 else [0.1 + (i - 5) * 0.1] * 8
        frames_intr.append(FramePacket(i, i * 500, motion_signature=sig))
        if 6 <= i <= 11:
            scripted_intr[i] = [Detection("person", 0.9, (0.45, 0.45, 0.55, 0.78), 0)]
    scenarios.append(("lingering_intrusion", frames_intr, scripted_intr, 1))

    # 4. Brief edge flicker — single 0.5s frame inside zone (expected: 0 incidents w/ dwell=1.5s)
    scripted_flick: dict[int, list[Detection]] = {}
    frames_flick = []
    for i in range(10):
        sig = [0.1] * 8 if i < 4 else [0.1 + (i - 3) * 0.1] * 8
        frames_flick.append(FramePacket(i, i * 500, motion_signature=sig))
        if i == 5:
            scripted_flick[i] = [Detection("person", 0.55, (0.45, 0.45, 0.55, 0.75), 0)]
    scenarios.append(("brief_flicker", frames_flick, scripted_flick, 0))

    return scenarios


def evaluate(label: str, *, motion_gate: bool, use_footpoint: bool, min_dwell: float, cooldown: float) -> dict:
    tp = fp = fn = total_frames = skipped_frames = inferred_frames = 0
    for _name, frames, scripted, expected_count in _build_synthetic_scenarios():
        zone = _make_zone()
        rule = RuleSpec(
            id=uuid4(),
            camera_id=uuid4(),
            name="Restricted Entry",
            rule_type="restricted_zone_entry",
            zone=zone,
            configuration=RuleConfiguration(
                confidence_threshold=0.45,
                min_dwell_seconds=min_dwell,
                cooldown_seconds=cooldown,
                hysteresis_frames=2,
            ),
        )
        pipeline = CascadeVideoPipeline(
            detector=MockDetector(scripted=scripted),
            motion_gate_enabled=motion_gate,
            use_footpoint=use_footpoint,
        )
        res = pipeline.process_frames(frames, [rule])
        got = len(res.incidents)
        total_frames += res.metrics.total_sampled_frames
        skipped_frames += res.metrics.motion_skipped_frames
        inferred_frames += res.metrics.cv_inferred_frames

        if expected_count > 0:
            tp += min(got, expected_count)
            fn += max(0, expected_count - got)
            fp += max(0, got - expected_count)
        else:
            fp += got

    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) else 0.0
    skip_pct = (skipped_frames / total_frames * 100.0) if total_frames else 0.0

    return {
        "config": label,
        "is_synthetic": True,
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
        "total_frames": total_frames,
        "cv_inferred_frames": inferred_frames,
        "motion_skip_rate_pct": round(skip_pct, 2),
    }


def main() -> None:
    baseline = evaluate(
        "baseline_center_no_gate_no_dwell",
        motion_gate=False,
        use_footpoint=False,
        min_dwell=0.0,
        cooldown=0.0,
    )
    sentinel = evaluate(
        "sentinelai_cascade_footpoint_dwell_cooldown",
        motion_gate=True,
        use_footpoint=True,
        min_dwell=1.5,
        cooldown=30.0,
    )
    report = {"eval_type": "cv_rules", "dataset_version": "synthetic-v1", "results": [baseline, sentinel]}
    out_path = ROOT / "eval" / "reports" / "cv_rules_report.json"
    out_path.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
