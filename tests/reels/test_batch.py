import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from clipmaker.reels import batch
from clipmaker.reels.script import Beat, ReelScript
from clipmaker.reels.stock import StockClip
from clipmaker.subtitles import Word

FILLER = " ".join(["palabra"] * 14)


def script(n):
    return ReelScript(
        title=f"Reel {n}", hook=FILLER, closing=FILLER,
        beats=[Beat(text=FILLER, keyword=f"kw{i}") for i in range(3)],
    )  # fmt: skip


class FakeStock:
    def __init__(self, per_keyword=3):
        self.per_keyword = per_keyword
        self.searches = []

    def search(self, keyword):
        self.searches.append(keyword)
        return [
            StockClip(id=f"{keyword}-{i}", url=f"https://videos.pexels.com/{keyword}-{i}.mp4", width=1080,
                      height=1920, duration=10, keyword=keyword, page_url=f"https://www.pexels.com/video/{keyword}-{i}/")
            for i in range(self.per_keyword)
        ]  # fmt: skip

    def download(self, clip, cache_dir):
        cache_dir.mkdir(parents=True, exist_ok=True)
        p = cache_dir / f"{clip.id}.mp4"
        p.write_bytes(b"x")
        return p


class Recorder:
    def __init__(self, stock=None):
        self.script_calls = []
        self.renders = []
        self.stock = stock

    def deps(self):
        def scripts(topic, count, language):
            self.script_calls.append((topic, count, language))
            return [script(i) for i in range(count)]

        def synthesize(text, voice, out_wav, language):
            out_wav.write_bytes(b"wav")

        def transcribe(audio, out_json, language):
            return [Word(f"w{i}", i * 0.4, i * 0.4 + 0.3) for i in range(80)]

        def render(voice, shots, output, duration, music=None, ass_path=None):
            self.renders.append({"output": output.name, "shots": shots, "duration": duration, "music": music,
                                 "ass": ass_path.read_text() if ass_path else None})  # fmt: skip
            output.write_bytes(b"mp4")

        return batch.Deps(
            scripts=scripts, synthesize=synthesize, transcribe=transcribe, duration=lambda p: 32.0,
            render=render, thumbnail=lambda v, out, at: out.write_bytes(b"jpg"), stock=self.stock,
        )  # fmt: skip


def opts(**kw):
    return batch.ReelOptions(**{"topic": "datos del espacio", "count": 2, **kw})


def run(tmp_path, rec, **kw):
    reports = []
    out = batch.run_batch(opts(**kw), tmp_path / "job", tmp_path / "cache", rec.deps(),
                          lambda s, f, m="": reports.append((s, f, m)))  # fmt: skip
    return out, reports


def test_options_validation():
    assert opts().language == "es" and opts().voice in batch.VOICES
    for bad in ({"topic": "x"}, {"count": 0}, {"count": batch.MAX_COUNT + 1}, {"voice": "darth"},
                {"caption_style": "nope"}, {"language": "xx"}, {"background": "uploads"}):  # fmt: skip
        with pytest.raises(ValidationError):
            opts(**bad)
    assert opts(caption_style="bold-yellow").caption_style == "mozi"


def test_stock_batch_renders_every_reel_without_reusing_clips(tmp_path):
    rec = Recorder(FakeStock())
    results, reports = run(tmp_path, rec, background="stock")
    assert [r["video"] for r in results] == ["reel_01.mp4", "reel_02.mp4"]
    assert results[0]["title"] == "Reel 0" and results[0]["duration"] == 32.5
    used = [s.path for r in rec.renders for s in r["shots"] if s.path]
    assert len(used) == len(set(used)) and used
    assert all(r["ass"] and "Dialogue" in r["ass"] for r in rec.renders)
    assert results[0]["credits"] and results[0]["credits"][0].startswith("https://www.pexels.com/")
    assert reports[0][0] == "script" and reports[-1][0] == "reels"
    assert rec.script_calls == [("datos del espacio", 2, "es")]
    assert sum(s.duration for s in rec.renders[0]["shots"]) == pytest.approx(32.5)


def test_exhausted_stock_pool_falls_back_to_generated_background(tmp_path):
    rec = Recorder(FakeStock(per_keyword=1))
    run(tmp_path, rec, background="stock", count=1)
    shots = rec.renders[0]["shots"]
    assert any(s.lavfi and s.lavfi.startswith("gradients") for s in shots)


def test_resume_skips_existing_outputs_and_reuses_cached_scripts(tmp_path):
    rec = Recorder(FakeStock(per_keyword=10))
    run(tmp_path, rec, background="stock")
    first_reel_paths = {s.path for s in rec.renders[0]["shots"]} - {None}
    (tmp_path / "job" / "reel_02.mp4").unlink()
    rec2 = Recorder(FakeStock(per_keyword=10))
    results, _ = run(tmp_path, rec2, background="stock")
    assert [r["output"] for r in rec2.renders] == ["reel_02.mp4"]
    assert rec2.script_calls == []  # scripts.json cached
    assert len(results) == 2 and results[0]["title"] == "Reel 0"
    # clips used by reel 1 (still on disk) stay reserved across the resumed run
    second = {s.path for s in rec2.renders[0]["shots"]} - {None}
    assert first_reel_paths and second and not first_reel_paths & second


def test_no_partial_output_is_left_when_render_fails(tmp_path):
    rec = Recorder()
    deps = rec.deps()

    def boom(voice, shots, output, duration, music=None, ass_path=None):
        output.write_bytes(b"half")
        raise RuntimeError("ffmpeg died")

    deps.render = boom
    with pytest.raises(RuntimeError):
        batch.run_batch(opts(background="solid", count=1), tmp_path / "job", tmp_path / "c", deps, lambda *a: None)
    assert batch.pending_indices(tmp_path / "job", 1) == [0]
    assert not list((tmp_path / "job").glob("reel_01*.mp4"))


def test_solid_and_uploads_backgrounds(tmp_path):
    rec = Recorder()
    run(tmp_path / "a", rec, background="solid", count=1, caption_style="none")
    assert len(rec.renders[0]["shots"]) == 1 and rec.renders[0]["shots"][0].lavfi.startswith("color=")
    assert rec.renders[0]["ass"] is None

    clips = [str(tmp_path / f"c{i}.mp4") for i in range(2)]
    music = str(tmp_path / "m.mp3")
    rec = Recorder()
    run(tmp_path / "b", rec, background="uploads", count=1, clip_paths=clips, music_path=music)
    paths = [s.path for s in rec.renders[0]["shots"]]
    assert set(paths) == set(clips) and len(paths) > 2
    assert str(rec.renders[0]["music"]) == music


def test_stock_without_client_is_an_explicit_error(tmp_path):
    with pytest.raises(RuntimeError, match="PEXELS_API_KEY"):
        run(tmp_path, Recorder(None), background="stock")


def test_pending_indices(tmp_path):
    (tmp_path / "reel_02.mp4").write_bytes(b"x")
    assert batch.pending_indices(tmp_path, 3) == [0, 2]


def test_scripts_cache_is_rewritten_when_count_grows(tmp_path):
    rec = Recorder()
    run(tmp_path, rec, background="solid", count=1)
    run(tmp_path, rec, background="solid", count=2)
    data = json.loads((tmp_path / "job" / "scripts.json").read_text())
    assert len(data["scripts"]) == 2 and len(rec.script_calls) == 2


class FakeYouTube:
    def __init__(self, videos=2, fail=False, duration=300.0):
        self.videos, self.fail, self.duration = videos, fail, duration
        self.searches, self.clips = [], []

    def search(self, query):
        from clipmaker.reels.webmedia import WebVideo

        self.searches.append(query)
        return [WebVideo(f"{query}-{i}", "t", self.duration) for i in range(self.videos)]

    def moments(self, video, length):
        return [0.0] if video.duration <= 60 else [10.0, 60.0, 120.0, 180.0]

    def clip(self, video, start, length, cache_dir):
        from clipmaker.reels.webmedia import WebClip

        self.clips.append((video.id, start, length))
        if self.fail:
            return None
        return WebClip(cache_dir / f"{video.id}-{start}.mp4", True, f"{video.url}&t={int(start)}s")


class FakeCommons:
    def __init__(self, per_query=5):
        self.per_query = per_query

    def search(self, query):
        from clipmaker.reels.webmedia import WebPhoto

        return [WebPhoto(f"{query}-p{i}", f"https://upload.wikimedia.org/{query}-{i}.jpg",
                         f"https://commons.wikimedia.org/wiki/File:{query}-{i}.jpg", 2000, 1500)
                for i in range(self.per_query)]  # fmt: skip

    def download(self, photo, cache_dir):
        return cache_dir / f"{photo.id}.jpg"


def web_script(n):
    from clipmaker.reels.script import Beat, ReelScript

    return ReelScript(title=f"Reel {n}", hook=FILLER, closing=FILLER, beats=[
        Beat(text=FILLER, keyword=f"kw{i}", video_query=f"v{n}{i}", photo_query=f"p{n}{i}") for i in range(3)])  # fmt: skip


def run_web(tmp_path, youtube, commons, stock=None, count=1, curate=None):
    rec = Recorder(stock)
    deps = rec.deps()
    deps.scripts = lambda topic, c, language: [web_script(i) for i in range(c)]
    deps.youtube, deps.commons, deps.curate = youtube, commons, curate
    results = batch.run_batch(opts(background="web", count=count), tmp_path / "job", tmp_path / "cache", deps,
                              lambda *a: None)  # fmt: skip
    return results, rec


def test_web_background_fills_shots_with_youtube_moments(tmp_path):
    yt = FakeYouTube()
    results, rec = run_web(tmp_path, yt, FakeCommons())
    shots = rec.renders[0]["shots"]
    assert shots and all(s.path and not s.still for s in shots)  # videos first; photos only fill in
    assert all(s.fit == "blur" for s in shots)  # landscape YouTube
    assert sum(s.duration for s in shots) == pytest.approx(32.5)
    assert set(yt.searches) == {"v00", "v01", "v02"}
    # each beat is one section cut at a most-replayed moment; its shots play consecutive parts of it
    assert {start for _, start, _ in yt.clips} <= {10.0, 60.0, 120.0, 180.0}
    first = [s for s in shots if s.path == shots[0].path]
    starts = [s.start for s in first]
    assert starts == sorted(starts) and len(set(starts)) == len(starts)
    assert results[0]["background"] == "web"
    assert all(c.startswith("https://www.youtube.com/watch?v=") for c in results[0]["credits"])


def test_curator_decides_which_candidates_each_beat_uses(tmp_path):
    seen = {}

    def curate(topic, texts, videos, photos):
        seen.update(topic=topic, texts=texts)
        return [[] for _ in videos], [ps[:1] for ps in photos]  # rejects every video

    results, rec = run_web(tmp_path, FakeYouTube(), FakeCommons(), curate=curate)
    shots = rec.renders[0]["shots"]
    assert seen["topic"] == "datos del espacio" and seen["texts"][1] == FILLER and len(seen["texts"]) == 5
    assert any(s.still for s in shots) and not any(s.path and not s.still and "v0" in s.path for s in shots)
    assert any(c.startswith("https://commons.wikimedia.org/wiki/") for c in results[0]["credits"])


def test_short_clips_shorter_than_the_beat_wrap_around(tmp_path):
    yt = FakeYouTube(duration=3.0)
    _, rec = run_web(tmp_path, yt, FakeCommons(per_query=0))
    clips = [s for s in rec.renders[0]["shots"] if s.path]
    assert clips and all(s.start < 3.0 for s in clips)


def test_web_never_reuses_a_section_or_photo_across_reels(tmp_path):
    yt = FakeYouTube(videos=1)
    results, rec = run_web(tmp_path, yt, FakeCommons(per_query=1), count=2)
    assert len(yt.clips) == len(set(yt.clips))
    photos = [s.path for r in rec.renders for s in r["shots"] if s.still]
    assert len(photos) == len(set(photos))


def test_web_falls_back_to_photos_then_stock_then_gradient(tmp_path):
    results, rec = run_web(tmp_path / "a", FakeYouTube(fail=True), FakeCommons())
    assert all(s.still and s.fit == "pan" for s in rec.renders[0]["shots"])  # YouTube down: photos fill every shot
    assert all(c.startswith("https://commons.wikimedia.org/wiki/") for c in results[0]["credits"])

    _, rec = run_web(tmp_path / "b", FakeYouTube(fail=True), FakeCommons(per_query=0), stock=FakeStock(per_keyword=10))
    shots = rec.renders[0]["shots"]
    assert shots and all(s.path and Path(s.path).stem.startswith("kw") and not s.still for s in shots)
    assert all(s.fit == "cover" for s in shots)  # Pexels footage is already vertical

    _, rec = run_web(tmp_path / "c", FakeYouTube(fail=True), FakeCommons(per_query=0))
    assert all(s.lavfi and s.lavfi.startswith("gradients") for s in rec.renders[0]["shots"])


def test_web_background_needs_no_api_key(tmp_path):
    assert opts(background="web").background == "web"
    assert "web" in batch.BACKGROUNDS
