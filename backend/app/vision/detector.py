from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass(frozen=True, slots=True)
class Detection:
    """Normalized object detection (bbox coords in [0.0, 1.0])."""

    label: str
    confidence: float
    bbox: tuple[float, float, float, float]  # (x1, y1, x2, y2)
    class_id: int | None = None

    @property
    def footpoint(self) -> tuple[float, float]:
        """Bottom-center of bounding box — prevents head/arm overlap false positives."""
        x1, _y1, x2, y2 = self.bbox
        return ((x1 + x2) / 2.0, y2)

    @property
    def center(self) -> tuple[float, float]:
        x1, y1, x2, y2 = self.bbox
        return ((x1 + x2) / 2.0, (y1 + y2) / 2.0)


@dataclass(frozen=True, slots=True)
class TrackedDetection:
    """Temporary clip-local track ID (technical identifier, never personal identity)."""

    track_id: int
    detection: Detection
    timestamp_ms: int
    frame_index: int


@dataclass
class FramePacket:
    frame_index: int
    timestamp_ms: int
    # Optional numpy ndarray image when OpenCV is active; kept Any to avoid hard import in CI.
    image: Any = None
    # Lightweight grayscale summary (2D float/uint8 nested list or ndarray) for motion gate.
    motion_signature: list[float] = field(default_factory=list)


class BaseDetector(Protocol):
    provider_name: str

    def detect(self, frame: FramePacket) -> list[Detection]: ...


class MockDetector:
    """Deterministic detector used in unit tests and zero-weight CI runs."""

    provider_name = "mock"

    def __init__(self, scripted: dict[int, list[Detection]] | None = None) -> None:
        self.scripted = scripted or {}
        self.call_count = 0

    def detect(self, frame: FramePacket) -> list[Detection]:
        self.call_count += 1
        return list(self.scripted.get(frame.frame_index, []))


class OnnxYoloDetector:
    """CPU-friendly ONNX Runtime YOLO11n/YOLOv8n adapter (lazy-loads optional deps)."""

    provider_name = "onnx_yolo"

    def __init__(
        self,
        model_path: str,
        confidence_threshold: float = 0.4,
        target_classes: dict[int, str] | None = None,
    ) -> None:
        self.model_path = model_path
        self.confidence_threshold = confidence_threshold
        self.target_classes = target_classes or {0: "person", 2: "car", 5: "bus", 7: "truck"}
        self._session = None

    def _ensure_session(self) -> None:
        if self._session is not None:
            return
        try:
            import onnxruntime as ort  # type: ignore[import-not-found]
        except ImportError as exc:
            raise RuntimeError(
                "onnxruntime is not installed. Install with `pip install -e .[vision]`."
            ) from exc
        self._session = ort.InferenceSession(
            self.model_path, providers=["CPUExecutionProvider"]
        )

    def detect(self, frame: FramePacket) -> list[Detection]:
        if frame.image is None:
            return []
        self._ensure_session()
        import cv2  # type: ignore[import-not-found]
        import numpy as np  # type: ignore[import-not-found]

        img = frame.image
        inp = cv2.resize(img, (640, 640))
        inp = inp[:, :, ::-1].transpose(2, 0, 1).astype(np.float32) / 255.0
        inp = np.expand_dims(inp, axis=0)
        input_name = self._session.get_inputs()[0].name  # type: ignore[union-attr]
        outputs = self._session.run(None, {input_name: inp})[0]  # type: ignore[union-attr]

        # Standard YOLOv8/11 ONNX output shape: (1, 4+num_classes, N)
        preds = outputs[0].transpose(1, 0)
        detections: list[Detection] = []
        for row in preds:
            cx, cy, w, h = row[:4]
            scores = row[4:]
            cls_id = int(np.argmax(scores))
            conf = float(scores[cls_id])
            if conf < self.confidence_threshold or cls_id not in self.target_classes:
                continue
            x1 = max(0.0, min(1.0, (cx - w / 2.0) / 640.0))
            y1 = max(0.0, min(1.0, (cy - h / 2.0) / 640.0))
            x2 = max(0.0, min(1.0, (cx + w / 2.0) / 640.0))
            y2 = max(0.0, min(1.0, (cy + h / 2.0) / 640.0))
            detections.append(
                Detection(
                    label=self.target_classes[cls_id],
                    confidence=round(conf, 4),
                    bbox=(x1, y1, x2, y2),
                    class_id=cls_id,
                )
            )
        return detections
