import subprocess

import cv2
import numpy as np
import pytest

from clipmaker.clip_images import ImageInsert
from clipmaker.options import JobOptions
from clipmaker.pipeline import render_single_clip
from clipmaker.render import find_ffmpeg
from clipmaker.selection import Clip


@pytest.mark.e2e
def test_timed_image_renders_only_in_its_source_interval_on_a_partial_vod(tmp_path):
    try:
        ffmpeg = find_ffmpeg()
    except RuntimeError as exc:
        pytest.skip(str(exc))
    source, still, out = (tmp_path / name for name in ("source.mp4", "still.jpg", "out.mp4"))
    subprocess.run(
        [ffmpeg, "-v", "error", "-f", "lavfi", "-i", "color=blue:s=240x136:r=12:d=4",
         "-f", "lavfi", "-i", "sine=frequency=440:duration=4", "-c:v", "libx264", "-c:a", "aac", str(source)],
        check=True,
    )
    assert cv2.imwrite(str(still), np.full((144, 144, 3), (0, 0, 255), dtype=np.uint8))
    render_single_clip(
        source, Clip(start=431, end=434, title="Anuel"), [], out,
        JobOptions(aspect_ratio="16:9", caption_style="none", clip_effects="podcast"),
        source_offset=430, image_inserts=[ImageInsert(still, 432, 433)],
    )
    video = cv2.VideoCapture(str(out))
    try:
        for seconds, channel in ((0.5, 0), (1.5, 2), (2.5, 0)):
            video.set(cv2.CAP_PROP_POS_MSEC, seconds * 1000)
            ok, frame = video.read()
            assert ok
            bgr = frame[frame.shape[0] // 2, frame.shape[1] // 2]
            assert bgr[channel] > 200 and bgr[2 - channel] < 25, (seconds, bgr)
        video.set(cv2.CAP_PROP_POS_MSEC, 2750)
        ok, frame = video.read()
        assert ok and np.ptp(frame[frame.shape[0] // 2, frame.shape[1] // 2]) < 10
    finally:
        video.release()
    audio = subprocess.check_output([ffmpeg, "-v", "error", "-i", str(out), "-map", "0:a:0", "-f", "s16le", "-"])
    assert len(audio) >= 3 * 48000 * 2
