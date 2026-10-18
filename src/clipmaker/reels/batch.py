"""Batch production of N reels: serial, resumable, never overwriting a finished output.

Everything with side effects (OpenAI, whisper, Pexels, ffmpeg) is injected through :class:`Deps`
so the orchestration is testable without network or ffmpeg.
"""

from __future__ import annotations

import itertools
import json
import os
import threading
from concurrent.futures import ThreadPoolExecutor
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from ..captions import NONE, build_captions, resolve_style_id
from ..options import ModelTier
from ..selection import LANGUAGE_NAMES
from ..subtitles import Word
from .render import HEIGHT, WIDTH, ShotSource, background_lavfi
from .script import ReelScript, segment_keywords, segment_queries, spoken_parts, spoken_text, validate_topic
from .stock import StockClip
from .timeline import align_to_script, plan_shots, segment_spans
from .tts import DEFAULT_VOICE, VOICES

MAX_COUNT = 10
TAIL = 0.5  # seconds of breathing room after the last word
WEB_WORKERS = 4  # parallel YouTube/Commons searches and section downloads
Background = Literal["web", "stock", "uploads", "solid", "gradient"]
BACKGROUNDS: tuple[str, ...] = Background.__args__  # type: ignore[attr-defined]
STOCK_MISSING = "PEXELS_API_KEY is not set: use your own clips or a generated background."

Report = Callable[..., None]


class ReelOptions(BaseModel):
    topic: str
    count: int = Field(default=3, ge=1, le=MAX_COUNT)
    language: str = "es"
    voice: str = DEFAULT_VOICE
    caption_style: str = "mozi"
    model_tier: ModelTier = "powerful"
    background: Background = "gradient"
    clip_paths: list[str] = Field(default_factory=list)
    music_path: str | None = None

    @field_validator("topic")
    @classmethod
    def _topic(cls, v: str) -> str:
        return validate_topic(v)

    @field_validator("language")
    @classmethod
    def _language(cls, v: str) -> str:
        code = v.strip().lower()
        if code not in LANGUAGE_NAMES:
            raise ValueError(f"Unsupported language '{v}'")
        return code

    @field_validator("voice")
    @classmethod
    def _voice(cls, v: str) -> str:
        if v not in VOICES:
            raise ValueError(f"Unknown voice '{v}'")
        return v

    @field_validator("caption_style")
    @classmethod
    def _style(cls, v: str) -> str:
        return resolve_style_id(v)

    @model_validator(mode="after")
    def _uploads(self):
        if self.background == "uploads" and not self.clip_paths:
            raise ValueError("The 'uploads' background needs at least one clip.")
        return self


@dataclass
class Deps:
    scripts: Callable[[str, int, str], list[ReelScript]]
    synthesize: Callable[[str, str, Path, str], object]
    transcribe: Callable[[Path, Path, str], list[Word]]
    duration: Callable[[Path], float]
    render: Callable[..., None]
    thumbnail: Callable[[Path, Path, float], None]
    stock: object | None = None  # PexelsClient-like: search(keyword) / download(clip, cache_dir)
    youtube: object | None = None  # YouTubeSource-like: search(query) / clip(video, start, length, cache_dir)
    commons: object | None = None  # CommonsSource-like: search(query) / download(photo, cache_dir)
    curate: Callable[..., tuple] | None = None  # (topic, beat texts, videos, photos) -> (videos, photos)


def output_name(index: int) -> str:
    return f"reel_{index + 1:02d}.mp4"


def pending_indices(job_dir: Path, count: int) -> list[int]:
    """Indices whose final mp4 does not exist yet (finished outputs are skipped on resume)."""
    return [i for i in range(count) if not (job_dir / output_name(i)).exists()]


def _write_json(path: Path, data: object) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def _read_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def load_or_generate_scripts(opts: ReelOptions, job_dir: Path, deps: Deps) -> list[ReelScript]:
    cache = job_dir / "scripts.json"
    data = _read_json(cache, {})
    if data.get("topic") == opts.topic and data.get("language") == opts.language:
        cached = [ReelScript(**s) for s in data.get("scripts", [])]
        if len(cached) >= opts.count:
            return cached[: opts.count]
    scripts = deps.scripts(opts.topic, opts.count, opts.language)
    _write_json(cache, {"topic": opts.topic, "language": opts.language,
                        "scripts": [s.model_dump() for s in scripts]})  # fmt: skip
    return scripts


class _Backgrounds:
    """Picks background shots; keeps the per-batch 'never reuse a stock clip' bookkeeping."""

    def __init__(self, opts: ReelOptions, deps: Deps, job_dir: Path, cache_dir: Path) -> None:
        self.opts, self.deps, self.cache_dir = opts, deps, cache_dir
        self.ledger_path = job_dir / "used_clips.json"
        ledger = _read_json(self.ledger_path, {})
        # clips of reels that are already rendered stay reserved; pending reels pick again
        self.ledger = {k: v for k, v in ledger.items() if (job_dir / k).exists()}
        self.candidates: dict[str, list[StockClip]] = {}
        self.videos: dict[str, list] = {}
        self.photos: dict[str, list] = {}
        self.rotation = 0

    def pick(
        self, name: str, shots, keywords: list[str], duration: float,
        queries: list[tuple[str, str]] | None = None, texts: list[str] | None = None,
    ) -> tuple[list[ShotSource], list[str]]:
        bg = self.opts.background
        if bg in ("solid", "gradient"):
            return [ShotSource(duration=duration, lavfi=background_lavfi(bg, duration))], []
        if bg == "uploads":
            clips = self.opts.clip_paths
            out = [ShotSource(duration=s.duration, path=clips[(self.rotation + k) % len(clips)]) for k, s in enumerate(shots)]
            self.rotation += len(shots)
            return out, []
        if bg == "web":
            return self._web(name, shots, keywords, queries or [], texts or [])
        return self._stock(name, shots, keywords)

    def _used_elsewhere(self, name: str) -> set[str]:
        return {cid for reel, ids in self.ledger.items() if reel != name for cid in ids}

    def _web(self, name: str, shots, keywords: list[str], queries: list[tuple[str, str]], texts: list[str]):
        """Per beat: one YouTube section (curated, at a most-replayed moment); photos, Pexels, gradient fill in."""
        used = self._used_elsewhere(name)
        mine: list[str] = []
        out: list[ShotSource | None] = [None] * len(shots)
        credits: list[str] = []

        def credit(url: str) -> None:
            if url and url not in credits:
                credits.append(url)

        groups = [(seg, list(g)) for seg, g in itertools.groupby(range(len(shots)), key=lambda k: shots[k].segment)]
        query = [queries[min(seg, len(queries) - 1)] if queries else ("", "") for seg, _ in groups]
        self._prefetch(query)
        videos = [list(self.videos.get(vq, [])) for vq, _ in query]
        photos = [[p for p in self.photos.get(pq, []) if p.id not in used] for _, pq in query]
        if self.deps.curate is not None:
            seg_texts = [texts[min(seg, len(texts) - 1)] if texts else "" for seg, _ in groups]
            videos, photos = self.deps.curate(self.opts.topic, seg_texts, videos, photos)

        lengths = [round(sum(shots[k].duration for k in idxs) + 0.5, 1) for _, idxs in groups]
        lock = threading.Lock()
        with ThreadPoolExecutor(WEB_WORKERS) as pool:
            sections = list(pool.map(lambda g: self._section(videos[g], lengths[g], used, lock), range(len(groups))))

        for g, (seg, idxs) in enumerate(groups):
            if sections[g] is not None:
                clip, key, video, start = sections[g]
                mine.append(key)
                credit(clip.credit)
                avail = max(0.1, min(lengths[g], video.duration - start))  # short clips loop over themselves
                offset = 0.0
                for k in idxs:
                    out[k] = ShotSource(duration=shots[k].duration, path=str(clip.path), start=round(offset % avail, 3),
                                        fit="blur" if clip.landscape else "cover")  # fmt: skip
                    offset += shots[k].duration
                continue
            for k in idxs:
                out[k] = self._photo_shot(photos[g], shots[k], used, mine, credit) or self._stock_shot(
                    keywords[min(seg, len(keywords) - 1)], shots[k], used, mine, credit
                )
        self.ledger[name] = mine
        _write_json(self.ledger_path, self.ledger)
        return out, credits

    def _prefetch(self, queries: list[tuple[str, str]]) -> None:
        """Run every missing YouTube and Commons search of a reel in parallel (results are cached)."""
        yt, commons = self.deps.youtube, self.deps.commons
        with ThreadPoolExecutor(WEB_WORKERS) as pool:
            vids = {q: pool.submit(yt.search, q) for q in {vq for vq, _ in queries} if q and yt and q not in self.videos}
            pics = {q: pool.submit(commons.search, q)
                    for q in {pq for _, pq in queries} if q and commons and q not in self.photos}  # fmt: skip
        self.videos.update({q: f.result() for q, f in vids.items()})
        self.photos.update({q: f.result() for q, f in pics.items()})

    def _section(self, candidates: list, length: float, used: set[str], lock: threading.Lock):
        """Download one unused ``length``-second section of the best candidate; ``None`` when none works."""
        if self.deps.youtube is None:
            return None
        for video in candidates[:3]:
            for start in self.deps.youtube.moments(video, length):
                key = f"yt-{video.id}@{start:g}"
                with lock:
                    if key in used:
                        continue
                    used.add(key)
                clip = self.deps.youtube.clip(video, start, length, self.cache_dir)
                if clip is None:
                    break  # this video does not download: try the next one
                return clip, key, video, start
        return None

    def _photo_shot(self, photos: list, shot, used: set[str], mine: list[str], credit) -> ShotSource | None:
        if self.deps.commons is None:
            return None
        for p in photos:
            if p.id in used:
                continue
            used.add(p.id)
            path = self.deps.commons.download(p, self.cache_dir)
            if path is None:
                continue
            mine.append(p.id)
            credit(p.page_url)
            return ShotSource(duration=shot.duration, path=str(path), still=True, fit="pan")
        return None

    def _stock_shot(self, keyword: str, shot, used: set[str], mine: list[str], credit) -> ShotSource:
        from .stock import match_clips

        clip = None
        if self.deps.stock is not None:
            if keyword not in self.candidates:
                try:
                    self.candidates[keyword] = self.deps.stock.search(keyword)
                except (OSError, ValueError):
                    self.candidates[keyword] = []
            clip = match_clips([keyword], self.candidates, used)[0]
        if clip is None:
            return ShotSource(duration=shot.duration, lavfi=background_lavfi("gradient", shot.duration))
        mine.append(clip.id)
        credit(clip.page_url)
        return ShotSource(duration=shot.duration, path=str(self.deps.stock.download(clip, self.cache_dir)))

    def _stock(self, name: str, shots, keywords: list[str]) -> tuple[list[ShotSource], list[str]]:
        from .stock import match_clips

        kws = [keywords[min(s.segment, len(keywords) - 1)] for s in shots]
        for kw in dict.fromkeys(kws):
            if kw not in self.candidates:
                self.candidates[kw] = self.deps.stock.search(kw)
        used = {cid for ids in self.ledger.values() for cid in ids}
        picks = match_clips(kws, self.candidates, used)
        out, credits = [], []
        for shot, clip in zip(shots, picks, strict=True):
            if clip is None:  # pool exhausted: honest generated fallback for this shot
                out.append(ShotSource(duration=shot.duration, lavfi=background_lavfi("gradient", shot.duration)))
                continue
            path = self.deps.stock.download(clip, self.cache_dir)
            out.append(ShotSource(duration=shot.duration, path=str(path)))
            if clip.page_url and clip.page_url not in credits:
                credits.append(clip.page_url)
        self.ledger[name] = [c.id for c in picks if c is not None]
        _write_json(self.ledger_path, self.ledger)
        return out, credits


def run_batch(opts: ReelOptions, job_dir: Path, cache_dir: Path, deps: Deps, report: Report) -> list[dict]:
    """Produce ``opts.count`` reels in ``job_dir``; finished reels are skipped. Returns their metadata."""
    if opts.background == "stock" and deps.stock is None:
        raise RuntimeError(STOCK_MISSING)
    job_dir.mkdir(parents=True, exist_ok=True)
    report("script", 0.0, "Writing scripts")
    scripts = load_or_generate_scripts(opts, job_dir, deps)
    report("script", 1.0, f"{len(scripts)} script(s) ready")

    backgrounds = _Backgrounds(opts, deps, job_dir, cache_dir)
    music = Path(opts.music_path) if opts.music_path else None
    results: list[dict] = []
    n = opts.count
    for i, script in enumerate(scripts):
        out = job_dir / output_name(i)
        meta_path = out.with_suffix(".json")
        if out.exists() and meta_path.exists():
            results.append(_read_json(meta_path, {}))
            continue

        def step(fraction: float, message: str, i=i) -> None:
            report("reels", (i + fraction) / n, f"Reel {i + 1}/{n}: {message}")

        work = job_dir / "work" / out.stem
        work.mkdir(parents=True, exist_ok=True)
        voice = work / "voice.wav"
        step(0.0, "voice")
        if not voice.exists():
            deps.synthesize(spoken_text(script), opts.voice, voice, opts.language)
        step(0.25, "word timing")
        words = align_to_script(deps.transcribe(voice, work / "transcript.json", opts.language), spoken_text(script))
        duration = round(deps.duration(voice) + TAIL, 3)
        shots = plan_shots(segment_spans(spoken_parts(script), words, duration))

        step(0.4, "background footage")
        sources, credits = backgrounds.pick(
            out.name, shots, segment_keywords(script), duration, segment_queries(script), spoken_parts(script)
        )

        ass_path = None
        if opts.caption_style != NONE:
            ass = build_captions(words, opts.caption_style, WIDTH, HEIGHT, clip_start=0.0, clip_end=duration)
            if ass:
                ass_path = work / "captions.ass"
                ass_path.write_text(ass, encoding="utf-8")

        step(0.6, "rendering")
        tmp = work / out.name  # rendered aside, moved into place only when complete
        try:
            deps.render(voice, sources, tmp, duration, music=music, ass_path=ass_path)
        except BaseException:
            tmp.unlink(missing_ok=True)
            raise
        thumb = out.with_suffix(".jpg")
        meta = {
            "title": script.title, "score": 0, "hook": script.hook, "start": 0.0, "end": duration,
            "duration": duration, "video": out.name, "thumbnail": thumb.name,
            "background": opts.background, "credits": credits,
        }  # fmt: skip
        _write_json(meta_path, meta)
        os.replace(tmp, out)
        deps.thumbnail(out, thumb, min(1.0, duration / 2))
        results.append(meta)
        step(1.0, "done")
    return results


def real_deps(model: str, pexels_api_key: str | None) -> Deps:
    """Production dependencies (OpenAI, whisper, Pexels, YouTube, Wikimedia Commons, ffmpeg)."""
    from ..transcribe import segments_and_words, transcribe_video
    from ..web.media import make_thumbnail
    from .render import render_reel
    from .script import generate_scripts
    from .stock import PexelsClient
    from .tts import synthesize_wav, wav_duration
    from .curate import curate_footage
    from .webmedia import CommonsSource, YouTubeSource

    def transcribe(audio: Path, out_json: Path, language: str) -> list[Word]:
        return segments_and_words(transcribe_video(audio, out_json, language=language))[1]

    return Deps(
        scripts=lambda topic, count, language: generate_scripts(topic, count, language, model),
        synthesize=synthesize_wav, transcribe=transcribe, duration=wav_duration,
        render=render_reel, thumbnail=make_thumbnail,
        stock=PexelsClient(pexels_api_key) if pexels_api_key else None,
        youtube=YouTubeSource(), commons=CommonsSource(),
        curate=lambda topic, texts, videos, photos: curate_footage(topic, texts, videos, photos, model),
    )  # fmt: skip
