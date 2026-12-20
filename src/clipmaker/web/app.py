"""FastAPI application: config, probing, uploads, jobs and media serving."""

from __future__ import annotations

import os
import re
import shutil
from collections.abc import Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from functools import partial
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from ..captions import FONTS_DIR, preset_catalog
from ..clip_images import ImageMention, ImageSlot, request_image_mentions, suggested_slots, trim_slots, validate_slots
from ..download import probe_url as real_probe_url
from ..editing import (
    MIN_CLIP_SECONDS,
    WORDS_FILE,
    EditError,
    clip_word_views,
    load_words,
    max_clip_seconds,
    merge_word_edits,
    overrides_from_json,
    overrides_to_json,
    validate_range,
)
from ..paths import default_output, default_settings_file, default_workdir
from ..options import ASPECT_RATIOS, CLIP_LENGTHS, GENRES, MODEL_DEFAULTS, JobOptions, resolve_model_id
from ..reels.batch import BACKGROUNDS, MAX_COUNT
from ..reels.script import TOPIC_MAX, TOPIC_MIN
from ..reels.stock import pexels_key
from ..reels.tts import DEFAULT_VOICE, VOICES
from ..render import slugify
from ..selection import LANGUAGE_NAMES
from ..sources import UnsupportedSource, ensure_supported
from . import keystore
from .errors import friendly_error
from .media import MAX_INSERT_BYTES, MEDIA_TYPES, clip_image_path, normalize_clip_image, safe_media_path
from .media import make_thumbnail as real_make_thumbnail
from .runner import find_upload_video, run_clip_edit, run_job, run_reel_job
from .schemas import ClipEditRequest, CreateJobRequest, CreateReelRequest, RequestError, build_options, build_reel_options
from .store import ID_RE, JobStore, new_id
from .worker import JobWorker

VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".webm", ".m4v", ".avi"}
MUSIC_EXTS = {".mp3", ".m4a", ".aac", ".wav", ".ogg"}
MB = 1024 * 1024
MAX_REEL_CLIP_BYTES = 300 * MB
MAX_MUSIC_BYTES = 50 * MB


def default_web_dist() -> Path | None:
    dist = Path(__file__).resolve().parents[3] / "web" / "dist"
    return dist if (dist / "index.html").exists() else None


@dataclass
class Settings:
    workdir: Path = field(default_factory=default_workdir)
    output_dir: Path = field(default_factory=default_output)
    web_dist: Path | None = field(default_factory=default_web_dist)
    settings_file: Path = field(default_factory=default_settings_file)

    @property
    def jobs_dir(self) -> Path:
        return self.output_dir / "jobs"

    @property
    def uploads_dir(self) -> Path:
        return self.workdir / "uploads"


def real_probe_file(path: Path) -> dict:
    from ..detection import probe_video

    w, h, _, duration = probe_video(path)
    return {"duration": duration, "width": w, "height": h}


@dataclass
class Services:
    """Everything with side effects, injectable so tests can use fakes."""

    probe_url: Callable[[str], dict] = real_probe_url
    probe_file: Callable[[Path], dict] = real_probe_file
    make_thumbnail: Callable[..., None] = real_make_thumbnail
    runner: Callable[[dict, Callable, Path], list[dict]] | None = None
    # clip_editor(job, clip index, edit request, report, job dir) -> fields merged into the clip
    clip_editor: Callable[[dict, int, dict, Callable, Path], dict] | None = None
    reels_runner: Callable[[dict, Callable, Path], list[dict]] | None = None
    has_api_key: Callable[[], bool] = lambda: bool(os.environ.get(keystore.ENV_VAR))  # noqa: E731
    has_pexels_key: Callable[[], bool] = lambda: pexels_key() is not None  # noqa: E731
    image_mentions: Callable[[list[dict], str], list[ImageMention]] = request_image_mentions


class ProbeRequest(BaseModel):
    url: str


class ApiKeyRequest(BaseModel):
    key: str


def _clip_views(job: dict) -> list[dict]:
    base = f"/api/jobs/{job['id']}/media/"
    out = []
    for i, c in enumerate(job.get("clips", []), start=1):
        version = c.get("version", 0)
        bust = f"v={version}" if version else ""  # edited clips keep their file name; bust the browser cache
        edit = {k: v for k, v in c["edit"].items() if k != "request"} if c.get("edit") else None
        out.append(
            {"index": i, "title": c["title"], "score": c.get("score", 0), "hook": c.get("hook", ""),
             "start": c.get("start", 0), "end": c.get("end", 0), "duration": c.get("duration", 0),
             "video_url": base + c["video"] + (f"?{bust}" if bust else ""),
             "thumbnail_url": base + c["thumbnail"] + (f"?{bust}" if bust else ""),
             "download_url": base + c["video"] + "?download=1" + (f"&{bust}" if bust else ""),
             "version": version, "edit": edit}
        )  # fmt: skip
        if "credits" in c:  # reels: Pexels attribution links
            out[-1]["credits"] = c["credits"]
        if "image_slots" in c:
            out[-1]["image_slots"] = c["image_slots"]
    return out


def _public(job: dict, detail: bool) -> dict:
    view = {k: v for k, v in job.items() if k not in ("seq", "clips")}
    clips = _clip_views(job)
    view["clip_count"] = len(clips)
    view["cover"] = clips[0]["thumbnail_url"] if clips else None
    if detail:
        view["clips"] = clips
    return view


def create_app(settings: Settings | None = None, services: Services | None = None) -> FastAPI:
    settings = settings or Settings()
    services = services or Services()
    keystore.apply_saved_key(settings.settings_file)
    store = JobStore(settings.jobs_dir)
    settings.uploads_dir.mkdir(parents=True, exist_ok=True)

    runner = services.runner or partial(run_job, workdir=settings.workdir)
    reels_runner = services.reels_runner or partial(run_reel_job, workdir=settings.workdir)

    def call_runner(job: dict, report: Callable) -> list[dict]:
        run = reels_runner if job.get("kind") == "reels" else runner
        return run(job, report, store.job_dir(job["id"]))

    def call_clip_editor(job: dict, index: int, request: dict, report: Callable) -> dict:
        editor = services.clip_editor or partial(run_clip_edit, workdir=settings.workdir)
        return editor(job, index, request, report, store.job_dir(job["id"]))

    worker = JobWorker(store, call_runner, call_clip_editor)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        yield
        worker.stop()

    app = FastAPI(title="clipmaker", lifespan=lifespan)
    app.state.store, app.state.worker, app.state.services = store, worker, services
    worker.start()

    fonts = {p["font_file"] for p in preset_catalog() if p["font_file"]}

    def upload_dir(upload_id: str) -> Path:
        if not ID_RE.match(upload_id):
            raise HTTPException(404, "Unknown upload")
        return settings.uploads_dir / upload_id

    def resolve_srt(upload_id: str) -> Path | None:
        if not ID_RE.match(upload_id):
            return None
        path = settings.uploads_dir / upload_id / "subs.srt"
        return path if path.is_file() else None

    def save_upload(file: UploadFile, target: Path) -> None:
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("wb") as fh:
            shutil.copyfileobj(file.file, fh)

    def save_limited_upload(file: UploadFile, target: Path, limit: int) -> None:
        """Stream to disk, aborting (and cleaning up) once ``limit`` bytes are exceeded."""
        target.parent.mkdir(parents=True, exist_ok=True)
        written = 0
        with target.open("wb") as fh:
            while chunk := file.file.read(MB):
                written += len(chunk)
                if written > limit:
                    break
                fh.write(chunk)
        if written > limit:
            shutil.rmtree(target.parent, ignore_errors=True)
            raise HTTPException(413, f"The file is too large (max {limit // MB} MB).")

    def resolve_upload(upload_id: str, stem: str) -> Path | None:
        if not ID_RE.match(upload_id or ""):
            return None
        return next(iter(sorted((settings.uploads_dir / upload_id).glob(f"{stem}.*"))), None)

    def key_status() -> dict:
        present = bool(services.has_api_key())
        hint = keystore.mask_key(os.environ.get(keystore.ENV_VAR)) if present else ""
        return {"openai_key_present": present, "openai_key_hint": hint}

    # -- config ---------------------------------------------------------------------
    @app.get("/api/config")
    def config() -> dict:
        presets = [
            {**p, "font_url": f"/api/fonts/{p['font_file']}" if p["font_file"] else ""} for p in preset_catalog()
        ]
        languages = [{"code": "auto", "name": "Auto"}] + [
            {"code": code, "name": name} for code, name in LANGUAGE_NAMES.items()
        ]
        return {
            **key_status(),
            "models": {tier: resolve_model_id(tier) for tier in MODEL_DEFAULTS},
            "caption_presets": presets,
            "genres": list(GENRES),
            "clip_lengths": list(CLIP_LENGTHS),
            "aspect_ratios": list(ASPECT_RATIOS),
            "languages": languages,
        }

    @app.put("/api/settings/openai-key")
    def save_openai_key(req: ApiKeyRequest) -> dict:
        try:
            key = keystore.validate_key(req.key)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        keystore.write_saved_key(settings.settings_file, key)
        os.environ[keystore.ENV_VAR] = key
        return key_status()

    @app.delete("/api/settings/openai-key")
    def delete_openai_key() -> dict:
        keystore.clear_saved_key(settings.settings_file)
        os.environ.pop(keystore.ENV_VAR, None)
        return key_status()

    @app.get("/api/fonts/{name}")
    def font(name: str) -> FileResponse:
        if name not in fonts or not (FONTS_DIR / name).is_file():
            raise HTTPException(404, "Unknown font")
        return FileResponse(FONTS_DIR / name, media_type="font/ttf", headers={"Cache-Control": "public, max-age=86400"})

    # -- sources ----------------------------------------------------------------------
    @app.post("/api/probe")
    def probe(req: ProbeRequest) -> dict:
        try:
            url = req.url.strip()
            ensure_supported(url)
            return services.probe_url(url)
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(400, str(exc) or "Could not read that URL") from exc

    @app.post("/api/uploads/video")
    def upload_video(file: UploadFile = File(...)) -> dict:
        ext = Path(file.filename or "").suffix.lower()
        if ext not in VIDEO_EXTS:
            raise HTTPException(400, f"Unsupported video type. Allowed: {', '.join(sorted(VIDEO_EXTS))}")
        uid = new_id()
        target = settings.uploads_dir / uid / f"source{ext}"
        save_upload(file, target)
        try:
            meta = services.probe_file(target)
            services.make_thumbnail(target, target.parent / "thumb.jpg", min(1.0, (meta["duration"] or 0) / 2))
        except Exception as exc:  # noqa: BLE001
            shutil.rmtree(target.parent, ignore_errors=True)
            raise HTTPException(400, f"Could not read this video: {exc}") from exc
        return {
            "id": uid, "title": file.filename, "duration": meta["duration"],
            "thumbnail": f"/api/uploads/{uid}/thumbnail",
        }  # fmt: skip

    @app.post("/api/uploads/srt")
    def upload_srt(file: UploadFile = File(...)) -> dict:
        if Path(file.filename or "").suffix.lower() != ".srt":
            raise HTTPException(400, "The subtitle file must be an .srt")
        uid = new_id()
        save_upload(file, settings.uploads_dir / uid / "subs.srt")
        return {"id": uid, "filename": file.filename}

    @app.get("/api/uploads/{upload_id}/thumbnail")
    def upload_thumbnail(upload_id: str) -> FileResponse:
        path = upload_dir(upload_id) / "thumb.jpg"
        if not path.is_file():
            raise HTTPException(404, "No thumbnail")
        return FileResponse(path, media_type="image/jpeg")

    # -- reels ------------------------------------------------------------------------
    @app.get("/api/reels/config")
    def reels_config() -> dict:
        return {
            "openai_key_present": bool(services.has_api_key()),
            "pexels_key_present": bool(services.has_pexels_key()),
            "voices": list(VOICES), "default_voice": DEFAULT_VOICE, "backgrounds": list(BACKGROUNDS),
            "max_count": MAX_COUNT, "topic_min": TOPIC_MIN, "topic_max": TOPIC_MAX,
            "clip_exts": sorted(VIDEO_EXTS), "music_exts": sorted(MUSIC_EXTS),
            "max_clip_mb": MAX_REEL_CLIP_BYTES // MB, "max_music_mb": MAX_MUSIC_BYTES // MB,
        }  # fmt: skip

    @app.post("/api/reels/uploads/clip")
    def upload_reel_clip(file: UploadFile = File(...)) -> dict:
        ext = Path(file.filename or "").suffix.lower()
        if ext not in VIDEO_EXTS:
            raise HTTPException(400, f"Unsupported video type. Allowed: {', '.join(sorted(VIDEO_EXTS))}")
        uid = new_id()
        target = settings.uploads_dir / uid / f"clip{ext}"
        save_limited_upload(file, target, MAX_REEL_CLIP_BYTES)
        try:
            meta = services.probe_file(target)
        except Exception as exc:  # noqa: BLE001
            shutil.rmtree(target.parent, ignore_errors=True)
            raise HTTPException(400, f"Could not read this video: {exc}") from exc
        return {"id": uid, "filename": file.filename, "duration": meta["duration"]}

    @app.post("/api/reels/uploads/music")
    def upload_reel_music(file: UploadFile = File(...)) -> dict:
        ext = Path(file.filename or "").suffix.lower()
        if ext not in MUSIC_EXTS:
            raise HTTPException(400, f"Unsupported audio type. Allowed: {', '.join(sorted(MUSIC_EXTS))}")
        uid = new_id()
        save_limited_upload(file, settings.uploads_dir / uid / f"music{ext}", MAX_MUSIC_BYTES)
        return {"id": uid, "filename": file.filename}

    @app.post("/api/reels")
    def create_reels(req: CreateReelRequest) -> dict:
        try:
            options = build_reel_options(
                req, services.has_api_key(), services.has_pexels_key(),
                lambda uid: resolve_upload(uid, "clip"), lambda uid: resolve_upload(uid, "music"),
            )  # fmt: skip
        except RequestError as exc:
            raise HTTPException(422, str(exc)) from exc
        source = {"type": "reels", "title": options.topic, "thumbnail": None, "duration": None}
        job = store.create(source, options.model_dump(mode="json"), kind="reels")
        worker.submit(job["id"])
        return _public(job, detail=True)

    @app.get("/api/reels")
    def list_reels() -> list[dict]:
        return [_public(j, detail=False) for j in store.list() if j.get("kind") == "reels"]

    # -- jobs -------------------------------------------------------------------------
    @app.post("/api/jobs")
    def create_job(req: CreateJobRequest) -> dict:
        src = req.source
        if src.type == "upload":
            udir = upload_dir(src.upload_id or "")
            if not udir.is_dir() or find_upload_video(udir) is None:
                raise HTTPException(400, "The uploaded video was not found; upload it again.")
            source = {"type": "upload", "upload_id": src.upload_id, "title": src.title,
                      "duration": src.duration, "thumbnail": f"/api/uploads/{src.upload_id}/thumbnail"}  # fmt: skip
        else:
            url = (src.url or "").strip()
            try:
                ensure_supported(url)
            except UnsupportedSource as exc:
                raise HTTPException(422, str(exc)) from exc
            source = {"type": "url", "url": url, "title": src.title, "duration": src.duration,
                      "thumbnail": src.thumbnail, "platform": src.platform, "uploader": src.uploader}  # fmt: skip
        try:
            options = build_options(req, services.has_api_key(), resolve_srt)
        except RequestError as exc:
            raise HTTPException(422, str(exc)) from exc
        job = store.create(source, options.model_dump(mode="json"), src.type == "url", options.srt_path is None)
        worker.submit(job["id"])
        return _public(job, detail=True)

    def get_job(job_id: str) -> dict:
        job = store.get(job_id) if ID_RE.match(job_id) else None
        if job is None:
            raise HTTPException(404, "Unknown job")
        return job

    @app.get("/api/jobs")
    def list_jobs() -> list[dict]:
        # the clips section only lists clip jobs; reel batches are listed by /api/reels
        return [_public(j, detail=False) for j in store.list() if j.get("kind", "clips") == "clips"]

    @app.get("/api/jobs/{job_id}")
    def job_status(job_id: str) -> dict:
        return _public(get_job(job_id), detail=True)

    @app.post("/api/jobs/{job_id}/retry")
    def retry_job(job_id: str) -> dict:
        job = get_job(job_id)
        if job["status"] != "failed" or not store.retry(job_id):
            raise HTTPException(409, "Only failed jobs can be retried")
        worker.submit(job_id)
        return _public(store.get(job_id), detail=True)

    # -- clip editor --------------------------------------------------------------------
    def get_clip(job: dict, index: int) -> dict:
        if not 1 <= index <= len(job.get("clips", [])):
            raise HTTPException(404, "Ese clip no existe en este trabajo.")
        return job["clips"][index - 1]

    def edit_context(job: dict, clip: dict):
        """(words, source bounds, max clip seconds, words cached?) for validating an edit."""
        options = JobOptions(**job["options"])
        cached = load_words(store.job_dir(job["id"]) / WORDS_FILE)
        if cached is not None:
            words, bounds = cached
        else:  # job created before the editor: bounds from what the job knows, words come later
            duration = job["source"].get("duration")
            words, bounds = [], options.time_range or ((0.0, float(duration)) if duration else None)
        original = clip.get("duration") or clip.get("end", 0) - clip.get("start", 0)
        return words, bounds, max_clip_seconds(options.clip_length, original), cached is not None

    @app.get("/api/jobs/{job_id}/clips/{index}/words")
    def clip_words(job_id: str, index: int, start: float | None = None, end: float | None = None) -> dict:
        job = get_job(job_id)
        clip = get_clip(job, index)
        words, bounds, max_seconds, available = edit_context(job, clip)
        lo = clip["start"] if start is None else start
        hi = clip["end"] if end is None else end
        hi = min(hi, lo + max_seconds)  # never return more than one clip worth of words
        overrides = overrides_from_json(clip.get("word_edits"))
        return {
            "available": available, "bounds": list(bounds) if bounds else None,
            "min_duration": MIN_CLIP_SECONDS, "max_duration": max_seconds,
            "words": clip_word_views(words, lo, hi, overrides) if hi > lo else [],
        }  # fmt: skip

    @app.post("/api/jobs/{job_id}/clips/{index}/edit")
    def edit_clip(job_id: str, index: int, req: ClipEditRequest) -> dict:
        job = get_job(job_id)
        if job["status"] != "done":
            raise HTTPException(409, "Solo se pueden editar clips de trabajos terminados.")
        clip = get_clip(job, index)
        if (clip.get("edit") or {}).get("status") in ("queued", "running"):
            raise HTTPException(409, "Este clip ya se está editando; espera a que termine.")
        words, bounds, max_seconds, available = edit_context(job, clip)
        submitted = req.overrides()
        slots = req.image_slots
        try:
            validate_range(req.start, req.end, bounds, max_seconds)
            if submitted and not available:
                raise EditError("Los subtítulos de este clip aún no se pueden editar: guarda primero el recorte.")
            merge_word_edits(words, overrides_from_json(clip.get("word_edits")), submitted, req.start, req.end)
            if slots is None and "image_slots" in clip:
                slots = trim_slots([ImageSlot(**slot) for slot in clip["image_slots"]], req.start, req.end)
            if slots is not None:
                slots = validate_slots(slots, req.start, req.end)
                job_dir = store.job_dir(job["id"])
                if any(slot.image is not None and clip_image_path(job_dir, index, slot.image) is None for slot in slots):
                    raise EditError("Una imagen no pertenece a este clip o ya no está disponible.")
        except EditError as exc:
            raise HTTPException(422, str(exc)) from exc
        request = {"start": req.start, "end": req.end, "words": overrides_to_json(submitted)}
        if slots is not None:
            request["image_slots"] = [slot.model_dump() for slot in slots]
        if not store.begin_clip_edit(job["id"], index, request):
            raise HTTPException(409, "Este clip ya se está editando; espera a que termine.")
        worker.submit_clip_edit(job["id"], index)
        return _public(store.get(job["id"]), detail=True)

    def image_edit_context(job_id: str, index: int) -> tuple[dict, dict]:
        job = get_job(job_id)
        if job["status"] != "done" or job.get("kind", "clips") != "clips":
            raise HTTPException(409, "Solo se pueden agregar imágenes a clips terminados.")
        return job, get_clip(job, index)

    @app.post("/api/jobs/{job_id}/clips/{index}/images")
    def upload_clip_image(job_id: str, index: int, file: UploadFile = File(...)) -> dict:
        image_edit_context(job_id, index)
        data = file.file.read(MAX_INSERT_BYTES + 1)
        if len(data) > MAX_INSERT_BYTES:
            raise HTTPException(413, "El archivo supera los 8 MB.")
        try:
            jpeg = normalize_clip_image(data)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        name = f"insert-{index}-{new_id()}.jpg"
        with (store.job_dir(job_id) / name).open("xb") as fh:
            fh.write(jpeg)
        return {"image": name}

    @app.post("/api/jobs/{job_id}/clips/{index}/image-suggestions")
    def clip_image_suggestions(job_id: str, index: int, req: ClipEditRequest) -> list[ImageSlot]:
        job, clip = image_edit_context(job_id, index)
        if not services.has_api_key():
            raise HTTPException(409, "Configura OpenAI para sugerir imágenes o agrega un espacio manualmente.")
        words, bounds, max_seconds, available = edit_context(job, clip)
        try:
            validate_range(req.start, req.end, bounds, max_seconds)
            if not available:
                raise EditError("Guarda primero el recorte para cargar su transcripción.")
            overrides = merge_word_edits(
                words, overrides_from_json(clip.get("word_edits")), req.overrides(), req.start, req.end,
            )
        except EditError as exc:
            raise HTTPException(422, str(exc)) from exc
        view = [word for word in clip_word_views(words, req.start, req.end, overrides) if word["text"].strip()][:2000]
        if not view:
            return []
        try:
            model = resolve_model_id(JobOptions(**job["options"]).selector_model_tier)
            mentions = services.image_mentions(view, model)
        except Exception as exc:
            raise HTTPException(502, friendly_error(exc) or "No se pudieron sugerir imágenes. Inténtalo de nuevo.") from exc
        return suggested_slots(mentions, view, req.start, req.end)

    @app.get("/api/jobs/{job_id}/clips")
    def job_clips(job_id: str) -> list[dict]:
        return _clip_views(get_job(job_id))

    @app.get("/api/jobs/{job_id}/media/{name}")
    def job_media(job_id: str, name: str, download: bool = Query(False)) -> FileResponse:
        job = get_job(job_id)
        path = safe_media_path(store.job_dir(job["id"]), name)
        if path is None:
            raise HTTPException(404, "Not found")
        media_type = MEDIA_TYPES[path.suffix.lower()]
        if download:
            title = next((c["title"] for c in job["clips"] if c["video"] == name), path.stem)
            return FileResponse(path, media_type=media_type, filename=f"{slugify(title)}{path.suffix}")
        return FileResponse(path, media_type=media_type)

    # -- frontend (built with `npm run build` in web/) ---------------------------------
    dist = settings.web_dist
    if dist is not None and (dist / "index.html").exists():
        if (dist / "assets").is_dir():
            app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

        @app.get("/{path:path}", include_in_schema=False)
        def spa(path: str) -> FileResponse:
            if path.startswith("api/"):
                raise HTTPException(404, "Not found")
            candidate = (dist / path).resolve()
            if path and candidate.is_file() and dist.resolve() in candidate.parents:
                return FileResponse(candidate)
            return FileResponse(dist / "index.html")

    return app
