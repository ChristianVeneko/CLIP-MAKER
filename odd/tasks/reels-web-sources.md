# Reels web sources

Objective: reels about real topics show real footage (YouTube highlight clips + Wikimedia Commons photos) instead of generic stock.
Branch: feat/reels-web-sources (from feat/content-studio @ 4438647). Delivery: ask-on-risk. Runner: `uv run pytest -q`, `npm --prefix web test`.

## Specs

- S1. The script writer may name real people, teams, places and events: each beat gets a `video_query` (a YouTube search, e.g. a highlights search with names and year) and a `photo_query` (a Wikimedia Commons search, names first), besides the generic English `keyword` kept for Pexels. Scripts cached before this change (without these fields) still load.
- S2. New reel background `web` ("usa los 2"): every beat looks for YouTube clips and Wikimedia photos with its queries and alternates them across its shots; when one source has nothing it uses the other, then Pexels (only when `PEXELS_API_KEY` is set), then the generated gradient.
- S3. YouTube clips: search with yt-dlp, skip live streams and videos that are too short or too long, download only a short section (not the whole video), never reuse the same section twice in one batch.
- S4. Wikimedia photos: Commons API, bitmap files only, downloads only from Wikimedia hosts over https, size-capped; rendered with a slow pan (Ken Burns) so the shot moves.
- S5. Landscape footage (YouTube is 16:9) is shown fitted over a blurred copy of itself instead of a hard centre crop.
- S6. Credits of every reel list the YouTube and Commons pages used, like the Pexels ones.
- S7. The web UI offers the new background ("Internet: YouTube + fotos") and needs no API key for it; README documents it, including that YouTube footage is copyrighted (personal use; publishing may get muted/removed).
- S8. "esa regla de no buscar famosos y vainas asi quitala": the script prompt no longer forbids people's names or brands in any field; each beat's `video_query` targets one concrete moment (who, what, against whom, when), like "Joselu celebrando" or "el gol de rodrigo contra el manchester".
- S9. "buscado videos en vertical o recortado": YouTube search also returns short vertical clips (Shorts / clips of a few seconds), and landscape footage is cropped closer (bigger, centred) instead of shown small.
- S10. "afinar la busqueda de clips": an AI curator checks every YouTube and Commons candidate against its beat (subject, event, year) and drops unrelated ones (e.g. a 2016 photo for a 2024 beat); sections of long videos are cut at YouTube's most-replayed moment when available.
- S11. "dejalo bello para todo tipos de videos no solo de futbol": prompts, examples and rules are topic-agnostic; videos are preferred over photos, photos only fill in.
- Assumption: no bundled music library in this feature (music upload already exists); offered as follow-up.

## Tasks

- [x] T1 S1 script queries — inline — 72c6a9e
- [x] T2 S4-S5 render: image pan + landscape blur fill + seek offset — inline — 51ad9ef
- [x] T3 S3-S4 webmedia module (YouTube + Commons clients) — inline — cb2d22c
- [x] T4 S2 S6 batch `web` background — inline — e1e2933
- [x] T5 S7 server schema, UI, CLI, README — inline — d2dee86 (also: `web` is now the default background in UI and CLI)
- [x] T6 end-to-end check with the real topic — inline (1 reel, 46 s, 9 min wall time)
- [x] T7 S8 S11 script prompt without the name ban, moment-precise queries — inline — 0a2256f, a8da334 (hook/closing searches)
- [x] T8 S9 S10 YouTube: shorts in search, most-replayed moments, closer crop — inline — a64da6d
- [x] T9 S10 S11 AI curator of candidates — inline — f9432d9
- [x] T10 S9-S11 batch: parallel search/download, curated lists, videos first — inline — 4aefebe; captions spelled as the script — fab07e7
- [x] T11 e2e re-check with the Real Madrid topic — inline (1:36 wall time, 7 YouTube sections, 0 stock/photos)

## Log

- L1 (2026-10-18, user): "mira el creador de reels lo quiero mejor, me gustaria que tuviera otras fuentes de imagens/videos o buscarlo de internet directo porque ahi hice uno de el camino del real madrid en la champions del 2024, pero no me gusto mucho el resultado, me gustria poner musica, etc ademas me hubiera gustado que tuviera imagenes de esos partidos, videos de beenzema, las celebraciones, etc revisa ahi el work"
- L2: diagnosis of job da4aac702962: Pexels-only footage + prompt forbade names ("no brands, no people's names") -> generic clips; music upload existed but unused; Benzema left in June 2023 (not in the 2023-24 squad).
- L3 (2026-10-18, user): "usa los 2, y dime si un modelo de ia de voz local se puede ejecutar aqui en mi mac, algo bueno de calidad tipo elevenlabs"
- Routes: all inline (no writer trigger: one dependent chain of units, parent context ample).
- Checks: `uv run pytest -q` 640 passed; `npm test` 43 passed; `tsc --noEmit` ok; `npm run build` ok. Live probes: Commons search+download ok, yt-dlp search ok, 8 s section download ~16 s.
- T6 evidence: real reel rendered (1080x1920, exit 0), 7 YouTube sections + 6 Commons photos, no gradient fallback. Seen issues (follow-ups): serial YouTube downloads make a reel take ~9 min; Commons returns loosely related photos (e.g. a politician holding the trophy); captions come from whisper so names are misspelled ('Lüning', 'José Luz'); some sections show another match than the beat.
- L4 (2026-10-18, user): "no me gusto parte del resultado, no se si fue gpt que no supo buscar los videos, las primeras fotos no me gustaron, no tiene nada que ver, es la champion de 2016 donde sale una mujer ahi que no conozco y sergio ramos, esa regla de no buscar famosos y vainas asi quitala porque me hubiera gustao que gpt hubiera buscado videos en vertical o recortado de joselu celebrando, el gol de rodrigo contra el manchester etc vainas asi, afinar la busqueda de clips, dejalo bello para todo tipos de videos no solo de futbol"
- Probes for L4: ytsearch returns short clips (5-64 s) and unrelated ones (Rodri, 2022) -> curator needed; `yt-dlp -J` exposes a 100-point `heatmap` on popular videos (peak = most replayed), empty on others.
- T11 evidence: final reel opens with the trophy lift (London 24), then Napoli, Leipzig, City penalties, Joselu vs Bayern, Carvajal vs Dortmund; captions read Lunin/Joselu/Vinícius. 656 pytest passed. Known limits: some uploads are 16:9 frames with a vertical video inside (shown pillarboxed); reel ran 48.5 s (script estimate allows up to 48 s); YouTube footage is copyrighted.
- L5 (2026-10-18, user): "mejor dejemos asi a chatgpt para las voces" — local Chatterbox TTS (~3.2 GB, 1 built-in voice, cloning-based) declined; voices stay on OpenAI TTS.
