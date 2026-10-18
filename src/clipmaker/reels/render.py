"""Reel rendering: ffmpeg filter graphs (pure) and the single ffmpeg pass (execution).

Inputs are ordered: 0 = narration, 1 = background music (optional), then one input per shot.
"""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from ..captions import FONTS_DIR
from ..render import find_ffmpeg, subtitle_filter

WIDTH, HEIGHT, FPS = 1080, 1920, 30
VOICE_LUFS = -14.0
MUSIC_DB = -22.0
SOLID_COLOR = "0x14121f"
GRADIENT_COLORS = ("0x2b1055", "0x0f6f7a")
PAN_ZOOM = 1.15  # photos are enlarged this much so the pan has room to move
FG_ASPECT = "4/5"  # landscape footage is cropped to a centred 4:5 window over the blurred copy

Fit = Literal["cover", "blur", "pan"]


@dataclass(frozen=True)
class ShotSource:
    """One background shot: a video file (looped if short), a photo or a generated lavfi source.

    ``start`` seeks into the video, ``still`` marks a photo, and ``fit`` picks how it fills the frame:
    ``cover`` (scale + centre crop), ``blur`` (whole landscape picture over a blurred copy) or ``pan``
    (slow pan over an enlarged photo).
    """

    duration: float
    path: str | None = None
    lavfi: str | None = None
    start: float = 0.0
    still: bool = False
    fit: Fit = "cover"


def loudnorm_filter(target: float = VOICE_LUFS) -> str:
    return f"loudnorm=I={target:g}:TP=-1.5:LRA=11"


def cover_filter(width: int = WIDTH, height: int = HEIGHT, fps: int = FPS) -> str:
    """Scale to cover the frame, centre-crop to it, square pixels, constant frame rate."""
    return (
        f"scale={width}:{height}:force_original_aspect_ratio=increase:flags=bicubic,"
        f"crop={width}:{height},setsar=1,fps={fps}"
    )


def background_lavfi(kind: str, duration: float) -> str:
    size = f"{WIDTH}x{HEIGHT}"
    if kind == "solid":
        return f"color=c={SOLID_COLOR}:s={size}:r={FPS}:d={duration:.3f}"
    if kind == "gradient":
        c0, c1 = GRADIENT_COLORS
        return (
            f"gradients=s={size}:r={FPS}:d={duration:.3f}:c0={c0}:c1={c1}:"
            f"x0=0:y0=0:x1={WIDTH}:y1={HEIGHT}:speed=0.008"
        )
    raise ValueError(f"Unknown generated background '{kind}'")


def audio_graph(has_music: bool, duration: float, music_db: float = MUSIC_DB) -> str:
    """Voice normalised to -14 LUFS (padded with silence); music, if any, mixed underneath."""
    voice = f"[0:a]{loudnorm_filter()},aresample=48000,apad"
    if not has_music:
        return voice + "[aout]"
    return (
        f"{voice}[voice];"
        f"[1:a]volume={music_db:g}dB,aresample=48000,atrim=0:{duration:.3f}[music];"
        "[voice][music]amix=inputs=2:duration=first:dropout_transition=0:normalize=0[aout]"
    )


def shot_filter(shot: ShotSource, label: str, k: int) -> str:
    """Filter chain turning input ``label`` into the 1080x1920 stream ``[v{k}]``."""
    trim = f"trim=duration={shot.duration:.3f},setpts=PTS-STARTPTS[v{k}]"
    if shot.fit == "blur":
        return (
            f"[{label}]split=2[bg{k}][fg{k}];"
            f"[bg{k}]scale=270:480:force_original_aspect_ratio=increase,crop=270:480,boxblur=10:2,"
            f"scale={WIDTH}:{HEIGHT}[bb{k}];"
            f"[fg{k}]crop='min(iw,ih*{FG_ASPECT})':ih,scale={WIDTH}:{WIDTH * 5 // 4}[ff{k}];"
            f"[bb{k}][ff{k}]overlay=(W-w)/2:(H-h)/2,setsar=1,fps={FPS},{trim}"
        )
    if shot.fit == "pan":
        w, h = round(WIDTH * PAN_ZOOM), round(HEIGHT * PAN_ZOOM)
        progress = f"t/{shot.duration:.3f}" if k % 2 == 0 else f"(1-t/{shot.duration:.3f})"
        return (
            f"[{label}]scale={w}:{h}:force_original_aspect_ratio=increase:flags=bicubic,crop={w}:{h},"
            f"crop={WIDTH}:{HEIGHT}:x='(iw-ow)*{progress}':y='(ih-oh)/2',setsar=1,fps={FPS},{trim}"
        )
    return f"[{label}]{cover_filter()},{trim}"


def video_graph(
    first_input: int, durations: list[float], subtitles: str | None, shots: list[ShotSource] | None = None
) -> str:
    shots = shots or [ShotSource(duration=d) for d in durations]
    parts = [shot_filter(s, f"{first_input + k}:v", k) for k, s in enumerate(shots)]
    labels = "".join(f"[v{k}]" for k in range(len(durations)))
    parts.append(f"{labels}concat=n={len(durations)}:v=1:a=0[vcat]")
    parts.append(f"[vcat]{subtitles or 'null'}[vout]")
    return ";".join(parts)


def build_reel_command(
    ffmpeg: str,
    voice: str,
    shots: list[ShotSource],
    output: str,
    duration: float,
    music: str | None = None,
    ass_path: str | None = None,
    fonts_dir: str | None = None,
) -> list[str]:
    if not shots:
        raise ValueError("A reel needs at least one background shot.")
    cmd = [ffmpeg, "-hide_banner", "-loglevel", "error", "-nostats", "-y", "-i", voice]
    if music:
        cmd += ["-stream_loop", "-1", "-i", music]
    for s in shots:
        if s.path and s.still:
            cmd += ["-loop", "1", "-framerate", str(FPS), "-t", f"{s.duration:.3f}", "-i", s.path]
        elif s.path:
            seek = ["-ss", f"{s.start:.3f}"] if s.start > 0 else []
            cmd += ["-stream_loop", "-1", *seek, "-t", f"{s.duration:.3f}", "-i", s.path]
        elif s.lavfi:
            cmd += ["-f", "lavfi", "-i", s.lavfi]
        else:
            raise ValueError("A shot needs a path or a lavfi source.")
    subs = subtitle_filter(ass_path, fonts_dir) if ass_path else None
    graph = video_graph(2 if music else 1, [s.duration for s in shots], subs, shots) + ";" + audio_graph(bool(music), duration)
    return cmd + [
        "-filter_complex", graph, "-map", "[vout]", "-map", "[aout]",
        "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p", "-r", str(FPS),
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
        "-t", f"{duration:.3f}", "-movflags", "+faststart", "-f", "mp4", output,
    ]  # fmt: skip


def render_reel(
    voice: Path,
    shots: list[ShotSource],
    output: Path,
    duration: float,
    music: Path | None = None,
    ass_path: Path | None = None,
) -> None:
    cmd = build_reel_command(
        find_ffmpeg(), str(voice), shots, str(output), duration,
        music=str(music) if music else None,
        ass_path=str(ass_path.resolve()) if ass_path else None,
        fonts_dir=str(FONTS_DIR.resolve()),
    )  # fmt: skip
    subprocess.run(cmd, check=True, capture_output=True, text=True)
