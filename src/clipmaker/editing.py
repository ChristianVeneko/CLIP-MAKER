"""Clip editing: trim validation, caption word overrides and the per-job word cache.

Word overrides are keyed by the word's index in the job's full word list (``words.json``),
so an edit keeps the original word timing and survives later trims.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

from .options import CLIP_LENGTH_RANGES
from .subtitles import Word

WORDS_FILE = "words.json"
MIN_CLIP_SECONDS = 1.0
MAX_WORD_CHARS = 40
FALLBACK_MAX_SECONDS = max(hi for _, hi in CLIP_LENGTH_RANGES.values())

Bounds = tuple[float, float]


class EditError(ValueError):
    """An edit request that cannot be applied (readable Spanish message)."""


def max_clip_seconds(clip_length: str, original_duration: float) -> float:
    """Longest allowed edited clip: the job's clip-length maximum, never shorter than the original."""
    limit = CLIP_LENGTH_RANGES.get(clip_length, (0.0, FALLBACK_MAX_SECONDS))[1]
    return max(limit, original_duration)


def validate_range(start: float, end: float, bounds: Bounds | None, max_seconds: float) -> None:
    """0 <= start < end, inside ``bounds`` (source duration or processing window) and a sane length."""
    if not (math.isfinite(start) and math.isfinite(end)):
        raise EditError("El inicio y el final deben ser números válidos.")
    if start < 0:
        raise EditError("El inicio no puede ser negativo.")
    if start >= end:
        raise EditError("El inicio debe ser antes del final.")
    length = end - start
    if length < MIN_CLIP_SECONDS:
        raise EditError(f"El clip debe durar al menos {MIN_CLIP_SECONDS:g} s.")
    if length > max_seconds + 1e-6:
        raise EditError(f"El clip no puede durar más de {max_seconds:g} s (máximo para este trabajo).")
    if bounds is not None:
        lo, hi = bounds
        if lo > 0 and start < lo - 1e-6:
            raise EditError("El clip queda fuera del fragmento procesado del video.")
        if end > hi + 1e-6:
            if lo > 0:
                raise EditError("El clip queda fuera del fragmento procesado del video.")
            raise EditError(f"El final supera la duración del video ({hi:.1f} s).")


def _in_range(word: Word, start: float, end: float) -> bool:
    # Same overlap rule as subtitles.rebase_words, so the editor shows what gets rendered.
    return word.end > start and word.start < end


def normalize_word_text(text: str) -> str:
    clean = " ".join(str(text).split())
    if len(clean) > MAX_WORD_CHARS:
        raise EditError(f"Cada palabra puede tener como máximo {MAX_WORD_CHARS} caracteres.")
    return clean


def merge_word_edits(
    words: list[Word], previous: dict[int, str], submitted: dict[int, str], start: float, end: float
) -> dict[int, str]:
    """Validate ``submitted`` overrides for the clip range and merge them into ``previous``.

    An override equal to the transcript text is dropped; overrides outside the range are kept.
    """
    merged = dict(previous)
    for i, text in submitted.items():
        if not 0 <= i < len(words):
            raise EditError(f"La palabra #{i} no existe en la transcripción.")
        if not _in_range(words[i], start, end):
            raise EditError(f"La palabra «{words[i].text}» está fuera del clip; ajusta el recorte.")
        clean = normalize_word_text(text)
        if clean == words[i].text:
            merged.pop(i, None)
        else:
            merged[i] = clean
    return merged


def edited_words(words: list[Word], start: float, end: float, overrides: dict[int, str]) -> list[Word]:
    """Words overlapping [start, end] with overrides applied (timings kept, empty text hides)."""
    out = []
    for i, w in enumerate(words):
        if not _in_range(w, start, end):
            continue
        text = overrides.get(i, w.text)
        if text.strip():
            out.append(Word(text, w.start, w.end))
    return out


def clip_word_views(words: list[Word], start: float, end: float, overrides: dict[int, str]) -> list[dict]:
    return [
        {"i": i, "text": overrides.get(i, w.text), "original": w.text, "start": w.start, "end": w.end}
        for i, w in enumerate(words)
        if _in_range(w, start, end)
    ]


def overrides_from_json(raw: dict | None) -> dict[int, str]:
    """Overrides as stored in job.json (string keys) -> int-keyed dict."""
    return {int(k): str(v) for k, v in (raw or {}).items()}


def overrides_to_json(overrides: dict[int, str]) -> dict[str, str]:
    return {str(k): v for k, v in sorted(overrides.items())}


def save_words(path: Path, words: list[Word], bounds: Bounds | None) -> None:
    data = {"bounds": list(bounds) if bounds else None, "words": [[w.text, w.start, w.end] for w in words]}
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def load_words(path: Path) -> tuple[list[Word], Bounds | None] | None:
    """The cached word list and source bounds, or None when the job predates the editor."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        words = [Word(str(t), float(s), float(e)) for t, s, e in data["words"]]
        bounds = tuple(float(x) for x in data["bounds"]) if data.get("bounds") else None
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return words, bounds  # type: ignore[return-value]
