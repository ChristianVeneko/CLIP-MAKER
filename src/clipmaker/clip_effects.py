"""Deterministic, clip-relative podcast effect presets."""

from __future__ import annotations

from .render import zoom_filter

EFFECT_PRESETS = ("off", "podcast", "podcast-bold")


def effect_filter(preset: str, duration: float, out_w: int = 1080, out_h: int = 1920) -> str:
    """Build a bounded effect chain using output-local seconds; no user filter text is accepted."""
    if preset == "off" or duration < 2.0:
        return ""
    if preset not in EFFECT_PRESETS:
        raise ValueError(f"Unknown clip effect preset: {preset}")
    interval, zoom, monochrome, accent = (5.5, 1.10, 0.7, 0.55) if preset == "podcast" else (4.5, 1.16, 1.0, 0.8)
    zooms = []
    mono = []
    red = []
    magenta = []
    point = 1.5
    while point < duration:
        end = min(duration, point + 0.7)
        zooms.append(f"between(t,{point:.3f},{end:.3f})")
        mono.append(f"between(t,{point + 1.05:.3f},{min(duration, point + 1.05 + monochrome):.3f})")
        red.append(f"between(t,{point + 2.15:.3f},{min(duration, point + 2.15 + accent):.3f})")
        magenta.append(f"between(t,{point + 3.25:.3f},{min(duration, point + 3.25 + accent):.3f})")
        point += interval
    zoom_expr = f"if({' + '.join(zooms)}, {zoom:.2f}, 1)"
    filters = [zoom_filter(out_w, out_h, zoom_expr)]
    if mono:
        filters.append(f"hue=s=0:enable='{' + '.join(mono)}'")
    if red:
        filters.append(f"colorchannelmixer=rr=1.15:gg=0.82:bb=0.82:enable='{' + '.join(red)}'")
        filters.append(f"colorchannelmixer=rr=1.08:gg=0.78:bb=1.08:enable='{' + '.join(magenta)}'")
    return ",".join(filters)
