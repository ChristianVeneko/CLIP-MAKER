"""End-to-end smoke test of the core loop: source video + SRT + clip range -> captioned vertical mp4.

No network, no OpenAI and no whisper model: the transcript comes from an SRT and the clip from a
clips file. The input is synthesised with ffmpeg (testsrc + sine) in a temporary directory.
"""

import json
import re
import subprocess

import pytest

from clipmaker import cli
from clipmaker.detection import probe_video
from clipmaker.render import find_ffmpeg


@pytest.fixture(scope="module")
def ffmpeg() -> str:
    try:
        return find_ffmpeg()
    except RuntimeError as exc:
        pytest.skip(f"ffmpeg with libass not available: {exc}")


def _duration(ffmpeg: str, path) -> float:
    """Container duration from ``ffmpeg -i`` (avoids requiring ffprobe)."""
    err = subprocess.run([ffmpeg, "-hide_banner", "-i", str(path)], capture_output=True, text=True).stderr
    h, m, s = re.search(r"Duration: (\d+):(\d+):([\d.]+)", err).groups()
    return int(h) * 3600 + int(m) * 60 + float(s)


def _streams(ffmpeg: str, path) -> str:
    return subprocess.run([ffmpeg, "-hide_banner", "-i", str(path)], capture_output=True, text=True).stderr


@pytest.mark.e2e
def test_render_core_loop_produces_captioned_vertical_clip(ffmpeg, tmp_path, capsys):
    workdir, output = tmp_path / "workdir", tmp_path / "output"
    video_dir = workdir / "smoke"
    video_dir.mkdir(parents=True)
    source = video_dir / "source.mp4"
    subprocess.run(
        [
            ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
            "-f", "lavfi", "-i", "testsrc=size=640x360:rate=30:duration=6",
            "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=44100:duration=6",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(source),
        ],
        check=True,
    )  # fmt: skip
    srt = tmp_path / "subs.srt"
    srt.write_text(
        "1\n00:00:00,500 --> 00:00:02,500\nhola mundo desde clipmaker\n\n"
        "2\n00:00:02,600 --> 00:00:05,500\nesta prueba no usa la red\n",
        encoding="utf-8",
    )
    clips = tmp_path / "clips.json"
    clips.write_text(json.dumps({"clips": [{"start": 1.0, "end": 5.0, "title": "Smoke test"}]}), encoding="utf-8")

    code = cli.main(
        [
            "render", "smoke", "--clips-file", str(clips), "--srt", str(srt), "--language", "es",
            "--aspect-ratio", "9:16", "--caption-style", "mozi",
            "--workdir", str(workdir), "--output", str(output),
        ]
    )  # fmt: skip
    assert code == 0, capsys.readouterr().err

    mp4 = output / "smoke" / "01_smoke-test.mp4"
    assert mp4.is_file() and mp4.stat().st_size > 0
    assert re.search(r"Stream #\d+:\d+.*: Video:", _streams(ffmpeg, mp4))
    width, height, _, _ = probe_video(mp4)
    assert (width, height) == (1080, 1920)
    assert _duration(ffmpeg, mp4) == pytest.approx(4.0, abs=0.3)
    ass = mp4.with_suffix(".ass").read_text(encoding="utf-8")
    assert "Dialogue:" in ass and "PRUEBA" in ass.upper()
