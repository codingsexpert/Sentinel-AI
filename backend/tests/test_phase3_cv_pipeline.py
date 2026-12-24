from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

from app.rules.engine import (
    RuleSpec,
    ZoneSpec,
    crossed_tripwire,
    is_schedule_active,
    point_in_polygon,
)
from app.schemas.phase2 import Point2D, RuleConfiguration, RuleSchedule
from app.video.evidence_builder import (
    build_storyboard_tiles,
    compute_clip_window,
    format_timestamp_ms,
)
from app.video.pipeline import CascadeVideoPipeline
from app.vision.detector import Detection, FramePacket, MockDetector


def _zone_polygon() -> ZoneSpec:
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


def test_footpoint_vs_center_prevents_head_overlap_false_positive():
    zone = _zone_polygon()
    # Person standing BELOW zone? No, head overlaps bottom edge:
    # bbox y1=0.45, y2=0.98 -> wait, test person whose CENTER is inside (0.55)
    # but FEET are outside (y2=0.99 > 0.95), simulating foreground passerby.
    passerby = Detection(label="person", confidence=0.85, bbox=(0.4, 0.25, 0.6, 0.99))
    assert point_in_polygon(passerby.center, zone.coordinates) is True
    assert point_in_polygon(passerby.footpoint, zone.coordinates) is False


def test_directional_tripwire_enter_vs_exit():
    p1, p2 = Point2D(x=0.1, y=0.5), Point2D(x=0.9, y=0.5)
    assert crossed_tripwire((0.5, 0.4), (0.5, 0.6), p1, p2) == "enter"
    assert crossed_tripwire((0.5, 0.6), (0.5, 0.4), p1, p2) == "exit"
    assert crossed_tripwire((0.5, 0.3), (0.5, 0.4), p1, p2) is None


def test_overnight_schedule_utc():
    sched = RuleSchedule(enabled=True, start_hour_utc=22, end_hour_utc=6)
    assert is_schedule_active(sched, datetime(2026, 12, 24, 23, 0, tzinfo=UTC)) is True
    assert is_schedule_active(sched, datetime(2026, 12, 24, 3, 0, tzinfo=UTC)) is True
    assert is_schedule_active(sched, datetime(2026, 12, 24, 14, 0, tzinfo=UTC)) is False


def test_cascade_motion_gate_skips_static_and_deduplicates_walking_track():
    zone = _zone_polygon()
    rule = RuleSpec(
        id=uuid4(),
        camera_id=uuid4(),
        name="After-hours restricted bay",
        rule_type="restricted_zone_entry",
        zone=zone,
        configuration=RuleConfiguration(
            confidence_threshold=0.5,
            min_dwell_seconds=1.5,
            cooldown_seconds=30.0,
            hysteresis_frames=2,
        ),
    )

    static_sig = [0.1] * 16
    frames: list[FramePacket] = []
    scripted: dict[int, list[Detection]] = {}

    # 8 static frames -> first passes, next 7 skipped by motion gate
    for i in range(8):
        frames.append(FramePacket(frame_index=i, timestamp_ms=i * 500, motion_signature=static_sig))

    # 6 active frames (3 seconds) with one tracked person lingering inside zone
    for offset in range(6):
        idx = 8 + offset
        sig = [0.1 + 0.12 * (offset + 1)] * 16
        frames.append(FramePacket(frame_index=idx, timestamp_ms=idx * 500, motion_signature=sig))
        scripted[idx] = [
            Detection(
                label="person",
                confidence=0.88,
                bbox=(0.45, 0.45, 0.55, 0.75),  # footpoint=(0.5, 0.75) inside zone
                class_id=0,
            )
        ]

    detector = MockDetector(scripted=scripted)
    pipeline = CascadeVideoPipeline(detector=detector, motion_gate_enabled=True)
    result = pipeline.process_frames(frames, [rule])

    # Verify Stage 0 motion gating skipped 7 static frames (50% skip rate)
    assert result.metrics.total_sampled_frames == 14
    assert result.metrics.motion_skipped_frames == 7
    assert detector.call_count == 7  # YOLO never ran on skipped frames

    # Verify dwell + cooldown collapsed 6 raw frame hits into 1 incident
    assert result.metrics.candidate_events_raw == 6
    assert result.metrics.incidents_after_dedupe == 1
    assert len(result.incidents) == 1

    out = result.incidents[0]
    assert out.incident.track_id == 1
    assert out.incident.ended_at_ms - out.incident.started_at_ms >= 1500
    assert [t.evidence_label for t in out.storyboard_tiles] == ["E1", "E2", "E3", "E4"]


def test_storyboard_and_clip_window_helpers():
    assert format_timestamp_ms(12400) == "00:12.4"
    start, end = compute_clip_window(
        event_start_ms=2000, event_end_ms=7000, video_duration_ms=10000
    )
    assert (start, end) == (0, 10000)
    tiles = build_storyboard_tiles(incident_id="inc-1", event_start_ms=10000, event_end_ms=14000)
    assert len(tiles) == 4
    assert tiles[0].timestamp_offset_ms == 8000
    assert tiles[1].timestamp_offset_ms == 10000
    assert tiles[2].timestamp_offset_ms == 12000
    assert tiles[3].timestamp_offset_ms == 16000
