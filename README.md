# clipmaker

Turn a long YouTube, Twitch or Kick video into short Spanish clips with eye-catching burned-in subtitles
(Opus Clip style): download, transcribe (mlx-whisper), pick viral moments (OpenAI), crop with
face tracking, and burn karaoke-style word-highlighted subtitles.

## Setup

Requires macOS on Apple Silicon, [uv](https://docs.astral.sh/uv/), Node.js 20+ (for the web UI) and
`ffmpeg` on `PATH` (`brew install ffmpeg`). Python 3.12 is pinned via `.python-version`.

```bash
scripts/install.sh            # uv sync --all-groups + npm ci in web/
cp .env.example .env          # optional: API keys and paths (see below)
scripts/run.sh                # builds the UI if needed, serves UI + API on http://127.0.0.1:8000
```

Or double-click `Clip Maker.command` in Finder (builds the UI on first run and opens the browser).

| Script | What it does |
|--------|--------------|
| `scripts/install.sh` | Install backend and frontend dependencies |
| `scripts/dev.sh` | API on :8000 plus the Vite dev server with hot reload on :5173 (Ctrl+C stops both) |
| `scripts/test.sh` | `pytest` (extra args passed through) + `vitest` + `tsc --noEmit` |
| `scripts/build.sh` | Build the web UI into `web/dist` |
| `scripts/run.sh` | Production-style local run (one process, built UI + API); `--rebuild` forces a build |

All scripts work from any directory. `CLIPMAKER_HOST` / `CLIPMAKER_PORT` change the address (default `127.0.0.1:8000`).

### Configuration (`.env`)

Secrets and paths live in `.env` at the project root (git-ignored); `.env.example` documents every variable.
`clipmaker` loads it at startup and never prints its values. Precedence, highest first: the OpenAI key saved
from the web UI, real environment variables, then `.env`.

| Variable | Needed for | Without it |
|----------|------------|------------|
| `OPENAI_API_KEY` | Automatic clip selection (viral moments) | Degraded mode, see below |
| `PEXELS_API_KEY` | Reels background clips | Uploaded clips or a generated background |
| `CLIPMAKER_HOME` | Moving `workdir/`, `output/`, `models/` and `.clipmaker/` elsewhere | Project root is used (leave it empty for a portable folder) |
| `CLIPMAKER_MODELS_DIR` | Keeping the AI models somewhere other than `models/` | `<root>/models` |
| `OPENAI_MODEL_POWERFUL` / `OPENAI_MODEL_LIGHT` | Overriding model ids (defaults `gpt-5.6-sol` / `gpt-5.6-terra`) | Defaults |
| `CLIPMAKER_FFMPEG` | Forcing an ffmpeg build with libass | Auto-detected |
| `CLIPMAKER_COOKIES_FROM_BROWSER` | Login-gated videos | Public videos only |

Rendering needs an ffmpeg build with the `ass` (libass) filter; if the system one lacks it (e.g. Homebrew's
default), the bundled `imageio-ffmpeg` binary is used automatically.

### Degraded mode without OpenAI

OpenAI is optional. Download, local transcription (mlx-whisper), face-tracked reframing and captions all run
locally. Without `OPENAI_API_KEY` only the automatic choice of moments is unavailable, and you can still:

- write explicit ranges such as `10:30-11:15` in `--moments` (or "Momentos específicos" in the web UI): they are
  forced as clips and OpenAI is skipped;
- pass a clips file (`--clips-file`) or render with `clipmaker render`;
- process short sources (not longer than the maximum clip length), which become one clip without OpenAI.

The web UI shows a banner explaining this when no key is configured.

## Usage

```bash
# Full pipeline with automatic clip selection (OpenAI)
uv run clipmaker run "https://youtu.be/VIDEO_ID" --genre podcast --max-clips 5 --caption-style mozi

# No OpenAI key needed: force explicit ranges as clips
uv run clipmaker run "https://youtu.be/VIDEO_ID" --moments "10:30-11:15, 25:00-26:10" \
    --aspect-ratio 1:1 --caption-style think_media --auto-zoom --clip-effects podcast

# Only look at part of the video (cut before whisper, timestamps stay in source time)
uv run clipmaker run URL --time-range 10:00-30:00 --language en

# Provide your own transcript / clips
uv run clipmaker run URL --srt subs.srt --clips-file my_clips.json

# Individual steps
uv run clipmaker download   URL
uv run clipmaker transcribe URL [--time-range A-B] [--language es]
uv run clipmaker select     URL [--genre G] [--clip-length L] [--max-clips N]
uv run clipmaker render     VIDEO_ID --clips-file f.json --aspect-ratio 9:16
uv run clipmaker preview-styles VIDEO_ID --at 380     # output/style_previews/<preset>.png
```

`--clip-effects` is `off` by default (preserving the original look); choose `podcast` or
`podcast-bold` for periodic punch-ins, brief monochrome, and red/magenta accents. The web
generation settings offer the same presets, and they remain active when an existing clip is re-rendered.

### Supported platforms

| Platform | Accepted URLs | Notes |
|----------|---------------|-------|
| YouTube | `youtu.be/ID`, `youtube.com/watch?v=ID`, `/shorts/ID`, `/embed/ID` | Full download, cached as `workdir/<id>/` |
| Twitch | `clips.twitch.tv/SLUG`, `twitch.tv/CHANNEL/clip/SLUG`, `twitch.tv/videos/ID` | Cached as `workdir/twitch_<id>/` |
| Kick | `kick.com/CHANNEL/clips/clip_ID`, `kick.com/CHANNEL?clip=clip_ID`, `kick.com/CHANNEL/videos/UUID`, `kick.com/video/UUID` | Cached as `workdir/kick_<id>/`. Kick sits behind Cloudflare, so yt-dlp impersonates Chrome via `curl-cffi` (installed as `yt-dlp[curl-cffi]`) |

- **Live streams are rejected** (they never end): use the link of a finished clip or VOD.
- **Long VODs**: with `--time-range A-B` (or the range in the web UI) only that section of a Twitch/Kick VOD is downloaded
  (`--download-sections` + `--force-keyframes-at-cuts`) to `workdir/<platform>_<id>/source.rA-B.mp4`, cached per range.
  Clip and caption times stay relative to the original VOD (the pipeline knows the section starts at `A`),
  and explicit ranges in `--moments` are VOD times. `uv run clipmaker download URL --time-range A-B` does the same.
- **Short sources** (Twitch/Kick clips are often under a minute): when the whole source is not longer than the maximum clip
  length, it becomes a single clip with captions and reframing, and OpenAI is skipped (no API key needed).
- **Subscriber-only Twitch VODs** and other login-gated videos: set `CLIPMAKER_COOKIES_FROM_BROWSER` to a browser name
  (`chrome`, `safari`, `firefox`, ...) and yt-dlp reads that browser's cookies (`--cookies-from-browser`).
  Log in to the platform in that browser first.

### Options (`run`; the same set is the `JobOptions` model used by the web app)

| Flag | Values | Notes |
|------|--------|-------|
| `--model-tier` | `powerful` (default), `light` | Ids come from `$OPENAI_MODEL_POWERFUL` / `$OPENAI_MODEL_LIGHT`; `--model ID` overrides both |
| `--genre` | podcast, interview, educational, comedy, motivational, gaming, sports, news, vlog, other | Injects genre-specific guidance into the selection prompt |
| `--clip-length` | `auto`, `<30s`, `30-60s`, `60-90s`, `90s-3m` | Used in the prompt and as hard clamps after selection |
| `--max-clips` | 1-20 (default 5) | Forced ranges are never dropped |
| `--auto-zoom` | flag | Eased 1.0 to 1.12 punch-in on sentence starts / emphasis (`zoom.py`) |
| `--moments TEXT` | free text | Text goes to the prompt; ranges such as `10:30-11:15`, `1:00 to 1:30`, `de 2:00 a 2:45` are forced as clips. With ranges and no `OPENAI_API_KEY`, OpenAI is skipped |
| `--time-range A-B` | e.g. `10:30-25:00` | Audio is cut with ffmpeg before whisper; timestamps are re-offset; cached per range |
| `--aspect-ratio` | `9:16` (1080x1920), `1:1` (1080x1080), `4:5` (1080x1350), `16:9` (1920x1080) | Face-tracked crop for every non-16:9 ratio |
| `--language` | `auto`, `es`, `en`, `pt`, `fr`, `it`, `de`, ... | Whisper language; clip titles are written in it |
| `--srt FILE` | SRT path | Replaces whisper. Word timings are synthesised from cue durations weighted by word length |
| `--caption-style` | see below, or `none` | `bold-yellow` and `clean-white` are kept as aliases of `mozi` / `youshaei` |

Other flags: `--clips-file`, `--whisper-model`, `--workdir`, `--output`.

#### Vertical layout (`--layout`)

`--layout auto|single|split` (default `auto`; "Diseño vertical" in the web app) only affects
9:16 output; 1:1, 4:5 and 16:9 ignore it.

The decision is made per shot, so an edited podcast that cuts between a solo shot and a
side-by-side shot switches layout at the cuts. A shot is split when two faces are side by side
in most of it; short face dropouts are voted away and layout runs shorter than 1 s are merged
into their neighbours, so the layout does not flicker.

- `single`: one face-tracked crop that follows the active speaker (the previous behaviour).
- `split` shots: two people stacked, the person on the left of the source on top and the one on
  the right at the bottom, each crop tracking its own face, separated by a 16 px black divider
  stripe; captions are centred on the divider during those shots and return to their normal
  position on single shots.
- `auto`: splits the shots where both people are visible together in at least 60% of the shot.
- `split`: also splits shots with more face dropouts (40%), but never a shot with one person.

### Caption presets

Each preset is an ASS style plus per-word override tags (fonts in `assets/fonts/`, all SIL OFL):

| id | Look | Font |
|----|------|------|
| `karaoke` | white uppercase, 2 lines, words fill yellow as they are spoken | Montserrat Black |
| `deep_diver` | sentence case on a light-gray rounded box, spoken word dark | Barlow Condensed SemiBold |
| `youshaei` | uppercase single line, active word mint, soft shadow | Poppins SemiBold |
| `pod_p` | 1-2 words, active word magenta with darker edge | Anton |
| `mozi` | white uppercase, thick outline, active word bright green + pop | Montserrat Black |
| `beasty` | slanted heavy 1-3 words, strong bounce pop-in | Bangers |
| `simple` | 1-2 words, white with black outline, no colour change | Anton |
| `popline` | uppercase, active word on a purple rounded box | Montserrat ExtraBold |
| `think_media` | two lines, first white, second yellow | Bebas Neue |

`clipmaker.captions.preset_catalog()` returns a machine-readable catalog (id, display name,
font family, colours, ...) for UIs that render sample cards. Caption size follows the Opus scale
(about 80-100 px em size on a 1080-wide canvas, at most 2 lines, block at about 70% of the height)
and scales with the output size.

Files:

- `workdir/<video_id>/source.mp4`, `transcript*.json`, `clips.json` (cached between runs)
- `output/<video_id>/<nn>_<slug>.mp4` and the matching `.ass` caption file

### Clips file schema

```json
{"clips": [{"start": 370.0, "end": 418.0, "title": "Title", "hook": "why it works", "score": 88}]}
```

`hook` and `score` are optional. With `run --clips-file`, start/end are snapped to word/sentence
boundaries and clamped to the `--clip-length` range; `render` uses the file as is.

## Design notes

- Speaker-aware framing (`detection`, `speaker`, `framing`): faces (OpenCV YuNet with landmarks,
  Haar fallback) are sampled at 6 fps, small false positives (posters, logos) are filtered, and
  detections are associated into tracks. The active speaker is the track with the highest mouth-region
  frame-difference energy (brightness invariant, smoothed over 1 s), with hysteresis (needs 1.3x the
  current speaker's energy) and a 1.5 s minimum hold. A switch is a hard cut (a 1 ms ramp in the
  ffmpeg crop expression), which suits split-screen. If every visible face fits in the crop window
  they are framed together. Fallbacks: largest face when nobody is moving, then centred crop.
- Auto zoom: punch-ins are keyframes with smoothstep easing, emitted as one ffmpeg expression
  of `t` (`scale eval=frame` then a re-crop), tested against a Python evaluator.
- Captions: layout uses the real font metrics (fontTools), so highlight boxes line up with text;
  libass sizes fonts by ascent+descent, which is accounted for.
- Pure logic (`captions`, `selection`, `moments`, `srt`, `speaker`, `framing`, `zoom`, `cropping`,
  ffmpeg arg building in `render`) is unit tested.

```bash
uv run pytest
```


## Web app

A local single-user UI (FastAPI backend + React/Vite frontend in `web/`).

```bash
# Production-like: build the frontend once, then one process serves UI + API
cd web && npm install && npm run build && cd ..
uv run clipmaker serve                 # http://127.0.0.1:8000  (--host, --port, --workdir, --output)

# Development: backend on :8000, Vite dev server with hot reload and an /api proxy
uv run clipmaker serve &
cd web && npm run dev                  # http://localhost:5173  (CLIPMAKER_API overrides the proxy target)
```

`web/dist` is **not committed**: build it with `npm run build`. Without it, `serve` exposes only the API
(`/api/config`, `/api/probe`, `/api/uploads/{video,srt}`, `/api/jobs`, `/api/jobs/{id}`, `/api/jobs/{id}/clips`,
`/api/jobs/{id}/media/{file}`, `/api/fonts/{file}`, `/api/settings/openai-key`).

- Jobs run one at a time in a background thread; progress is reported per stage (download, transcribe, select,
  render clip i/n). State is kept in memory and in `output/jobs/<id>/job.json`; finished jobs survive restarts,
  unfinished ones are marked failed. Clips and thumbnails live in `output/jobs/<id>/`.
- The OpenAI API key can be set from the UI (Settings, or the banner shown when it is missing). It is saved to
  `.clipmaker/settings.json` under the project root (git-ignored, file mode `0600`) and applied to the running
  server immediately. A saved key takes precedence over `OPENAI_API_KEY` at startup; removing it clears the saved
  value and the running process's key, and does not restore the environment variable. `GET /api/config` only
  reports whether a key exists and its last four characters, never the key itself.
- Without an OpenAI API key, generation is only accepted when "Momentos específicos" contains explicit ranges
  (validated in the UI and the backend).
- Caption cards are drawn from `captions.preset_catalog()` using the fonts in `assets/fonts/`, served by the backend.
- Frontend tests: `cd web && npm test` (vitest, pure helpers). Backend tests: `uv run pytest`.

### Clip editor

On a finished job, each clip has an **Editar** button: change its start/end (seconds or the range slider) and
correct caption words, then **Guardar y re-renderizar**. Only that clip is re-rendered, in the same background
queue, reusing the cached source video and transcript (`output/jobs/<id>/words.json`); the card shows progress,
and the original file is replaced only after the new render succeeds. Word edits keep the original word timings
(an empty word is hidden); trimming keeps only the words inside the new range. The server validates
`0 <= start < end`, the source/processing-window bounds, a 1 s minimum and the job's clip-length maximum (never
below the original clip length), and at most 40 characters per word. API:
`GET /api/jobs/{id}/clips/{n}/words?start=&end=` and `POST /api/jobs/{id}/clips/{n}/edit`
(`{"start": 12.5, "end": 41.0, "words": [{"i": 37, "text": "corregida"}]}`). Jobs created before the editor can be
trimmed right away; their words become editable after that first re-render.

Under **Imágenes de apoyo**, add a slot at the preview position or choose **Sugerir imágenes** to turn
specific mentions in the current transcript range into timed search prompts (requires the configured
OpenAI key). For example, a discussion of an Anuel AA concert can suggest a Google Images search for
that concert. The app does not fetch the results: choose your own JPEG/PNG (up to 8 MB), set its start
and end in original-video seconds, and save. Filled slots appear over the video, below the captions;
unfilled slots remain in the editor but never appear in the export. Manual slots work without a key.

On podcast shots with multiple visible faces, auto framing follows sustained mouth activity rather
than switching on a single motion spike. It tracks faces, not speaker names, and may still be
uncertain with overlapping speech, occlusion, or a speaker off camera.

## Architecture

```
web/ (React + Vite)  --HTTP /api-->  clipmaker.web (FastAPI, one background job worker)
                                              |
clipmaker CLI ------------------------------->+--> clipmaker.pipeline
                                                     download (yt-dlp) -> transcribe (mlx-whisper or SRT)
                                                     -> select (OpenAI or explicit ranges / clips file)
                                                     -> render (face tracking + crop, ASS captions, ffmpeg)
```

- `src/clipmaker/`: the pipeline as plain modules (`download`, `sources`, `transcribe`, `srt`, `selection`,
  `moments`, `detection`, `speaker`, `framing`, `cropping`, `zoom`, `captions`, `subtitles`, `render`), wired
  by `pipeline.py` and exposed by `cli.py`. `options.py` holds `JobOptions`, shared by the CLI and the web app.
- `src/clipmaker/web/`: FastAPI app (`app.py`), job store and worker (`store.py`, `worker.py`, `runner.py`),
  key storage (`keystore.py`). It serves `web/dist` when built.
- `src/clipmaker/env.py` loads `.env`; `paths.py` resolves the data locations below.
- `web/`: the single-page UI (Spanish copy). `tests/`: pytest suite, including an offline end-to-end smoke
  test (`tests/test_e2e_smoke.py`, marker `e2e`, skipped when no ffmpeg with libass is found).

## Permissions

- The server binds to `127.0.0.1` and has no authentication: it is a single-user local app. Do not expose it
  on a network interface.
- `.clipmaker/settings.json` (the key saved from the UI) is written with mode `0600`; `.env` is yours to
  protect (`chmod 600 .env` is recommended). Neither is committed.
- First launch of `Clip Maker.command`: macOS Gatekeeper may block it; right-click it and choose Open
  (and `chmod +x "Clip Maker.command"` if it lost its executable bit).
- `CLIPMAKER_COOKIES_FROM_BROWSER` makes yt-dlp read that browser's cookies: macOS may ask for Keychain
  access (Chrome-based browsers) or need Full Disk Access for the terminal (Safari).
- Network access is only used for downloads (YouTube/Twitch/Kick), the first whisper model download into `models/`
  (Hugging Face) and OpenAI / Pexels calls when their keys are set.

## Data location

Everything lives under the project root, or under `$CLIPMAKER_HOME` when set:

| Path | Contents |
|------|----------|
| `workdir/<video_id>/` | Downloaded sources, transcript caches, `clips.json` (safe to delete; re-created on demand) |
| `workdir/uploads/<id>/` | Videos and SRTs uploaded from the web UI |
| `output/<video_id>/` | CLI renders (`<nn>_<slug>.mp4` + `.ass`) |
| `output/jobs/<id>/` | Web jobs: `job.json`, clips and thumbnails |
| `.clipmaker/settings.json` | OpenAI key saved from the web UI (`0600`) |
| `models/huggingface/` | Whisper models (~1.5 GB), downloaded automatically on first transcription |
| `.env` | Your local configuration and secrets |

The app sets `HF_HOME` to `models/huggingface` at startup (overriding any global value), so models are
never read from or written to `~/.cache/huggingface/`. The face detector (YuNet) ships in `assets/`.

### Portable folder

The project folder can be moved, for example to an external disk, and opened from there with
`Clip Maker.command` or `scripts/*.sh`:

- Data, outputs and models stay inside the folder (keep `CLIPMAKER_HOME` and `CLIPMAKER_MODELS_DIR` unset).
- `.venv` contains absolute paths, so the launchers record where it was built (`.venv/.clipmaker-root`)
  and rebuild it automatically after a move (needs network the first time on a new location).
- Still required on each Mac: `uv`, `ffmpeg` (with libass) and Node.js (only to build the UI the first time).
  Apple Silicon only (mlx-whisper).
- Format the external disk as APFS (or Mac OS Extended). exFAT/FAT32 lack symlinks and Unix permissions,
  which the Python environment and the model cache rely on.

## Backup

- What matters: `output/` (your clips and web job history), `.env` and `.clipmaker/` (configuration).
  `workdir/` is a cache and can be rebuilt by downloading and transcribing again; back up `workdir/uploads/`
  only if you no longer have the original uploaded files.
- Stop the server first (jobs write `job.json` while running), then copy, for example:
  `rsync -a output .env .clipmaker /path/to/backup/` from the project root (or from `$CLIPMAKER_HOME`).
- To restore, copy the folders back to the same place; finished jobs reappear in the UI on the next start.
- `.env` and `.clipmaker/settings.json` contain secrets: keep the backup private.

## Limitations

- macOS on Apple Silicon only (mlx-whisper); no Windows/Linux support.
- Single user, single machine, jobs run one at a time; no accounts or remote access.
- Without `OPENAI_API_KEY` there is no automatic moment selection (see "Degraded mode without OpenAI").
- Live streams are rejected; login-gated videos need browser cookies; platform changes can break downloads
  until `yt-dlp` is updated (`uv lock --upgrade-package yt-dlp && uv sync`).
- Transcription quality and speed depend on the whisper model and the audio; SRT-derived word timings are
  approximate.
- Face tracking is heuristic: very small, profile or occluded faces fall back to a centred crop.
- No posting or scheduling to social platforms.

## Reels

Faceless vertical videos from a topic (web: **Reels** tab in the header; CLI: `clipmaker reels`):
topic -> N scripts (OpenAI, Structured Outputs: hook, 3-5 beats, closing, 25-40 s, Spanish by default) ->
narration (OpenAI TTS `gpt-4o-mini-tts`, selectable voice) -> word timing (whisper on the narration) -> captions
(the same ASS presets as clips) -> background footage cut on the script beats -> 1080x1920 H.264/yuv420p, 30 fps,
`+faststart`, voice normalised to -14 LUFS, optional music mixed about -22 dB under it.

```bash
uv run clipmaker reels "camino del Real Madrid en la Champions 2024" -n 3   # background: web (YouTube + photos)
uv run clipmaker reels "datos curiosos del océano profundo" --background stock   # Pexels stock
uv run clipmaker reels "historia del café" --background gradient --voice nova
uv run clipmaker reels "rutina de mañana" --clip a.mp4 --clip b.mov --music song.mp3   # your own clips
```

- **Web footage (default, `--background web`, UI "Internet").** The script writer names real people, places,
  events and dates and adds per beat a YouTube search for one concrete moment and a Wikimedia Commons photo
  search. Searches run in parallel and include short (often vertical) clips; an AI curator (same OpenAI model as
  the script) then drops candidates that show another event, year or person. Each beat plays one YouTube section
  cut at the video's most-replayed moment (or from the start of a short clip); landscape footage is cropped to a
  centred 4:5 window over a blurred copy. Photos (slow pan), then Pexels (when its key is set), then the gradient
  only fill in when no video fits. No extra key needed. Sections and photos are cached in `workdir/reels/stock/`
  and never reused within a batch; their pages are listed in the reel credits.
  **YouTube footage is copyrighted** (UEFA, broadcasters...): fine for personal use, but published reels may be
  muted or taken down. Commons photos are freely licensed; check each file's license page before publishing.
- **Keys.** `OPENAI_API_KEY` is required (script and voice); without it reels cannot be created and the UI says so.
  `PEXELS_API_KEY` (free at pexels.com/api) enables stock footage: portrait videos searched per beat keyword,
  cached in `workdir/reels/stock/`, and never reused within a batch. Without it (degraded mode) choose your own
  uploaded clips or a generated gradient / solid background; the UI explains this and disables the stock option.
- **Batches are resumable.** Reels render one at a time into `output/reels/<topic-slug>/` (CLI) or
  `output/jobs/<id>/` (web). Finished `reel_NN.mp4` files are skipped when the command is re-run or a failed job is
  retried; scripts are cached in `scripts.json` and the used clips/photos in `used_clips.json`.
- **Web API.** `GET /api/reels/config`, `POST /api/reels` (create a batch job), `GET /api/reels` (list),
  `POST /api/reels/uploads/{clip,music}` (max 300 MB / 50 MB). Progress, retry and media use the `/api/jobs/{id}`
  endpoints; `GET /api/jobs` keeps listing only clip jobs.
- **Out of scope.** No posting or scheduling to social platforms, no analytics, no AI video generation models.
  Footage pages (YouTube, Commons, Pexels) are linked under each reel for attribution; use music you have rights to.
