from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class StoryboardTile:
    evidence_label: str  # e.g., E1, E2, E3, E4
    timestamp_offset_ms: int
    label: str
    storage_path: str


def format_timestamp_ms(offset_ms: int) -> str:
    total_sec = max(0, offset_ms) / 1000.0
    minutes = int(total_sec // 60)
    seconds = total_sec % 60
    return f"{minutes:02d}:{seconds:04.1f}"


def compute_clip_window(
    *,
    event_start_ms: int,
    event_end_ms: int,
    video_duration_ms: int | None = None,
    pre_event_ms: int = 5000,
    post_event_ms: int = 5000,
) -> tuple[int, int]:
    """Return bounded (clip_start_ms, clip_end_ms) around an incident."""
    start = max(0, event_start_ms - pre_event_ms)
    end = event_end_ms + post_event_ms
    if video_duration_ms is not None:
        end = min(video_duration_ms, end)
    return start, max(start, end)


def build_storyboard_tiles(
    *,
    incident_id: str,
    event_start_ms: int,
    event_end_ms: int,
    max_tiles: int = 4,
    pre_offset_ms: int = 2000,
    post_offset_ms: int = 2000,
) -> list[StoryboardTile]:
    """Select key pre/entry/peak/post timestamps labeled E1..E4 for VLM storyboard analysis."""
    anchors = [
        ("pre_event", max(0, event_start_ms - pre_offset_ms)),
        ("entry", event_start_ms),
        ("peak_dwell", (event_start_ms + event_end_ms) // 2),
        ("post_event", event_end_ms + post_offset_ms),
    ][:max_tiles]

    tiles: list[StoryboardTile] = []
    for idx, (label, ts_ms) in enumerate(anchors, start=1):
        ev_label = f"E{idx}"
        tiles.append(
            StoryboardTile(
                evidence_label=ev_label,
                timestamp_offset_ms=ts_ms,
                label=label,
                storage_path=f"incidents/{incident_id}/{ev_label.lower()}_{ts_ms}ms.jpg",
            )
        )
    return tiles


def trim_evidence_clip_ffmpeg(
    *,
    input_path: Path,
    output_path: Path,
    start_ms: int,
    end_ms: int,
) -> bool:
    """Safely trim pre/post event MP4 via FFmpeg argv list (never shell=True)."""
    ffmpeg_bin = shutil.which("ffmpeg")
    if ffmpeg_bin is None or not input_path.exists() or end_ms <= start_ms:
        return False

    start_sec = f"{start_ms / 1000.0:.3f}"
    duration_sec = f"{(end_ms - start_ms) / 1000.0:.3f}"
    cmd = [
        ffmpeg_bin,
        "-y",
        "-ss",
        start_sec,
        "-i",
        str(input_path),
        "-t",
        duration_sec,
        "-c",
        "copy",
        "-movflags",
        "+faststart",
        str(output_path),
    ]
    result = subprocess.run(cmd, check=False, capture_output=True, timeout=30, shell=False)
    return result.returncode == 0 and output_path.exists()
