# Content Studio

Objective: turn clipmaker into a local content-creation app: project hygiene, automatic two-person split layout, a clip editor, and a new faceless "Reels" section.
Branch: `feat/content-studio` (each phase on its own branch + worktree, merged back by the parent). Delivery: ask-on-risk.
Test runners: `uv run pytest -q` (backend), `cd web && npx vitest run && npx tsc --noEmit && npm run build` (frontend).

## Specs

### Phase 0 — project hygiene (from the reviewed OpusClip prompt)
- S1. "Put every secret and external credential in .env and provide .env.example." Add `.env.example` (OPENAI_API_KEY, PEXELS_API_KEY, CLIPMAKER_HOME, documented), load `.env` at startup without overriding real env vars or the web keystore, and make sure `.env` is gitignored. Never log secrets.
- S2. "Add scripts for install, development, test, build, and a production-style local run." Add `scripts/install.sh`, `scripts/dev.sh`, `scripts/test.sh`, `scripts/build.sh`, `scripts/run.sh` (bash, `set -euo pipefail`, work from any cwd). `Clip Maker.command` keeps working.
- S3. "Add one end-to-end smoke test that proves the core loop works." A pytest that generates a few seconds of synthetic video+audio with ffmpeg (no network, no OpenAI, no whisper download: use an uploaded SRT or forced ranges) and drives the real pipeline to a rendered mp4 with subtitles; assert the file exists, has a video stream and the expected duration. Mark it so it can be skipped when ffmpeg is missing.
- S4. "Create a README with setup, permissions, architecture, data location, backup, and limitations." Add those sections; explain degraded mode without OpenAI ("Where an external API is optional, keep the app useful without it and explain the degraded mode."), including in the web UI banner copy if it does not already say so.

### Phase 1 — automatic two-person split
- S5. User request (verbatim, Spanish): "quiero meterle un split de si hablan 2 personas en camara estan visibles en el video arriba se ve uno y abajo el otro y una franja los divide y el subtitulo en el centro, una vaina asi automaticamente". A new vertical layout `split`: when two people are on camera, the 9:16 output stacks two crops (top = one person, bottom = the other), each tracking its own face, separated by a horizontal divider stripe, with the subtitles centered vertically on the divider.
- S6. Layout option `auto | single | split` (default `auto`) in `JobOptions`, CLI and web UI. `auto` chooses split per clip when two stable face tracks are visible for most of the clip, otherwise the existing single active-speaker crop. Only applies to 9:16 (other aspects ignore it, documented). Divider color/thickness have sensible defaults (configurable is optional).
- S7. Pure decision/geometry logic is unit-tested (track selection for top/bottom, crop rectangles, auto decision, ASS alignment/margin for centered captions); ffmpeg filter graph string tested; one real render verified on a synthetic or real two-face clip.

### Phase 2 — clip editor
- S8. From a finished job in the web UI, the user can adjust each clip's start/end (trim) and edit the subtitle text words before re-rendering that clip only, reusing the cached source video and transcript.
- S9. Backend endpoint(s) validate input (bounds within the source, start < end, text length limits) and re-render a single clip as a background job with progress; the original clip is replaced only on success. Keyboard-accessible UI with labels, focus states, loading/success/error states.

### Phase 3 — Reels section (faceless videos, inspired by https://canivibecodeit.com/reel-farm)
- S10. New "Reels" section in the web app (and a `clipmaker reels` CLI): topic -> N scripts with OpenAI (hook, 3-5 beats, closing; 25-40 s spoken, Spanish by default) -> TTS voice with OpenAI TTS -> word-timed captions (reuse the existing ASS caption presets and whisper/word timing) -> background clips -> render 1080x1920 H.264/yuv420p/30fps/faststart with captions and optional user-provided background music at about -22 dB -> output mp4.
- S11. Background clips: Pexels API (vertical videos matched to beat keywords, cached locally, no reuse within a batch) when `PEXELS_API_KEY` is set; degraded mode without it: user-uploaded clips or a generated solid/gradient background, explained in the UI.
- S12. Batch mode: generate N reels serially, resumable, skipping already-rendered outputs. Exclusions: no posting/scheduling to social platforms, no analytics, no AI video generation models, single user.
- S13. Pure logic (script schema validation, beat/clip matching, timeline/cut planning, loudness/mix filter strings) is unit-tested with network and OpenAI mocked; one smoke render from bundled/synthetic audio with a solid background.

## Tasks
| ID | Specs | Route | Worktree / branch | Status | Commit |
|---|---|---|---|---|---|
| T0 | S1-S4 | delegated (parallel units) | `../CLIP-MAKER-worktrees/p0-tooling` / `feat/cs-p0-tooling` | done (merged ff) | 2269d25, 0ac7e8d, f4de388, 78872e1 |
| T1 | S5-S7 | delegated (parallel units) | `../CLIP-MAKER-worktrees/p1-split` / `feat/cs-p1-split` | merged; superseded by T1b | f6b4237, 3e338d9, 5aa67c1 (parent fix: client sent no `layout`) |
| T2 | S8-S9 | delegated (parallel units) | `../CLIP-MAKER-worktrees/p2-editor` / `feat/cs-p2-editor` | merged (c95d061, conflict in pipeline render loop resolved by moving split into `_render_one`) | 2d1facc, eb9664b |
| T1b | S5 (refined) | delegated (resumed T1 writer) | `../CLIP-MAKER-worktrees/p1b-pershot` / `feat/cs-p1b-pershot` | done (merged) | 6876c32 |
| T3 | S10-S13 | delegated (parallel units) | `../CLIP-MAKER-worktrees/p3-reels` / `feat/cs-p3-reels` | merged (b5bbe72; 7 conflicts resolved keep-both, CSS brace fixed) | 7abf8e9, 475eec7, 36b8959, 920b873, c6ebfaf |

Route evidence: user asked to run each phase with subagents; four independent units, each several files / 100+ lines. Shared files (options/schemas/types/README) can collide, so each unit runs in an isolated worktree and the parent merges.

## Log
- L1 (2026-10-18, user): "mete esas fases en la documentacion de obsidian y arranca con subagentes ejecutando cada fase"
- L2: Phases come from the plan agreed in conversation: Phase 0 hygiene, Phase 1 split (verbatim request in S5), Phase 2 clip editor, Phase 3 Reels inspired by reel-farm, keeping Python (not Node) and excluding social posting. TTS = OpenAI (avoids a new account), ElevenLabs out of scope.
- L3: Base commit `a2d34cb` (API key from web UI). `.venv` recreated because the repo moved from `~/Desktop`; 455 pytest + 20 vitest green.
- L4 (2026-10-18): Real-footage check of T1 on y_WLdX-JUfU 10:05-10:35: source alternates single-person and side-by-side shots; per-clip decision gives `auto`=single everywhere and forced `split`=empty top panel on single shots. S5 refined: decide layout per shot (between hard cuts), captions centered only on split shots, with hysteresis. Reopened as T1b.
- L5 (2026-10-18): Phase 3 merged; 599 pytest + 43 vitest + tsc + build green; live server: /api/config, /api/reels/config, /api/jobs, /api/reels, / all 200. Risk item 2 (uploads, Pexels host allowlist) -> independent verifier launched.
- L6 (2026-10-18): Reels security verify: no blockers; 3 advisories (garbage clip uploads accepted by OpenCV probe, music unprobed, multipart size not limited while receiving; redirect leaking Pexels key - fixed in this commit; reel API returns absolute upload paths). Remaining advisories left as follow-ups.
- L7 (2026-10-18): T1b merged; 612 pytest + 43 vitest + build green. Parent re-render on real podcast (auto): "2/5 shot(s) split (5.6-7.4s, 17.1-27.4s)"; frames confirm solo shots single crop with low captions, duo shots stacked with stripe and centered captions. Known limits: switch can be ~80 ms off the real cut; mixed clips encode both layouts (slower). Open follow-ups: browser check of editor and Reels pages, real OpenAI/Pexels run, upload advisories from L6.
