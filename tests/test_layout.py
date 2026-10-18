import re

import numpy as np
import pytest

from clipmaker.captions import build_captions
from clipmaker.cropping import interpolate
from clipmaker.framing import plan_framing, plan_split
from clipmaker.layout import (
    AUTO_MIN_COVERAGE,
    DIVIDER_PX,
    FORCED_MIN_COVERAGE,
    panel_crop,
    pick_split_pair,
    split_panels,
    split_threshold,
)
from clipmaker.speaker import FaceObs, Track
from clipmaker.subtitles import Word


def patch(seed):
    return np.random.default_rng(seed).integers(0, 255, (20, 24)).astype(np.float32)


def face(cx, cy=300.0, w=200.0, h=240.0, seed=0):
    return FaceObs(cx, cy, w, h, patch(seed))


def track(tid, cx, indices):
    return Track(id=tid, obs={i: face(cx, seed=i) for i in indices})


class TestPickSplitPair:
    def test_left_person_goes_on_top_regardless_of_track_order(self):
        right = track(0, 1440, range(20))
        left = track(1, 480, range(20))
        top, bottom = pick_split_pair([right, left], 20, AUTO_MIN_COVERAGE)
        assert (top.id, bottom.id) == (1, 0)

    def test_needs_two_tracks_visible_together_for_most_of_the_clip(self):
        a = track(0, 480, range(20))
        b = track(1, 1440, range(8))  # only 40% of the clip
        assert pick_split_pair([a, b], 20, AUTO_MIN_COVERAGE) is None
        assert pick_split_pair([a, b], 20, FORCED_MIN_COVERAGE) is not None

    def test_single_track_never_splits(self):
        assert pick_split_pair([track(0, 480, range(20))], 20, 0.0) is None

    def test_picks_the_two_most_present_tracks(self):
        a = track(0, 300, range(20))
        flicker = track(1, 900, range(13, 20))
        b = track(2, 1500, range(20))
        top, bottom = pick_split_pair([a, flicker, b], 20, AUTO_MIN_COVERAGE)
        assert (top.id, bottom.id) == (0, 2)


class TestSplitThreshold:
    @pytest.mark.parametrize("aspect", ["1:1", "4:5", "16:9"])
    def test_other_aspects_ignore_the_layout(self, aspect):
        assert split_threshold("split", aspect) is None
        assert split_threshold("auto", aspect) is None

    def test_single_never_splits(self):
        assert split_threshold("single", "9:16") is None

    def test_auto_and_forced_thresholds(self):
        assert split_threshold("auto", "9:16") == AUTO_MIN_COVERAGE
        assert split_threshold("split", "9:16") == FORCED_MIN_COVERAGE


class TestGeometry:
    def test_panels_fill_the_frame_with_the_divider_between(self):
        panel_h, divider = split_panels(1080, 1920)
        assert 2 * panel_h + divider == 1920
        assert panel_h % 2 == 0 and divider == DIVIDER_PX

    def test_odd_remainder_goes_to_the_divider(self):
        panel_h, divider = split_panels(1080, 1920, divider=15)
        assert panel_h % 2 == 0 and 2 * panel_h + divider == 1920

    def test_crop_matches_panel_aspect_and_stays_inside_source(self):
        crop_w, crop_h, y = panel_crop(face_h=240, face_cy=300, src_w=1920, src_h=1080, panel_w=1080, panel_h=952)
        assert crop_w % 2 == 0 and crop_h % 2 == 0
        assert abs(crop_w / crop_h - 1080 / 952) < 0.01
        assert crop_w <= 1920 / 2 and crop_h <= 1080
        assert 0 <= y <= 1080 - crop_h
        # the face sits in the upper half of the crop (headroom)
        assert y < 300 < y + crop_h / 2 + 1

    def test_crop_clamped_at_the_bottom_edge(self):
        _, crop_h, y = panel_crop(face_h=240, face_cy=1050, src_w=1920, src_h=1080, panel_w=1080, panel_h=952)
        assert y == 1080 - crop_h

    def test_narrow_source_shrinks_the_crop_to_fit(self):
        crop_w, crop_h, _ = panel_crop(face_h=600, face_cy=500, src_w=1000, src_h=1080, panel_w=1080, panel_h=952)
        assert crop_w <= 500 and crop_h <= 1080
        assert abs(crop_w / crop_h - 1080 / 952) < 0.02


def two_people(n, right_until=None):
    """Left face at x=480, right at x=1440 (present until ``right_until``)."""
    out = []
    for i in range(n):
        dets = [face(480, seed=i)]
        if right_until is None or i < right_until:
            dets.append(face(1440, seed=1000 + i))
        out.append(dets)
    return out


class TestPlanSplit:
    def test_auto_splits_two_stable_people_and_tracks_each_one(self):
        n, fps = 30, 6.0
        times = [i / fps for i in range(n)]
        plan, info = plan_split(times, two_people(n), 1920, 1080, 1080, 1920, 5.0, fps, AUTO_MIN_COVERAGE)
        assert plan is not None and info["split"] is True
        top, bottom = plan.panels
        assert abs(interpolate(top.keypoints, 2.0) + top.crop_w / 2 - 480) < 5
        assert abs(interpolate(bottom.keypoints, 2.0) + bottom.crop_w / 2 - 1440) < 5
        assert plan.panel_h * 2 + plan.divider == 1920

    def test_auto_falls_back_when_the_second_person_leaves_early(self):
        n, fps = 30, 6.0
        times = [i / fps for i in range(n)]
        plan, info = plan_split(times, two_people(n, right_until=10), 1920, 1080, 1080, 1920, 5.0, fps, AUTO_MIN_COVERAGE)
        assert plan is None and info["split"] is False

    def test_no_faces_no_split(self):
        times = [i / 6 for i in range(12)]
        plan, _ = plan_split(times, [[] for _ in times], 1920, 1080, 1080, 1920, 2.0, 6.0, FORCED_MIN_COVERAGE)
        assert plan is None

    def test_single_layout_framing_unchanged(self):
        """plan_framing keeps the active-speaker behaviour for the same two-person input."""
        n, fps = 30, 6.0
        times = [i / fps for i in range(n)]
        kps, info = plan_framing(times, two_people(n), src_w=1920, crop_w=606, duration=5.0, sample_fps=fps)
        assert info["backend"] == "speaker" and info["tracks"] == 2


def fake_measure(preset, text, size):
    return 0.5 * size * len(text)


WORDS = [Word("hola", 0.0, 0.4), Word("que", 0.4, 0.6), Word("tal", 0.6, 1.0)]


def text_ys(ass):
    ys = []
    for line in ass.splitlines():
        if line.startswith("Dialogue: 1,"):
            ys.append(float(re.search(r"\\pos\([\d.]+,([\d.]+)\)", line).group(1)))
    return ys


class TestCenteredCaptions:
    def test_center_y_puts_the_caption_on_the_divider(self):
        ass = build_captions(WORDS, "mozi", 1080, 1920, measure=fake_measure, center_y=960)
        ys = text_ys(ass)
        assert ys and all(abs(y - 960) < 60 for y in ys)
        assert ",5,0,0,0,1" in ass  # Default style keeps Alignment 5

    def test_multi_line_block_is_centred_on_center_y(self):
        ass = build_captions(WORDS * 3, "karaoke", 1080, 1920, measure=fake_measure, center_y=960)
        ys = sorted(set(text_ys(ass)))
        assert len(ys) >= 2
        assert abs((ys[0] + ys[-1]) / 2 - 960) < 60

    def test_default_anchor_unchanged(self):
        ys = text_ys(build_captions(WORDS, "mozi", 1080, 1920, measure=fake_measure))
        assert ys and abs(max(ys) - 1920 * 0.72) < 60  # last line at the preset anchor
