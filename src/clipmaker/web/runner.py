"""The real job runner: glue between the web job model and the pipeline."""

from __future__ import annotations

import os
from pathlib import Path

from ..clip_images import ImageInsert, ImageSlot, validate_slots
from ..download import download_video
from ..detection import probe_video
from ..editing import (
    WORDS_FILE,
    edited_words,
    load_words,
    max_clip_seconds,
    merge_word_edits,
    overrides_from_json,
    overrides_to_json,
    save_words,
    validate_range,
)
from ..options import JobOptions
from ..pipeline import prepare_transcript, render_clips, render_single_clip, select_clips
from ..selection import Clip
from ..transcribe import DEFAULT_WHISPER_MODEL, segments_and_words
from .media import clip_image_path, make_thumbnail


def find_upload_video(upload_dir: Path) -> Path | None:
    return next(iter(sorted(upload_dir.glob("source.*"))), None)


def resolve_source(job: dict, workdir: Path, options: JobOptions) -> tuple[Path, Path, float]:
    """(video file, its cache dir, source time of its first frame); downloads are cached."""
    source = job["source"]
    if source["type"] == "url":
        video_id, video, offset = download_video(source["url"], workdir, options.time_range)
        return video, workdir / video_id, offset
    video_dir = workdir / "uploads" / source["upload_id"]
    video = find_upload_video(video_dir)
    if video is None:
        raise RuntimeError("The uploaded video is no longer available; upload it again.")
    return video, video_dir, 0.0


def source_bounds(options: JobOptions, duration: float | None, offset: float) -> tuple[float, float] | None:
    """Source-time range clips may use: the processing window, else the whole video."""
    if options.time_range is not None:
        return options.time_range
    return (0.0, offset + duration) if duration else None


def run_job(job: dict, report, job_dir: Path, workdir: Path, thumbnail=make_thumbnail) -> list[dict]:
    options = JobOptions(**job["options"])
    source = job["source"]
    if source["type"] == "url":
        report("download", 0.0, "Downloading video")
    video, video_dir, offset = resolve_source(job, workdir, options)
    report("download", 1.0, "Video ready")

    report("transcribe", 0.0, "Loading the SRT" if options.srt_path else "Transcribing audio")
    data = prepare_transcript(video, video_dir, options, DEFAULT_WHISPER_MODEL, offset)
    segments, words = segments_and_words(data)
    duration = None if options.time_range else probe_video(video)[3]
    save_words(job_dir / WORDS_FILE, words, source_bounds(options, duration, offset))  # for the clip editor
    report("transcribe", 1.0, "Transcript ready")

    report("select", 0.0, "Selecting clips")
    clips = select_clips(
        segments, words, job_dir / "selection.json", options,
        source_duration=duration, source_title=source.get("title"),
    )
    if not clips:
        raise RuntimeError("No clips were selected for this video and these options.")
    report("select", 1.0, f"{len(clips)} clip(s) selected")

    outputs = render_clips(video, clips, words, job_dir, options, progress=report, source_offset=offset)
    results = []
    for clip, mp4 in zip(clips, outputs, strict=True):
        jpg = mp4.with_suffix(".jpg")
        duration = clip.end - clip.start
        thumbnail(mp4, jpg, min(1.0, duration / 2))
        results.append(
            {"title": clip.title, "score": clip.score, "hook": clip.hook, "start": clip.start,
             "end": clip.end, "duration": round(duration, 2), "video": mp4.name, "thumbnail": jpg.name}
        )  # fmt: skip
    return results


def run_clip_edit(
    job: dict, index: int, request: dict, report, job_dir: Path, workdir: Path,
    thumbnail=make_thumbnail, render=None,
) -> dict:  # fmt: skip
    """Re-render clip ``index`` (1-based) with a new range and caption words, reusing the cached
    source and transcript. The output is rendered under a temporary name and only replaces the
    original after success. Returns the fields to merge into the stored clip."""
    render = render or render_single_clip
    options = JobOptions(**job["options"])
    clip = job["clips"][index - 1]
    report(0.05, "Preparando el video")
    video, video_dir, offset = resolve_source(job, workdir, options)
    cached = load_words(job_dir / WORDS_FILE)
    if cached is None:  # jobs created before the editor existed
        report(0.15, "Cargando la transcripción")
        data = prepare_transcript(video, video_dir, options, DEFAULT_WHISPER_MODEL, offset)
        _, words = segments_and_words(data)
        bounds = source_bounds(options, None if options.time_range else probe_video(video)[3], offset)
        save_words(job_dir / WORDS_FILE, words, bounds)
    else:
        words, bounds = cached
    start, end = float(request["start"]), float(request["end"])
    original = clip.get("duration") or clip["end"] - clip["start"]
    validate_range(start, end, bounds, max_clip_seconds(options.clip_length, original))
    raw_slots = request.get("image_slots")
    inserts = []
    if raw_slots is not None:
        for slot in validate_slots([ImageSlot(**raw) for raw in raw_slots], start, end):
            if slot.image is None:
                continue
            path = clip_image_path(job_dir, index, slot.image)
            if path is None:
                raise ValueError("Una imagen de este clip ya no está disponible.")
            inserts.append(ImageInsert(path, slot.start, slot.end))
    overrides = merge_word_edits(
        words, overrides_from_json(clip.get("word_edits")), overrides_from_json(request.get("words")), start, end
    )
    target = Clip(start=start, end=end, title=clip["title"], hook=clip.get("hook", ""), score=clip.get("score", 50))
    final_mp4 = job_dir / clip["video"]
    tmp_mp4 = final_mp4.with_name(f"{final_mp4.stem}.editing.mp4")
    temps = [tmp_mp4, tmp_mp4.with_suffix(".jpg"), tmp_mp4.with_suffix(".ass")]
    try:
        report(0.3, "Renderizando el clip")
        render(video, target, edited_words(words, start, end, overrides), tmp_mp4, options,
               source_offset=offset, **({"image_inserts": inserts} if inserts else {}))
        report(0.9, "Generando la miniatura")
        thumbnail(tmp_mp4, temps[1], min(1.0, (end - start) / 2))
        if temps[2].exists():
            os.replace(temps[2], final_mp4.with_suffix(".ass"))
        else:  # captions turned off: drop the stale subtitle file
            final_mp4.with_suffix(".ass").unlink(missing_ok=True)
        os.replace(temps[1], job_dir / clip["thumbnail"])
        os.replace(tmp_mp4, final_mp4)  # last: the video is only replaced once everything succeeded
    finally:
        for path in temps:
            path.unlink(missing_ok=True)
    fields = {"start": start, "end": end, "duration": round(end - start, 2), "word_edits": overrides_to_json(overrides)}
    if raw_slots is not None:
        fields["image_slots"] = raw_slots
    return fields


def run_reel_job(job: dict, report, job_dir: Path, workdir: Path, deps_factory=None) -> list[dict]:
    """Reels batch job: resumable, so a retried job skips the reels that are already rendered."""
    from ..options import resolve_model_id
    from ..reels.batch import ReelOptions, real_deps, run_batch
    from ..reels.stock import pexels_key

    options = ReelOptions(**job["options"])
    deps = (deps_factory or real_deps)(resolve_model_id(options.model_tier), pexels_key())
    return run_batch(options, job_dir, workdir / "reels" / "stock", deps, report)
