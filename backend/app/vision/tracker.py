from __future__ import annotations

from dataclasses import dataclass

from app.vision.detector import Detection, TrackedDetection


def compute_iou(
    box_a: tuple[float, float, float, float],
    box_b: tuple[float, float, float, float],
) -> float:
    ax1, ay1, ax2, ay2 = box_a
    bx1, by1, bx2, by2 = box_b
    ix1, iy1 = max(ax1, bx1), max(ay1, by1)
    ix2, iy2 = min(ax2, bx2), min(ay2, by2)
    inter_w = max(0.0, ix2 - ix1)
    inter_h = max(0.0, iy2 - iy1)
    inter = inter_w * inter_h
    if inter <= 0.0:
        return 0.0
    area_a = max(0.0, ax2 - ax1) * max(0.0, ay2 - ay1)
    area_b = max(0.0, bx2 - bx1) * max(0.0, by2 - by1)
    union = area_a + area_b - inter
    return inter / union if union > 0.0 else 0.0


@dataclass
class _TrackState:
    track_id: int
    label: str
    bbox: tuple[float, float, float, float]
    last_frame: int
    misses: int = 0


class ByteTrackAdapter:
    """Two-stage (high/low confidence) ByteTrack-style tracker assigning clip-local track IDs."""

    def __init__(
        self,
        high_conf_thresh: float = 0.5,
        low_conf_thresh: float = 0.15,
        iou_thresh: float = 0.25,
        max_lost_frames: int = 5,
    ) -> None:
        self.high_conf_thresh = high_conf_thresh
        self.low_conf_thresh = low_conf_thresh
        self.iou_thresh = iou_thresh
        self.max_lost_frames = max_lost_frames
        self._next_id = 1
        self._tracks: dict[int, _TrackState] = {}

    def _match(
        self, detections: list[Detection], candidate_track_ids: list[int]
    ) -> tuple[list[tuple[int, Detection]], list[Detection], set[int]]:
        matched: list[tuple[int, Detection]] = []
        used_tracks: set[int] = set()
        unmatched_dets: list[Detection] = []

        for det in detections:
            best_tid: int | None = None
            best_iou = self.iou_thresh
            for tid in candidate_track_ids:
                if tid in used_tracks:
                    continue
                track = self._tracks[tid]
                if track.label != det.label:
                    continue
                score = compute_iou(track.bbox, det.bbox)
                if score >= best_iou:
                    best_iou = score
                    best_tid = tid
            if best_tid is not None:
                used_tracks.add(best_tid)
                matched.append((best_tid, det))
            else:
                unmatched_dets.append(det)

        remaining_tracks = set(candidate_track_ids) - used_tracks
        return matched, unmatched_dets, remaining_tracks

    def update(
        self, detections: list[Detection], *, frame_index: int, timestamp_ms: int
    ) -> list[TrackedDetection]:
        high = [d for d in detections if d.confidence >= self.high_conf_thresh]
        low = [
            d
            for d in detections
            if self.low_conf_thresh <= d.confidence < self.high_conf_thresh
        ]

        active_ids = list(self._tracks.keys())
        matched_high, unmatched_high, remaining_ids = self._match(high, active_ids)

        # Second ByteTrack association stage: recover occluded tracks using lower-conf detections.
        matched_low, _unmatched_low, still_lost_ids = self._match(low, list(remaining_ids))

        results: list[TrackedDetection] = []
        for tid, det in matched_high + matched_low:
            state = self._tracks[tid]
            state.bbox = det.bbox
            state.last_frame = frame_index
            state.misses = 0
            results.append(
                TrackedDetection(
                    track_id=tid,
                    detection=det,
                    timestamp_ms=timestamp_ms,
                    frame_index=frame_index,
                )
            )

        # Spawn new tracks only from unmatched high-confidence detections
        for det in unmatched_high:
            tid = self._next_id
            self._next_id += 1
            self._tracks[tid] = _TrackState(
                track_id=tid, label=det.label, bbox=det.bbox, last_frame=frame_index
            )
            results.append(
                TrackedDetection(
                    track_id=tid,
                    detection=det,
                    timestamp_ms=timestamp_ms,
                    frame_index=frame_index,
                )
            )

        for tid in still_lost_ids:
            self._tracks[tid].misses += 1
            if self._tracks[tid].misses > self.max_lost_frames:
                self._tracks.pop(tid, None)

        return results
