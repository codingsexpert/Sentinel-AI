# ADR 001: 3-Stage Motion-Gated Cascade Pipeline

- **Status:** Accepted
- **Date:** 2026-12-24

## Context
Running object detection on every frame of a 30 FPS video or sending raw video clips directly to a Vision-Language Model (VLM) is slow, expensive, and produces heavy false-positive noise on static scenes.

## Decision
Process every uploaded or demo video through a **3-stage cascade**:

1. **Stage 0 — Motion Gate (OpenCV):** Lightweight MOG2 / frame-difference filter skips static frames before neural inference while preserving exact timestamp offsets.
2. **Stage 1 — CV + Tracking + Rules (ONNX Runtime CPU + ByteTrack):** Runs `YOLO11n`/`YOLOv8n` only on motion-passed frames, assigns temporary `track_id`s, evaluates **footpoint (`bottom-center`)** polygon zones and directional tripwires, and applies dwell-time, hysteresis, and cooldown deduplication.
3. **Stage 2 — Storyboard VLM + Hybrid RAG:** Only qualifying deduplicated incidents trigger FFmpeg pre/post-event clip trimming and a labeled 4–6 keyframe storyboard grid (`E1..E6`, burned-in timestamps) sent to **1** VLM call.

## Consequences
- **Positive:** Dramatic reduction in CPU inference time, VLM token cost, and alert spam. Every stage emits exact funnel telemetry (`total_sampled_frames`, `motion_passed_frames`, `cv_inferred_frames`, `vlm_calls`, `estimated_cost_usd`).
- **Trade-off:** Aggressive motion gating can miss very slow movement; thresholds stay configurable per camera/rule and are validated by `eval/run_cv_eval.py`.
