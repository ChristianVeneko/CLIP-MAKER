"""Speaker-aware crop planning: samples of faces -> crop keypoints (pure)."""

from __future__ import annotations

from dataclasses import dataclass

from . import cropping
from .layout import DIVIDER_PX, panel_crop, pick_split_pair, split_panels, track_size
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
    """One split panel: a fixed-size source crop at height ``y`` whose x follows ``keypoints``."""

    crop_w: int
    crop_h: int
    y: int
    keypoints: list[tuple[float, float]]


@dataclass(frozen=True)
class SplitPlan:
    panels: tuple[PanelPlan, PanelPlan]  # (top, bottom)
    panel_h: int
    divider: int


def plan_split(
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
) -> tuple[SplitPlan | None, dict]:
    """Plan a two-person split (top = left person, bottom = right person), or ``None`` when two
    people are not visible together in at least ``min_coverage`` of the samples."""
    n = len(samples)
    tracks = _tracks(samples, sample_fps)
    pair = pick_split_pair(tracks, n, min_coverage)
    info = {"split": pair is not None, "tracks": len(tracks)}
    if pair is None:
        return None, info
    panel_h, divider = split_panels(out_w, out_h, divider)
    panels = []
    for t in pair:
        face_h, face_cy, face_cx = track_size(t)
        crop_w, crop_h, y = panel_crop(face_h, face_cy, src_w, src_h, out_w, panel_h)
        raw = [t.obs[i].cx if i in t.obs else None for i in range(n)]
        xs = cropping.smooth_centers(raw, face_cx, window=max(3, int(sample_fps) | 1), deadzone=src_w * 0.03)
        crop_xs = cropping.centers_to_crop_x(xs, src_w, crop_w)
        panels.append(PanelPlan(crop_w, crop_h, y, cropping.build_keypoints(times, crop_xs, duration, step=step)))
    return SplitPlan((panels[0], panels[1]), panel_h, divider), info
