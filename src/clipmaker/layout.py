"""Two-person split layout: decision and geometry (pure).

In the ``split`` layout a 9:16 output stacks two face-tracked crops (top = the person on the
left of the source, bottom = the person on the right) separated by a horizontal divider stripe;
captions are centred vertically on the divider.
"""

from __future__ import annotations

from statistics import median

from .speaker import Track

DIVIDER_PX = 16
DIVIDER_COLOR = "#000000"
# Share of the clip in which both people must be visible together.
AUTO_MIN_COVERAGE = 0.6  # `auto`: "two stable face tracks visible for most of the clip"
FORCED_MIN_COVERAGE = 0.2  # explicit `split`: accept less, but still needs two people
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
    y = int(round(min(max(face_cy - HEADROOM * crop_h, 0), src_h - crop_h)))
    return crop_w, crop_h, y


def track_size(track: Track) -> tuple[float, float, float]:
    """Median (face height, face centre y, face centre x) of a track."""
    obs = list(track.obs.values())
    return median(o.h for o in obs), median(o.cy for o in obs), median(o.cx for o in obs)
