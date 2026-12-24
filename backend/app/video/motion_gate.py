from __future__ import annotations

from dataclasses import dataclass

from app.vision.detector import FramePacket


@dataclass
class MotionGateResult:
    passed: bool
    diff_score: float


class MotionGate:
    """Stage 0 lightweight motion gate to skip static frames prior to YOLO inference."""

    def __init__(self, diff_threshold: float = 0.035, enabled: bool = True) -> None:
        self.diff_threshold = diff_threshold
        self.enabled = enabled
        self._prev_signature: list[float] | None = None
        self.total_frames = 0
        self.passed_frames = 0

    @property
    def skipped_frames(self) -> int:
        return self.total_frames - self.passed_frames

    @property
    def skip_rate_pct(self) -> float:
        if self.total_frames == 0:
            return 0.0
        return round((self.skipped_frames / self.total_frames) * 100.0, 2)

    def evaluate(self, frame: FramePacket) -> MotionGateResult:
        self.total_frames += 1
        if not self.enabled:
            self.passed_frames += 1
            return MotionGateResult(passed=True, diff_score=1.0)

        sig = frame.motion_signature
        if not sig:
            # If caller did not provide a signature, fall back to OpenCV diff if available.
            if frame.image is not None:
                try:
                    import cv2  # type: ignore[import-not-found]
                    import numpy as np  # type: ignore[import-not-found]

                    gray = cv2.cvtColor(frame.image, cv2.COLOR_BGR2GRAY)
                    small = cv2.resize(gray, (32, 18)).astype(np.float32) / 255.0
                    sig = small.flatten().tolist()
                except ImportError:
                    self.passed_frames += 1
                    return MotionGateResult(passed=True, diff_score=1.0)
            else:
                self.passed_frames += 1
                return MotionGateResult(passed=True, diff_score=1.0)

        if self._prev_signature is None or len(self._prev_signature) != len(sig):
            self._prev_signature = sig
            self.passed_frames += 1
            return MotionGateResult(passed=True, diff_score=1.0)

        diff = sum(abs(a - b) for a, b in zip(sig, self._prev_signature, strict=True)) / len(sig)
        self._prev_signature = sig
        passed = diff >= self.diff_threshold
        if passed:
            self.passed_frames += 1
        return MotionGateResult(passed=passed, diff_score=round(diff, 5))
