"""Timeline planning (pure): map script segments onto spoken time and cut them into shots."""

from __future__ import annotations

import math
import re
import unicodedata
from dataclasses import dataclass
from difflib import SequenceMatcher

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


def _norm(token: str) -> str:
    plain = unicodedata.normalize("NFKD", token.lower())
    return re.sub(r"[^a-z0-9]", "", "".join(c for c in plain if not unicodedata.combining(c)))


def _spread(texts: list[str], start: float, end: float) -> list[Word]:
    step = max(end - start, 0.01 * len(texts)) / len(texts)
    return [Word(t, round(start + i * step, 3), round(start + (i + 1) * step, 3)) for i, t in enumerate(texts)]


def align_to_script(words: list[Word], script_text: str) -> list[Word]:
    """Caption words spelled as in the script (names, numbers) on whisper's timing.

    Whisper mishears names ("Lundin" for "Lunin", "José Lu" for "Joselu"); the narration *is* the script, so
    matching runs keep whisper's times and mismatched runs spread the script words over the heard span.
    """
    tokens = script_text.split()
    if not words or not tokens:
        return words
    ops = SequenceMatcher(None, [_norm(w.text) for w in words], [_norm(t) for t in tokens], autojunk=False)
    out: list[Word] = []
    for tag, i1, i2, j1, j2 in ops.get_opcodes():
        if tag == "equal":
            out += [Word(tokens[j1 + k], words[i1 + k].start, words[i1 + k].end) for k in range(i2 - i1)]
        elif tag == "replace":
            out += _spread(tokens[j1:j2], words[i1].start, words[i2 - 1].end)
        elif tag == "insert":  # script words whisper did not hear: squeeze them into the gap
            start = out[-1].end if out else words[0].start
            end = words[i1].start if i1 < len(words) else words[-1].end
            out += _spread(tokens[j1:j2], start, max(start, end))
    return out
