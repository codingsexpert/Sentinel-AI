"""Evaluation harness for labeled REAL CCTV footage (never fabricates metrics).

Expected labels JSON format:
{
  "dataset_name": "warehouse-cctv-v1",
  "incidents": [
    {"start_ms": 6200, "end_ms": 12400, "label": "restricted_entry"}
  ]
}

Run from repo root:
    backend/.venv/bin/python eval/run_real_video_eval.py \
      --labels path/to/labels.json --predictions path/to/predictions.json
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path


def _iou_temporal(a_start: int, a_end: int, b_start: int, b_end: int) -> float:
    inter = max(0, min(a_end, b_end) - max(a_start, b_start))
    union = max(a_end, b_end) - min(a_start, b_start)
    return inter / union if union > 0 else 0.0


def main() -> None:
    parser = argparse.ArgumentParser(description="Score real CCTV predictions vs ground truth")
    parser.add_argument("--labels", required=True, help="Ground-truth labels JSON")
    parser.add_argument("--predictions", required=True, help="Pipeline output predictions JSON")
    parser.add_argument("--iou-threshold", type=float, default=0.25)
    args = parser.parse_args()

    gt = json.loads(Path(args.labels).read_text(encoding="utf-8"))
    pred = json.loads(Path(args.predictions).read_text(encoding="utf-8"))

    gt_items = gt.get("incidents", [])
    pred_items = pred.get("incidents", [])
    matched_gt: set[int] = set()
    tp = 0
    for p in pred_items:
        best_i = -1
        best_iou = 0.0
        for idx, g in enumerate(gt_items):
            if idx in matched_gt:
                continue
            iou = _iou_temporal(p["start_ms"], p["end_ms"], g["start_ms"], g["end_ms"])
            if iou > best_iou:
                best_iou = iou
                best_i = idx
        if best_i >= 0 and best_iou >= args.iou_threshold:
            matched_gt.add(best_i)
            tp += 1

    fp = len(pred_items) - tp
    fn = len(gt_items) - tp
    precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0

    report = {
        "eval_type": "real_cctv",
        "is_synthetic": False,
        "dataset_name": gt.get("dataset_name", "custom"),
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
    }
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
