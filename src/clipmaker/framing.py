"""Speaker-aware crop planning: samples of faces -> crop keypoints (pure)."""

from __future__ import annotations

from dataclasses import dataclass
from statistics import median

from . import cropping
from .layout import (
    DIVIDER_PX,
    panel_crop,
    panel_y,
    pick_split_pair,
    shot_segments,
    split_panels,
    track_size,
    two_people_flags,
)
from .speaker import (
    FaceObs,
    Track,
    build_tracks,
    choose_speakers,
    crop_centers,
    prune_tracks,
    smooth_energy,
    track_energies,
)

MIN_HOLD = 1.5  # seconds a speaker is held before another may take over
ENERGY_WINDOW_S = 1.0


def _tracks(samples: list[list[FaceObs]], sample_fps: float) -> list[Track]:
    return prune_tracks(build_tracks(samples, max_gap=max(2, int(sample_fps))), min_obs=max(3, int(sample_fps / 2)))


def plan_framing(
    times: list[float],
    samples: list[list[FaceObs]],
    src_w: int,
    crop_w: int,
    duration: float,
    sample_fps: float,
    step: float = 0.5,
) -> tuple[list[tuple[float, float]], dict]:
    """Return crop-x keypoints (piecewise linear, hard cuts on speaker switches) and diagnostics."""
    n = len(samples)
    tracks = _tracks(samples, sample_fps)
    default_x = src_w / 2
    dt = 1.0 / sample_fps
    if not tracks:
        xs, cuts = [default_x] * n, [False] * n
        speakers: list[int | None] = [None] * n
        backend = "center"
    else:
        window = max(3, int(round(ENERGY_WINDOW_S * sample_fps)) | 1)
        energy = {tid: smooth_energy(row, window) for tid, row in track_energies(tracks, n).items()}
        present = [{t.id for t in tracks if i in t.obs} for i in range(n)]
        areas = {t.id: [t.obs[i].area if i in t.obs else 0.0 for i in range(n)] for t in tracks}
        speakers = choose_speakers(present, energy, dt, min_hold=MIN_HOLD, areas=areas)
        xs, cuts = crop_centers(tracks, speakers, default_x, crop_w)
        backend = "speaker"
    xs = cropping.smooth_segments(xs, cuts, deadzone=src_w * 0.03, window=max(3, int(sample_fps) | 1))
    crop_xs = cropping.centers_to_crop_x(xs, src_w, crop_w)
    kps = cropping.build_cut_keypoints(times, crop_xs, cuts, duration, step=step)
    switches = sum(
        1 for i in range(1, n) if speakers[i] is not None and speakers[i - 1] is not None and speakers[i] != speakers[i - 1]
    )
    info = {
        "backend": backend,
        "tracks": len(tracks),
        "speaker_switches": switches,
        "cuts": sum(cuts),
        "speakers": speakers,
    }
    return kps, info


@dataclass(frozen=True)
class PanelPlan:
    """One split panel: a fixed-size source crop whose x and y follow piecewise-linear keypoints
    (they jump at shot boundaries)."""

    crop_w: int
    crop_h: int
    x_keypoints: list[tuple[float, float]]
    y_keypoints: list[tuple[float, float]]


@dataclass(frozen=True)
class LayoutPlan:
    panels: tuple[PanelPlan, PanelPlan]  # (top, bottom)
    panel_h: int
    divider: int
    split_ranges: list[tuple[float, float]]  # clip-local seconds shown as split; the rest is single


def _boundary(times: list[float], i: int, duration: float) -> float:
    if i <= 0:
        return 0.0
    if i >= len(times):
        return duration
    return round((times[i - 1] + times[i]) / 2, 3)


def _panel_track(
    values: list[float | None], segments: list[tuple[int, int]], n: int
) -> tuple[list[float], list[bool]]:
    """Per-sample values defined inside ``segments``; elsewhere hold the next segment's first
    value (or the last one) so the hidden single-layout stretches never pan. Cuts at boundaries."""
    out: list[float | None] = list(values)
    cuts = [False] * n
    for a, b in segments:
        cuts[a] = a > 0
        if b < n:
            cuts[b] = True
    nxt: float | None = None
    for i in range(n - 1, -1, -1):
        if out[i] is None:
            out[i] = nxt
        else:
            nxt = out[i]
    prev: float | None = None
    for i in range(n):
        if out[i] is None:
            out[i] = prev
        prev = out[i]
    return [float(v) for v in out], cuts  # type: ignore[arg-type]


def plan_layout(
    times: list[float],
    samples: list[list[FaceObs]],
    src_w: int,
    src_h: int,
    out_w: int,
    out_h: int,
    duration: float,
    sample_fps: float,
    min_coverage: float,
    divider: int = DIVIDER_PX,
    step: float = 0.5,
) -> tuple[LayoutPlan | None, dict]:
    """Per-shot split planning: shots where two people are side by side for at least
    ``min_coverage`` of the shot are split (top = left person, bottom = right person); every
    other shot keeps the single active-speaker crop. ``None`` when no shot splits."""
    n = len(samples)
    shots = shot_segments(two_people_flags(samples), sample_fps, min_coverage)
    info: dict = {"shots": len(shots), "split_shots": 0}
    pairs: list[tuple[int, int, tuple[Track, Track]]] = []
    for a, b, split in shots:
        if not split:
            continue
        pair = pick_split_pair(_tracks(samples[a:b], sample_fps), b - a, min_coverage)
        if pair is not None:
            pairs.append((a, b, pair))
    info["split_shots"] = len(pairs)
    if not pairs:
        return None, info
    panel_h, divider = split_panels(out_w, out_h, divider)
    segments = [(a, b) for a, b, _ in pairs]
    panels = []
    for k in (0, 1):
        face_h = median(track_size(pair[k])[0] for _, _, pair in pairs)
        crop_w, crop_h, _ = panel_crop(face_h, src_h / 2, src_w, src_h, out_w, panel_h)
        xs: list[float | None] = [None] * n
        ys: list[float | None] = [None] * n
        for a, b, pair in pairs:
            t = pair[k]
            _, face_cy, face_cx = track_size(t)
            raw = [t.obs[i].cx if i in t.obs else None for i in range(b - a)]
            seg_x = cropping.smooth_centers(raw, face_cx, window=max(3, int(sample_fps) | 1), deadzone=src_w * 0.03)
            xs[a:b] = cropping.centers_to_crop_x(seg_x, src_w, crop_w)
            ys[a:b] = [panel_y(face_cy, crop_h, src_h)] * (b - a)
        x_vals, cuts = _panel_track(xs, segments, n)
        y_vals, _ = _panel_track(ys, segments, n)
        panels.append(
            PanelPlan(
                crop_w,
                crop_h,
                cropping.build_cut_keypoints(times, x_vals, cuts, duration, step=step),
                cropping.build_cut_keypoints(times, y_vals, cuts, duration, step=step),
            )
        )
    ranges = [(_boundary(times, a, duration), _boundary(times, b, duration)) for a, b in segments]
    return LayoutPlan((panels[0], panels[1]), panel_h, divider, ranges), info
