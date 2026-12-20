# Clip effects and image inserts

Objective: add reference-inspired podcast edits, improve active-speaker framing, and let the user fill timed image slots.
Branch: `feat/clip-effects-editor` from `main` at `bd61ac9`. Delivery: `ask-on-risk`; forecast over 400 authored lines. Checks: pytest, Vitest, TypeScript, and a local render.

## Specs

- S1. “mergea todo a main, saca rama feature que vas a pushear” — integrate the previous local feature branches into `main`, branch from that base, and push the feature branch after remote authorization. Confirm ancestry before and after the merge.
- S2. “agregar efectos a los clips como los de este video” and “variar con las opciones” — offer configurable effects based on the reference's punch-ins, brief monochrome, and color accents. Compare exports with different settings against the unchanged look when effects are off.
- S3. “reconocimiento bien de quien habla” — improve tracking of the active speaker when multiple people appear. Verify against a labeled podcast sample with speaker turns, brief pauses, and shot changes. The request concerns who is speaking in the shot, not recognizing the person by name.
- S4. “un mini editor donde se pone un placeholder de una imagen de algo que se tiene que poner ahi” — extend the clip editor to show timed image slots with editable duration and local image selection. Check the image starts and ends at the expected times in the rendered clip.
- S5. “por ejemplo si en el podcast habla de anuel haya un placeholder que dure cierto tiempo o mas y yo meta la imagen que mas quede pero que me diga que imagen buscar en google y agregar” — suggest what to search for from the mention and its context, for example “Anuel AA foto de concierto” if the passage is about a concert. Verify a relevant suggestion appears without fetching or substituting a photo on the user's behalf.
- S6. “registralo y actualiza el obsidian” — maintain this record, its Engram mirror, and the CLIP-MAKER roadmap.

## Tasks

- [x] T1 · S1 (local) · inline · fast-forwarded `main` from `fe1da4d` to `bd61ac9`; both local feature branches are ancestors of the new branch.
- [ ] T2 · S2 · implementation route pending read-only mapping · blocked: required explorer model unavailable.
- [ ] T3 · S3 · implementation route pending read-only mapping · blocked: required explorer model unavailable.
- [ ] T4 · S4–S5 · implementation route pending read-only mapping · blocked: required explorer model unavailable.
- [ ] T5 · S6 · inline · roadmap and tracker started; keep both up to date as features land.
- [ ] T6 · S1 (remote) · inline · pending verified implementation and authorization for remote destination and credential/session.

## Log

L1 (2026-12-20):

> mergea todo a main, saca rama feature que vas a pushear y necesito que implementes agregar efectos a los clips como los de este video/Users/christianmendoza/Downloads/v24025gl0000dcjb6cnog65ggfp9287g.MP4 variar con las opciones, reconocimiento bien de quien habla e implementar estos efectos, tambien un mini editor donde se pone un placeholder de una imagen de algo que se tiene que poner ahi, por ejemplo si en el podcast habla de anuel haya un placeholder que dure cierto tiempo o mas y yo meta la imagen que mas quede pero que me diga que imagen buscar en google y agregar, ve como puedes implementar todo esto, registralo y actualiza el obsidian porfa, fale guaya

L2 (2026-12-20): Inspected the reference locally. It uses cuts between tight speaker shots, zoom accents, monochrome, red and magenta casts, emphasized words, and a concert cutaway. The reference was not transferred. Existing active-speaker framing scores mouth movement and uses a hold and a size fallback; code already has a single-clip re-render flow. Exact change seams and applicable checks still need the delegated map.

L3 (2026-12-20): `feat/content-studio` was already contained in `feat/reels-web-sources`. Fast-forwarding `main` integrated both without a merge commit or history rewrite. The local `origin/main` tracking ref was left unchanged; no network operation or push was attempted.

L4 (2026-12-20): The mandated ODD explorer model `gpt-6.1-luna` was rejected by the runtime as unknown. The listed `gpt-6-luna` is a possible substitute only with approval. Source implementation has not started.

L5 (2026-12-20): Base `bd61ac9` passed 656 pytest tests, 43 Vitest tests, and `tsc --noEmit`. The first pytest run had three FFmpeg tooling failures: Homebrew FFmpeg 9.0.1 and ffprobe needed `libx265.216.dylib` while the active x265 4.4 provided `libx265.224.dylib`. The full suite passed with `DYLD_LIBRARY_PATH=/opt/homebrew/Cellar/x265/4.2/lib` and `CLIPMAKER_FFMPEG` pointing to the bundled binary, without a system change. These results verify the merged baseline, not the proposed features. The roadmap in Obsidian records the same scope and pending state.
