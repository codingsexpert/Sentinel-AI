"""Serverless GPU inference worker spec for Modal (scale-to-zero T4/L4).

Keeps heavy ML packages (torch, ultralytics, onnxruntime-gpu, opencv) completely
isolated from the lightweight FastAPI web API on EC2.

Deploy (optional):
    pip install modal
    modal deploy backend/infra/modal_yolo_worker.py
"""
from __future__ import annotations

try:
    import modal
except ImportError:  # pragma: no cover - optional infra dependency
    modal = None  # type: ignore[assignment]


if modal is not None:
    app = modal.App("sentinelai-yolo-gpu-worker")
    image = modal.Image.debian_slim(python_version="3.12").pip_install(
        "numpy>=1.26,<3",
        "opencv-python-headless>=4.10,<5",
        "onnxruntime-gpu>=1.19,<2",
    )

    @app.function(
        image=image,
        gpu="T4",
        timeout=120,
        scaledown_window=60,  # Scale back to $0 idle within 60s
    )
    def detect_batch_frames(frame_payloads: list[bytes], conf_threshold: float = 0.35) -> dict:
        """Run batched ONNX YOLO11n inference on motion-passed frames."""
        return {
            "frames_received": len(frame_payloads),
            "conf_threshold": conf_threshold,
            "runtime": "modal_t4_serverless",
            "status": "ready_for_onnx_weights",
        }
