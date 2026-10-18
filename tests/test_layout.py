import re

import numpy as np
import pytest

from clipmaker.captions import build_captions
from clipmaker.cropping import interpolate
from clipmaker.framing import plan_framing, plan_layout
from clipmaker.layout import (
    AUTO_MIN_COVERAGE,
    DIVIDER_PX,
    FORCED_MIN_COVERAGE,
    panel_crop,
    pick_split_pair,
    shot_segments,
    split_panels,
    split_threshold,
    two_people_flags,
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


class TestPlanLayout:
    def test_two_stable_people_split_the_whole_clip_and_each_is_tracked(self):
        n, fps = 30, 6.0
        times = [i / fps for i in range(n)]
        plan, info = plan_layout(times, two_people(n), 1920, 1080, 1080, 1920, 5.0, fps, AUTO_MIN_COVERAGE)
        assert plan is not None and plan.split_ranges == [(0.0, 5.0)]
        top, bottom = plan.panels
        assert abs(interpolate(top.x_keypoints, 2.0) + top.crop_w / 2 - 480) < 5
        assert abs(interpolate(bottom.x_keypoints, 2.0) + bottom.crop_w / 2 - 1440) < 5
        assert plan.panel_h * 2 + plan.divider == 1920

    def test_alternating_shots_split_only_the_two_person_shot(self):
        fps = 6.0
        solo = [[face(960, w=400, h=480, seed=i)] for i in range(18)]  # 0-3 s full-frame single person
        duo = two_people(18)  # 3-6 s side by side
        samples = solo + duo + solo
        times = [i / fps for i in range(len(samples))]
        plan, info = plan_layout(times, samples, 1920, 1080, 1080, 1920, 9.0, fps, AUTO_MIN_COVERAGE)
        assert plan is not None and len(plan.split_ranges) == 1
        a, b = plan.split_ranges[0]
        assert abs(a - 3.0) < 0.25 and abs(b - 6.0) < 0.25
        top, bottom = plan.panels
        assert abs(interpolate(top.x_keypoints, 4.5) + top.crop_w / 2 - 480) < 5
        assert abs(interpolate(bottom.x_keypoints, 4.5) + bottom.crop_w / 2 - 1440) < 5
        assert info["shots"] == 3

    def test_forced_split_never_splits_a_single_person_shot(self):
        fps = 6.0
        samples = [[face(960, w=400, h=480, seed=i)] for i in range(30)]
        times = [i / fps for i in range(30)]
        plan, _ = plan_layout(times, samples, 1920, 1080, 1080, 1920, 5.0, fps, FORCED_MIN_COVERAGE)
        assert plan is None

    def test_second_person_seen_only_briefly_does_not_split(self):
        n, fps = 30, 6.0
        times = [i / fps for i in range(n)]
        plan, _ = plan_layout(times, two_people(n, right_until=4), 1920, 1080, 1080, 1920, 5.0, fps, AUTO_MIN_COVERAGE)
        assert plan is None

    def test_no_faces_no_split(self):
        times = [i / 6 for i in range(12)]
        plan, _ = plan_layout(times, [[] for _ in times], 1920, 1080, 1080, 1920, 2.0, 6.0, FORCED_MIN_COVERAGE)
        assert plan is None

    def test_single_layout_framing_unchanged(self):
        """plan_framing keeps the active-speaker behaviour for the same two-person input."""
        n, fps = 30, 6.0
        times = [i / fps for i in range(n)]
        kps, info = plan_framing(times, two_people(n), src_w=1920, crop_w=606, duration=5.0, sample_fps=fps)
        assert info["backend"] == "speaker" and info["tracks"] == 2


class TestShotSegments:
    def test_flags_need_two_horizontally_separated_faces(self):
        assert two_people_flags([[face(480), face(1440)], [face(960)], [], [face(900), face(960)]]) == [
            True, False, False, False,
        ]  # fmt: skip

    def test_segments_follow_the_shots(self):
        flags = [False] * 12 + [True] * 12 + [False] * 12
        assert shot_segments(flags, 6.0, AUTO_MIN_COVERAGE) == [(0, 12, False), (12, 24, True), (24, 36, False)]

    def test_short_dropout_does_not_flip_the_layout(self):
        flags = [True] * 10 + [False] * 2 + [True] * 10
        assert shot_segments(flags, 6.0, AUTO_MIN_COVERAGE) == [(0, 22, True)]

    def test_short_blip_does_not_split(self):
        flags = [False] * 10 + [True] * 2 + [False] * 10
        assert shot_segments(flags, 6.0, FORCED_MIN_COVERAGE) == [(0, 22, False)]

    def test_shot_shorter_than_the_minimum_is_absorbed(self):
        flags = [False] * 12 + [True] * 4 + [False] * 12  # 0.67 s two-person shot
        assert shot_segments(flags, 6.0, AUTO_MIN_COVERAGE, min_shot_s=1.0) == [(0, 28, False)]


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


class TestCaptionCenterRanges:
    def test_only_chunks_inside_the_ranges_are_centred(self):
        words = [Word("uno", 0.0, 0.5), Word("dos.", 0.5, 1.0), Word("tres", 3.0, 3.5), Word("cuatro.", 3.5, 4.0)]
        ass = build_captions(
            words, "mozi", 1080, 1920, measure=fake_measure, center_y=960, center_ranges=[(2.5, 5.0)]
        )
        by_start = {}
        for line in ass.splitlines():
            if line.startswith("Dialogue: 1,"):
                start = line.split(",")[1]
                by_start.setdefault(start, []).append(float(re.search(r"\\pos\([\d.]+,([\d.]+)\)", line).group(1)))
        early = [y for k, ys in by_start.items() if k < "0:00:02.00" for y in ys]
        late = [y for k, ys in by_start.items() if k >= "0:00:02.00" for y in ys]
        assert early and late
        assert max(early) > 1200  # normal anchor (lower third)
        assert all(abs(y - 960) < 80 for y in late)  # centred on the divider

    def test_center_y_without_ranges_centres_everything(self):
        ys = text_ys(build_captions(WORDS, "mozi", 1080, 1920, measure=fake_measure, center_y=960))
        assert all(abs(y - 960) < 80 for y in ys)

    def test_chunk_crossing_a_layout_boundary_is_split_there(self):
        words = [Word("uno", 2.0, 2.3), Word("dos", 2.3, 2.6), Word("tres", 2.6, 2.9)]  # one chunk
        ass = build_captions(words, "mozi", 1080, 1920, measure=fake_measure, center_y=960, center_ranges=[(2.5, 5.0)])
        rows = [
            (line.split(",")[1], float(re.search(r"\\pos\([\d.]+,([\d.]+)\)", line).group(1)), line)
            for line in ass.splitlines()
            if line.startswith("Dialogue: 1,")
        ]
        tres = [y for _, y, line in rows if "TRES" in line]
        uno = [y for _, y, line in rows if "UNO" in line]
        assert tres and all(abs(y - 960) < 80 for y in tres)
        assert uno and all(y > 1200 for y in uno)
