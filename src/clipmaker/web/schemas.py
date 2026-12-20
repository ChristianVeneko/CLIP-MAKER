"""Request models and the request -> JobOptions mapping."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, ValidationError, model_validator

from ..clip_images import MAX_IMAGE_SLOTS, ImageSlot
from ..moments import extract_ranges
from ..options import CLIP_LENGTH_RANGES, AspectRatio, ClipLength, Genre, JobOptions, Layout, ModelTier
from ..selection import fits_single_clip


class RequestError(ValueError):
    """A request that cannot be turned into a valid job (readable message)."""


class Source(BaseModel):
    type: Literal["url", "upload"]
    url: str | None = None
    upload_id: str | None = None
    title: str | None = None
    thumbnail: str | None = None
    duration: float | None = None
    platform: str | None = None
    uploader: str | None = None

    @model_validator(mode="after")
    def _check(self):
        if self.type == "url" and not (self.url or "").strip():
            raise ValueError("url is required for a url source")
        if self.type == "upload" and not self.upload_id:
            raise ValueError("upload_id is required for an upload source")
        return self


class CreateJobRequest(BaseModel):
    source: Source
    model_tier: ModelTier = "powerful"
    genre: Genre = "podcast"
    clip_length: ClipLength = "auto"
    max_clips: int = Field(default=5)
    auto_zoom: bool = False
    clip_effects: Literal["off", "podcast", "podcast-bold"] = "off"
    specific_moments: str = ""
    time_range: tuple[float, float] | None = None
    aspect_ratio: AspectRatio = "9:16"
    layout: Layout = "auto"
    language: str = "auto"
    srt_upload_id: str | None = None
    caption_style: str = "mozi"


class ClipWordEdit(BaseModel):
    i: int  # index in the job's word list (see editing.WORDS_FILE)
    text: str = Field(max_length=500)  # the real limit (editing.MAX_WORD_CHARS) is checked with a Spanish message


class ClipEditRequest(BaseModel):
    start: float
    end: float
    words: list[ClipWordEdit] = Field(default_factory=list, max_length=5000)
    image_slots: list[ImageSlot] | None = Field(default=None, max_length=MAX_IMAGE_SLOTS)

    def overrides(self) -> dict[int, str]:
        """Submitted word texts by index (the last one wins for duplicates)."""
        return {w.i: w.text for w in self.words}


NO_KEY_MESSAGE = (
    "Automatic clip selection needs OPENAI_API_KEY. Without it, write explicit ranges "
    "such as 10:30-11:15 in the specific moments field."
)


def build_options(
    req: CreateJobRequest,
    has_api_key: bool,
    resolve_srt: Callable[[str], Path | None] | None = None,
) -> JobOptions:
    srt_path: str | None = None
    if req.srt_upload_id:
        found = resolve_srt(req.srt_upload_id) if resolve_srt else None
        if found is None:
            raise RequestError("The uploaded SRT file was not found; upload it again.")
        srt_path = str(found)
    short = (
        req.time_range is None and req.source.duration is not None
        and fits_single_clip(req.source.duration, CLIP_LENGTH_RANGES[req.clip_length][1])
    )  # a short source becomes one whole clip without OpenAI
    if not has_api_key and not short and not extract_ranges(req.specific_moments)[0]:
        raise RequestError(NO_KEY_MESSAGE)
    try:
        return JobOptions(
            selector_model_tier=req.model_tier, genre=req.genre, clip_length=req.clip_length,
            max_clips=req.max_clips, auto_zoom=req.auto_zoom, clip_effects=req.clip_effects, specific_moments=req.specific_moments,
            time_range=req.time_range, aspect_ratio=req.aspect_ratio, layout=req.layout, language=req.language,
            srt_path=srt_path, caption_style=req.caption_style,
        )  # fmt: skip
    except ValidationError as exc:
        msgs = "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors())
        raise RequestError(msgs) from exc


# -- reels ---------------------------------------------------------------------------------
MAX_REEL_CLIPS = 20
REEL_NO_OPENAI = "Reels need OPENAI_API_KEY for the script and the voice. Configure it in Settings."


class CreateReelRequest(BaseModel):
    topic: str = Field(max_length=500)
    count: int = 3
    language: str = "es"
    voice: str = "coral"
    caption_style: str = "mozi"
    model_tier: ModelTier = "powerful"
    background: Literal["web", "stock", "uploads", "solid", "gradient"] = "gradient"
    clip_upload_ids: list[str] = Field(default_factory=list, max_length=MAX_REEL_CLIPS)
    music_upload_id: str | None = None


def build_reel_options(
    req: CreateReelRequest,
    has_api_key: bool,
    has_pexels_key: bool,
    resolve_clip: Callable[[str], Path | None],
    resolve_music: Callable[[str], Path | None],
):
    from ..reels.batch import STOCK_MISSING, ReelOptions

    if not has_api_key:
        raise RequestError(REEL_NO_OPENAI)
    if req.background == "stock" and not has_pexels_key:
        raise RequestError(STOCK_MISSING)
    clip_paths: list[str] = []
    if req.background == "uploads":
        for uid in req.clip_upload_ids:
            found = resolve_clip(uid)
            if found is None:
                raise RequestError("An uploaded clip was not found; upload it again.")
            clip_paths.append(str(found))
    music_path = None
    if req.music_upload_id:
        found = resolve_music(req.music_upload_id)
        if found is None:
            raise RequestError("The uploaded music was not found; upload it again.")
        music_path = str(found)
    try:
        return ReelOptions(
            topic=req.topic, count=req.count, language=req.language, voice=req.voice,
            caption_style=req.caption_style, model_tier=req.model_tier, background=req.background,
            clip_paths=clip_paths, music_path=music_path,
        )  # fmt: skip
    except ValidationError as exc:
        msgs = "; ".join(f"{'.'.join(map(str, e['loc'])) or 'request'}: {e['msg']}" for e in exc.errors())
        raise RequestError(msgs) from exc
