"""Timeline planning (pure): map script segments onto spoken time and cut them into shots."""

from __future__ import annotations

import math
from dataclasses import dataclass

from ..subtitles import Word
from .script import word_count

MAX_SHOT = 3.5  # seconds: keep the background moving
MIN_SHOT = 1.2  # shorter beats are merged into a neighbour


@dataclass(frozen=True)
class Span:
    start: float
    end: float
    index: int  # spoken segment index (hook, beats..., closing)


@dataclass(frozen=True)
class Shot:
    start: float
    end: float
    segment: int

    @property
    def duration(self) -> float:
        return self.end - self.start


def segment_spans(parts: list[str], words: list[Word], total: float) -> list[Span]:
    """Time span of each script part.

    Whisper words never match the script exactly, so boundaries are placed proportionally to the
    script's word counts and snapped to the start of the matching whisper word.
    """
    if not parts:
        return []
    counts = [max(1, word_count(p)) for p in parts]
    all_count = sum(counts)
    starts = [0.0]
    for k in range(1, len(parts)):
        share = sum(counts[:k]) / all_count
        if words:
            idx = min(len(words) - 1, max(0, round(share * len(words))))
            t = words[idx].start
        else:
            t = share * total
        starts.append(round(min(total, max(starts[-1], t)), 3))
    ends = [*starts[1:], round(total, 3)]
    return [Span(s, e, i) for i, (s, e) in enumerate(zip(starts, ends, strict=True))]


def _merge_short(spans: list[Span], min_shot: float) -> list[Span]:
    merged: list[Span] = []
    carry: float | None = None  # start of short leading spans waiting for the next one
    for span in spans:
        start = span.start if carry is None else carry
        if span.end - start < min_shot:
            if merged:
                prev = merged[-1]
                merged[-1] = Span(prev.start, span.end, prev.index)
            else:
                carry = start
            continue
        merged.append(Span(start, span.end, span.index))
        carry = None
    if carry is not None and spans:  # everything was short: one span for the whole thing
        merged.append(Span(carry, spans[-1].end, spans[-1].index))
    return merged


def plan_shots(spans: list[Span], max_shot: float = MAX_SHOT, min_shot: float = MIN_SHOT) -> list[Shot]:
    """Beat-based cuts: one or more equal shots per (merged) span, none longer than ``max_shot``."""
    shots: list[Shot] = []
    for span in _merge_short(spans, min_shot):
        length = span.end - span.start
        n = max(1, math.ceil(length / max_shot - 1e-9))
        step = length / n
        for k in range(n):
            start = round(span.start + k * step, 3)
            end = round(span.end if k == n - 1 else span.start + (k + 1) * step, 3)
            shots.append(Shot(start, end, span.index))
    return shots
