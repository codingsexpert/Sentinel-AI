from __future__ import annotations

import base64
import json
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from fastapi import HTTPException, status

ALLOWED_EXTENSIONS: dict[str, Literal["video/mp4", "video/webm"]] = {
    ".mp4": "video/mp4",
    ".webm": "video/webm",
}

_SAFE_NAME_RE = re.compile(r"[^a-zA-Z0-9._-]+")


@dataclass(frozen=True, slots=True)
class VideoMetadata:
    duration_seconds: float | None = None
    fps: float | None = None
    width: int | None = None
    height: int | None = None


def sanitize_filename(filename: str) -> str:
    """Strip directory traversal characters and restrict to safe ASCII chars."""
    base = Path(filename).name.strip()
    cleaned = _SAFE_NAME_RE.sub("_", base).strip("._")
    if not cleaned:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid filename.",
        )
    return cleaned[:160]


def validate_video_extension_and_mime(
    filename: str, media_type: Literal["video/mp4", "video/webm"]
) -> str:
    safe_name = sanitize_filename(filename)
    ext = Path(safe_name).suffix.lower()
    expected = ALLOWED_EXTENSIONS.get(ext)
    if expected is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported video extension. Only .mp4 and .webm are allowed.",
        )
    if expected != media_type:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Extension {ext} does not match declared media type {media_type}.",
        )
    return safe_name


def validate_magic_bytes(
    header: bytes, media_type: Literal["video/mp4", "video/webm"]
) -> None:
    """Verify container magic bytes instead of trusting file extensions alone."""
    if len(header) < 8:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File header is too short to verify video format.",
        )

    if media_type == "video/mp4":
        # ISO BMFF MP4 files contain 'ftyp' at bytes 4..8.
        if header[4:8] != b"ftyp":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid MP4 signature (missing ftyp box).",
            )
    elif media_type == "video/webm":
        # Matroska/WebM files start with EBML header bytes.
        if not header.startswith(b"\x1a\x45\xdf\xa3"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid WebM signature (missing EBML header).",
            )


def validate_magic_bytes_b64(
    header_b64: str, media_type: Literal["video/mp4", "video/webm"]
) -> None:
    try:
        header = base64.b64decode(header_b64, validate=True)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Malformed base64 header bytes.",
        ) from exc
    validate_magic_bytes(header, media_type)


def validate_upload_limits(
    *,
    file_size_bytes: int,
    max_upload_mb: int,
    duration_seconds: float | None = None,
    max_duration_sec: int = 180,
) -> None:
    max_bytes = max_upload_mb * 1024 * 1024
    if file_size_bytes > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"Video exceeds max upload size of {max_upload_mb} MB.",
        )
    if duration_seconds is not None and duration_seconds > max_duration_sec:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Video exceeds max duration of {max_duration_sec} seconds.",
        )


def _parse_fps(raw: str | None) -> float | None:
    if not raw or raw == "0/0":
        return None
    if "/" in raw:
        num, den = raw.split("/", 1)
        try:
            den_f = float(den)
            return round(float(num) / den_f, 3) if den_f > 0 else None
        except ValueError:
            return None
    try:
        return round(float(raw), 3)
    except ValueError:
        return None


def probe_video_metadata(file_path: Path) -> VideoMetadata:
    """Safely extract video metadata via ffprobe (argv list, shell=False)."""
    ffprobe_bin = shutil.which("ffprobe")
    if ffprobe_bin is None or not file_path.exists():
        return VideoMetadata()

    cmd = [
        ffprobe_bin,
        "-v",
        "error",
        "-select_streams",
        "v:0",
        "-show_entries",
        "stream=width,height,r_frame_rate:format=duration",
        "-of",
        "json",
        str(file_path),
    ]
    try:
        result = subprocess.run(
            cmd,
            check=False,
            capture_output=True,
            text=True,
            timeout=10,
            shell=False,
        )
    except (OSError, subprocess.SubprocessError):
        return VideoMetadata()

    if result.returncode != 0 or not result.stdout:
        return VideoMetadata()

    try:
        data = json.loads(result.stdout)
        streams = data.get("streams") or []
        stream = streams[0] if streams else {}
        fmt = data.get("format") or {}
        duration_raw = fmt.get("duration")
        return VideoMetadata(
            duration_seconds=round(float(duration_raw), 3) if duration_raw else None,
            fps=_parse_fps(stream.get("r_frame_rate")),
            width=int(stream["width"]) if stream.get("width") else None,
            height=int(stream["height"]) if stream.get("height") else None,
        )
    except (ValueError, KeyError, TypeError):
        return VideoMetadata()
