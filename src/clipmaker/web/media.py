"""Safe media path resolution and thumbnail generation."""

from __future__ import annotations

import subprocess
from pathlib import Path

from .store import ID_RE

MEDIA_TYPES = {".mp4": "video/mp4", ".jpg": "image/jpeg"}
MAX_INSERT_BYTES = 8 * 1024 * 1024


def clip_image_path(base: Path, index: int, name: str) -> Path | None:
    """Only uploaded JPEGs with the server-generated prefix for this clip."""
    prefix = f"insert-{index}-"
    if not (name.startswith(prefix) and name.endswith(".jpg") and ID_RE.fullmatch(name[len(prefix):-4])):
        return None
    path = safe_media_path(base, name)
    return path if path is not None and path.name == name else None


def normalize_clip_image(data: bytes) -> bytes:
    """Decode one still with pixel/time limits and emit a metadata-free JPEG."""
    from ..render import find_ffmpeg

    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        codec = "png"
    elif data.startswith(b"\xff\xd8\xff"):
        codec = "mjpeg"
    else:
        raise ValueError("Sube una imagen JPEG o PNG válida.")
    cmd = [
        find_ffmpeg(), "-hide_banner", "-loglevel", "error", "-protocol_whitelist", "pipe",
        "-f", "image2pipe", "-c:v", codec, "-threads", "1", "-max_pixels", "20000000", "-i", "pipe:0",
        "-map", "0:v:0", "-frames:v", "1", "-map_metadata", "-1",
        "-vf", "scale=1600:1600:force_original_aspect_ratio=decrease:force_divisible_by=2",
        "-threads", "1", "-c:v", "mjpeg", "-q:v", "3", "-f", "image2pipe", "pipe:1",
    ]
    try:
        result = subprocess.run(cmd, input=data, capture_output=True, check=True, timeout=10)
    except (subprocess.SubprocessError, OSError) as exc:
        raise ValueError("No se pudo leer esta imagen. Prueba con un JPEG o PNG más pequeño.") from exc
    if not result.stdout.startswith(b"\xff\xd8\xff"):
        raise ValueError("Sube una imagen JPEG o PNG válida.")
    return result.stdout


def safe_media_path(base: Path, name: str) -> Path | None:
    """Resolve ``name`` inside ``base`` or return None.

    Only a plain file name with a whitelisted media extension is accepted; separators,
    NUL bytes, ``..`` and symlinks that leave ``base`` are all rejected.
    """
    if not name or name in (".", "..") or any(c in name for c in "/\\\x00"):
        return None
    if Path(name).suffix.lower() not in MEDIA_TYPES:
        return None
    base = base.resolve()
    candidate = (base / name).resolve()
    if candidate.parent != base or not candidate.is_file():
        return None
    return candidate


def make_thumbnail(video: Path, out: Path, at: float = 1.0) -> None:
    """Grab a JPEG frame (max 480px wide) from ``video`` at ``at`` seconds."""
    from ..render import find_ffmpeg

    cmd = [
        find_ffmpeg(), "-hide_banner", "-loglevel", "error", "-nostats", "-y",
        "-ss", f"{at:.3f}", "-i", str(video), "-frames:v", "1",
        "-vf", "scale='min(480,iw)':-2", "-q:v", "4", str(out),
    ]  # fmt: skip
    subprocess.run(cmd, check=True, capture_output=True)
    if not out.exists():  # seek past the end of a very short video
        cmd[cmd.index("-ss") + 1] = "0"
        subprocess.run(cmd, check=True, capture_output=True)
