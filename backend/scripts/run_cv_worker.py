"""Standalone Docker-free CV worker CLI for offline MP4/WebM processing.

Keeps heavy optional dependencies (opencv-python-headless, onnxruntime, ffmpeg)
out of the lightweight FastAPI web API bundle on EC2.

Usage (from backend/ after installing optional vision extras + ffmpeg):
    .venv/bin/python scripts/run_cv_worker.py --video ../clip.mp4 --fps 2.0
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.rules.engine import RuleConfig, RuleEngine  # noqa: E402
from app.video.motion_gate import MotionGate  # noqa: E402
from app.video.pipeline import CascadeVideoPipeline  # noqa: E402
from app.vision.detector import MockDetector, OnnxYoloDetector  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="SentinelAI offline CV cascade worker")
    parser.add_argument("--video", required=True, help="Path to local MP4/WebM video file")
    parser.add_argument("--fps", type=float, default=2.0, help="Frame sampling FPS")
    parser.add_argument(
        "--model",
        default="./models/yolo11n.onnx",
        help="Optional ONNX YOLO11n model path",
    )
    args = parser.parse_args()

    video_path = Path(args.video)
    if not video_path.exists():
        raise SystemExit(f"Video file not found: {video_path}")

    ffmpeg_ok = shutil.which("ffmpeg") is not None
    try:
        import cv2  # type: ignore[import-not-found]
    except ImportError as exc:
        raise SystemExit(
            "Install optional vision extras first: "
            "uv pip install --python .venv/bin/python -e '.[vision]'"
        ) from exc

    model_path = Path(args.model)
    detector = (
        OnnxYoloDetector(str(model_path)) if model_path.exists() else MockDetector()
    )
    pipeline = CascadeVideoPipeline(
        motion_gate=MotionGate(),
        detector=detector,
        rule_engine=RuleEngine(RuleConfig()),
    )

    cap = cv2.VideoCapture(str(video_path))
    native_fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    step = max(1, int(round(native_fps / max(0.2, args.fps))))
    frame_idx = 0
    sampled = 0
    motion_passed = 0

    while cap.isOpened():
        ok, frame = cap.read()
        if not ok:
            break
        if frame_idx % step == 0:
            sampled += 1
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            if pipeline.motion_gate.should_infer(gray):
                motion_passed += 1
        frame_idx += 1
    cap.release()

    result = {
        "video": str(video_path),
        "detector": detector.__class__.__name__,
        "ffmpeg_available": ffmpeg_ok,
        "sampled_frames": sampled,
        "motion_passed_frames": motion_passed,
        "motion_skip_pct": round(((sampled - motion_passed) / max(1, sampled)) * 100.0, 2),
    }
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
