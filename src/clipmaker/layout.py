"""Two-person split layout: decision and geometry (pure).

In the ``split`` layout a 9:16 output stacks two face-tracked crops (top = the person on the
left of the source, bottom = the person on the right) separated by a horizontal divider stripe;
captions are centred vertically on the divider.
"""

from __future__ import annotations

from statistics import median

from .speaker import FaceObs, Track

DIVIDER_PX = 16
DIVIDER_COLOR = "#000000"
# Share of a shot in which both people must be visible together for that shot to split.
AUTO_MIN_COVERAGE = 0.6  # `auto`: two faces visible together for most of the shot
FORCED_MIN_COVERAGE = 0.4  # explicit `split`: accepts more dropouts, still never splits a solo shot
MIN_SHOT_S = 1.0  # shorter layout runs are absorbed by their neighbours (no flicker)
VOTE_WINDOW_S = 1.0  # majority vote window that removes 1-2 sample face dropouts
SPLIT_ASPECT = "9:16"
FACE_SCALE = 3.0  # crop height as a multiple of the face height
MIN_CROP_SHARE = 0.45  # never crop less than this share of the source height
HEADROOM = 0.4  # face centre sits at this share of the crop height


def split_threshold(layout: str, aspect_ratio: str) -> float | None:
    """Minimum co-visibility needed to split, or ``None`` when split must not be tried."""
    if aspect_ratio != SPLIT_ASPECT or layout == "single":
        return None
    return FORCED_MIN_COVERAGE if layout == "split" else AUTO_MIN_COVERAGE


def pick_split_pair(tracks: list[Track], n_samples: int, min_coverage: float) -> tuple[Track, Track] | None:
    """The two most present tracks, ordered (top, bottom) = (left, right), if both are visible
    together in at least ``min_coverage`` of the samples."""
    if len(tracks) < 2 or n_samples <= 0:
        return None
    a, b = sorted(tracks, key=lambda t: (-len(t.obs), t.id))[:2]
    together = len(a.obs.keys() & b.obs.keys())
    if together < max(1, min_coverage * n_samples):
        return None
    mean_x = lambda t: sum(o.cx for o in t.obs.values()) / len(t.obs)  # noqa: E731
    return (a, b) if mean_x(a) <= mean_x(b) else (b, a)


def two_people_flags(samples: list[list[FaceObs]]) -> list[bool]:
    """Per sample: are two people side by side (two faces whose centres are further apart
    horizontally than the wider face)?"""
    out = []
    for faces in samples:
        top2 = sorted(faces, key=lambda f: -f.area)[:2]
        out.append(len(top2) == 2 and abs(top2[0].cx - top2[1].cx) > max(top2[0].w, top2[1].w))
    return out


def _runs(labels: list[bool]) -> list[list]:
    runs: list[list] = []
    for i, v in enumerate(labels):
        if runs and runs[-1][2] == v:
            runs[-1][1] = i + 1
        else:
            runs.append([i, i + 1, v])
    return runs


def shot_segments(
    flags: list[bool], sample_fps: float, min_coverage: float, min_shot_s: float = MIN_SHOT_S
) -> list[tuple[int, int, bool]]:
    """Split the samples into shots and decide each one: ``(start, end, split)`` in sample indices.

    Flags are majority-voted over ``VOTE_WINDOW_S`` (removes short dropouts), runs shorter than
    ``min_shot_s`` are absorbed by the previous run, and a shot splits when two people are
    visible together in at least ``min_coverage`` of its samples.
    """
    n = len(flags)
    if n == 0:
        return []
    half = max(1, int(round(VOTE_WINDOW_S * sample_fps)) // 2)
    voted = []
    for i in range(n):
        seg = flags[max(0, i - half) : i + half + 1]
        voted.append(sum(seg) * 2 > len(seg))
    min_len = max(1, int(round(min_shot_s * sample_fps)))
    runs = _runs(voted)
    while len(runs) > 1:
        short = next((k for k, r in enumerate(runs) if r[1] - r[0] < min_len), None)
        if short is None:
            break
        if short == 0:
            runs[1][0] = runs[0][0]
        else:
            runs[short - 1][1] = runs[short][1]
        del runs[short]
        merged: list[list] = []
        for r in runs:
            if merged and merged[-1][2] == r[2]:
                merged[-1][1] = r[1]
            else:
                merged.append(r)
        runs = merged
    out: list[tuple[int, int, bool]] = []
    for a, b, _ in runs:
        split = sum(flags[a:b]) >= min_coverage * (b - a)
        if out and out[-1][2] == split:
            out[-1] = (out[-1][0], b, split)
        else:
            out.append((a, b, split))
    return out


def split_panels(out_w: int, out_h: int, divider: int = DIVIDER_PX) -> tuple[int, int]:
    """(panel height, divider height): two even-height panels plus the divider fill ``out_h``."""
    panel_h = (out_h - divider) // 2
    panel_h -= panel_h % 2
    return panel_h, out_h - 2 * panel_h


def _even(v: float) -> int:
    n = int(v)
    return n - (n % 2)


def panel_crop(
    face_h: float, face_cy: float, src_w: int, src_h: int, panel_w: int, panel_h: int
) -> tuple[int, int, int]:
    """Source crop (width, height, top y) for one person, with the panel's aspect ratio.

    Sized from the face (with headroom), at most half the source width so each panel shows
    one person, and kept inside the frame.
    """
    aspect = panel_w / panel_h
    crop_h = min(float(src_h), max(face_h * FACE_SCALE, src_h * MIN_CROP_SHARE))
    crop_w = crop_h * aspect
    max_w = src_w / 2
    if crop_w > max_w:
        crop_w = max_w
        crop_h = crop_w / aspect
    crop_w, crop_h = _even(crop_w), _even(crop_h)
    return crop_w, crop_h, panel_y(face_cy, crop_h, src_h)


def panel_y(face_cy: float, crop_h: int, src_h: int) -> int:
    """Top of a crop of height ``crop_h`` that leaves headroom above the face, inside the frame."""
    return int(round(min(max(face_cy - HEADROOM * crop_h, 0), src_h - crop_h)))


def track_size(track: Track) -> tuple[float, float, float]:
    """Median (face height, face centre y, face centre x) of a track."""
    obs = list(track.obs.values())
    return median(o.h for o in obs), median(o.cy for o in obs), median(o.cx for o in obs)
