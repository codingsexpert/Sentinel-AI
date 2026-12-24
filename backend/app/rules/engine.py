from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID

from app.schemas.phase2 import Point2D, RuleConfiguration, RuleSchedule, RuleType, ZoneShapeType
from app.vision.detector import TrackedDetection


def point_in_polygon(point: tuple[float, float], polygon: list[Point2D]) -> bool:
    """Ray-casting point-in-polygon check on normalized coordinates."""
    if len(polygon) < 3:
        return False
    px, py = point
    inside = False
    n = len(polygon)
    j = n - 1
    for i in range(n):
        xi, yi = polygon[i].x, polygon[i].y
        xj, yj = polygon[j].x, polygon[j].y
        intersects = ((yi > py) != (yj > py)) and (
            px < (xj - xi) * (py - yi) / ((yj - yi) or 1e-12) + xi
        )
        if intersects:
            inside = not inside
        j = i
    return inside


def _signed_side(
    point: tuple[float, float], line_start: Point2D, line_end: Point2D
) -> float:
    return (line_end.x - line_start.x) * (point[1] - line_start.y) - (
        line_end.y - line_start.y
    ) * (point[0] - line_start.x)


def crossed_tripwire(
    prev_point: tuple[float, float],
    curr_point: tuple[float, float],
    line_start: Point2D,
    line_end: Point2D,
) -> str | None:
    """Classify directional line crossing using cross-product sign change."""
    s_prev = _signed_side(prev_point, line_start, line_end)
    s_curr = _signed_side(curr_point, line_start, line_end)
    if s_prev == 0.0 or s_curr == 0.0:
        return None
    if (s_prev < 0 and s_curr > 0):
        return "enter"
    if (s_prev > 0 and s_curr < 0):
        return "exit"
    return None


def is_schedule_active(schedule: RuleSchedule, when_utc: datetime) -> bool:
    if not schedule.enabled:
        return True
    if when_utc.weekday() not in schedule.days_of_week:
        return False
    hour = when_utc.hour
    start, end = schedule.start_hour_utc, schedule.end_hour_utc
    if start == end:
        return True
    if start < end:
        return start <= hour < end
    # Overnight window (e.g., 22:00 -> 06:00 UTC)
    return hour >= start or hour < end


@dataclass(frozen=True, slots=True)
class ZoneSpec:
    id: UUID
    name: str
    shape_type: ZoneShapeType
    coordinates: list[Point2D]


@dataclass(frozen=True, slots=True)
class RuleSpec:
    id: UUID
    camera_id: UUID
    name: str
    rule_type: RuleType
    zone: ZoneSpec | None
    configuration: RuleConfiguration


@dataclass(frozen=True, slots=True)
class CandidateIncident:
    rule_id: UUID
    zone_id: UUID | None
    incident_type: str
    track_id: int
    started_at_ms: int
    ended_at_ms: int
    confidence: float
    dedupe_key: str
    summary: str
    evidence_timestamps_ms: list[int] = field(default_factory=list)


@dataclass
class _ZoneTrackMemory:
    entered_ms: int | None = None
    last_inside_ms: int | None = None
    miss_streak: int = 0
    triggered: bool = False
    last_point: tuple[float, float] | None = None
    max_conf: float = 0.0
    timestamps: list[int] = field(default_factory=list)


class RuleEngine:
    """Stateful rule evaluator implementing footpoint checks, dwell, hysteresis & cooldown."""

    def __init__(self, use_footpoint: bool = True) -> None:
        self.use_footpoint = use_footpoint
        self._memory: dict[tuple[UUID, int], _ZoneTrackMemory] = {}
        self._last_trigger_ms: dict[str, int] = {}
        self.raw_candidate_hits = 0

    def _point_for(self, tracked: TrackedDetection) -> tuple[float, float]:
        return tracked.detection.footpoint if self.use_footpoint else tracked.detection.center

    def evaluate_frame(
        self,
        *,
        rules: list[RuleSpec],
        tracked_items: list[TrackedDetection],
        timestamp_ms: int,
        reference_utc: datetime | None = None,
    ) -> list[CandidateIncident]:
        emitted: list[CandidateIncident] = []
        for rule in rules:
            cfg = rule.configuration
            if reference_utc and not is_schedule_active(cfg.schedule, reference_utc):
                continue
            for item in tracked_items:
                det = item.detection
                if det.label not in cfg.target_classes:
                    continue
                if det.confidence < cfg.confidence_threshold:
                    continue

                pt = self._point_for(item)
                key = (rule.id, item.track_id)
                mem = self._memory.setdefault(key, _ZoneTrackMemory())
                dedupe_key = f"{rule.camera_id}:{rule.id}:{rule.zone.id if rule.zone else 'any'}"

                if (
                    rule.rule_type == "line_crossing"
                    and rule.zone
                    and rule.zone.shape_type == "tripwire"
                ):
                    if mem.last_point is not None:
                        direction = crossed_tripwire(
                            mem.last_point, pt, rule.zone.coordinates[0], rule.zone.coordinates[1]
                        )
                        if direction and (cfg.direction == "any" or cfg.direction == direction):
                            self.raw_candidate_hits += 1
                            if self._cooldown_elapsed(
                                dedupe_key, timestamp_ms, cfg.cooldown_seconds
                            ):
                                self._last_trigger_ms[dedupe_key] = timestamp_ms
                                emitted.append(
                                    CandidateIncident(
                                        rule_id=rule.id,
                                        zone_id=rule.zone.id,
                                        incident_type=f"line_crossing_{direction}",
                                        track_id=item.track_id,
                                        started_at_ms=timestamp_ms,
                                        ended_at_ms=timestamp_ms,
                                        confidence=det.confidence,
                                        dedupe_key=dedupe_key,
                                        summary=(
                                            f"A {det.label} crossed tripwire '{rule.zone.name}' "
                                            f"({direction})."
                                        ),
                                        evidence_timestamps_ms=[timestamp_ms],
                                    )
                                )
                    mem.last_point = pt
                    continue

                # Polygon zone rules: restricted_zone_entry, after_hours_presence, dwell_loitering
                inside = True
                if rule.zone and rule.zone.shape_type == "polygon":
                    inside = point_in_polygon(pt, rule.zone.coordinates)

                if inside:
                    self.raw_candidate_hits += 1
                    mem.miss_streak = 0
                    if mem.entered_ms is None:
                        mem.entered_ms = timestamp_ms
                    mem.last_inside_ms = timestamp_ms
                    mem.max_conf = max(mem.max_conf, det.confidence)
                    mem.timestamps.append(timestamp_ms)

                    dwell_ms = timestamp_ms - mem.entered_ms
                    required_ms = int(cfg.min_dwell_seconds * 1000)
                    if not mem.triggered and dwell_ms >= required_ms:
                        if self._cooldown_elapsed(dedupe_key, timestamp_ms, cfg.cooldown_seconds):
                            mem.triggered = True
                            self._last_trigger_ms[dedupe_key] = timestamp_ms
                            zone_label = rule.zone.name if rule.zone else "monitored area"
                            emitted.append(
                                CandidateIncident(
                                    rule_id=rule.id,
                                    zone_id=rule.zone.id if rule.zone else None,
                                    incident_type=rule.rule_type,
                                    track_id=item.track_id,
                                    started_at_ms=mem.entered_ms,
                                    ended_at_ms=timestamp_ms,
                                    confidence=round(mem.max_conf, 4),
                                    dedupe_key=dedupe_key,
                                    summary=(
                                        f"A {det.label} remained inside '{zone_label}' "
                                        f"for {dwell_ms / 1000.0:.1f}s."
                                    ),
                                    evidence_timestamps_ms=list(mem.timestamps),
                                )
                            )
                else:
                    mem.miss_streak += 1
                    if mem.miss_streak >= cfg.hysteresis_frames:
                        mem.entered_ms = None
                        mem.last_inside_ms = None
                        mem.triggered = False
                        mem.max_conf = 0.0
                        mem.timestamps.clear()
                    # Evict long-gone tracks to keep memory bounded O(active tracks)
                    if mem.miss_streak >= cfg.hysteresis_frames * 4:
                        self._memory.pop(key, None)
                        continue
                mem.last_point = pt

        return emitted

    def _cooldown_elapsed(
        self, dedupe_key: str, timestamp_ms: int, cooldown_seconds: float
    ) -> bool:
        prev = self._last_trigger_ms.get(dedupe_key)
        if prev is None:
            return True
        return (timestamp_ms - prev) >= int(cooldown_seconds * 1000)
