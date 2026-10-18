import pytest

from clipmaker.editing import (
    MAX_WORD_CHARS,
    EditError,
    clip_word_views,
    edited_words,
    load_words,
    max_clip_seconds,
    merge_word_edits,
    save_words,
    validate_range,
)
from clipmaker.subtitles import Word

WORDS = [
    Word("hola", 10.0, 10.5),
    Word("mundo.", 10.5, 11.0),
    Word("esto", 12.0, 12.4),
    Word("es", 12.4, 12.6),
    Word("genial", 12.6, 13.2),
    Word("fuera", 30.0, 30.5),
]


# -- range validation ---------------------------------------------------------------


def test_valid_range_passes():
    validate_range(10.0, 20.0, (0.0, 600.0), 90.0)


@pytest.mark.parametrize(
    ("start", "end", "fragment"),
    [
        (-1.0, 20.0, "inicio"),
        (20.0, 20.0, "antes del final"),
        (25.0, 20.0, "antes del final"),
        (10.0, 10.5, "al menos"),
        (0.0, 200.0, "máximo"),
        (590.0, 601.0, "duración del video"),
        (float("nan"), 20.0, "válidos"),
    ],
)
def test_invalid_ranges_raise_readable_spanish(start, end, fragment):
    with pytest.raises(EditError, match=fragment):
        validate_range(start, end, (0.0, 600.0), 90.0)


def test_range_must_stay_inside_a_processing_window():
    with pytest.raises(EditError, match="fuera del fragmento"):
        validate_range(95.0, 120.0, (100.0, 400.0), 90.0)


def test_unknown_bounds_only_checks_order_and_length():
    validate_range(1000.0, 1030.0, None, 90.0)


def test_max_clip_seconds_follows_options_but_keeps_longer_originals():
    assert max_clip_seconds("<30s", 20.0) == 30.0
    assert max_clip_seconds("<30s", 45.0) == 45.0
    assert max_clip_seconds("unknown", 10.0) == 180.0


# -- word edits ----------------------------------------------------------------------


def test_edited_words_keep_timings_and_filter_to_range():
    out = edited_words(WORDS, 10.2, 12.5, {1: "planeta.", 3: "es"})
    assert out == [Word("hola", 10.0, 10.5), Word("planeta.", 10.5, 11.0), Word("esto", 12.0, 12.4), Word("es", 12.4, 12.6)]


def test_empty_override_hides_the_word():
    assert [w.text for w in edited_words(WORDS, 10.0, 11.0, {0: ""})] == ["mundo."]


def test_merge_word_edits_validates_and_normalizes():
    merged = merge_word_edits(WORDS, {5: "afuera"}, {0: "  Hola   ", 2: "esto"}, 10.0, 13.2)
    # unchanged text drops the override, whitespace is collapsed, edits outside the range survive
    assert merged == {5: "afuera", 0: "Hola"}


def test_merge_word_edits_rejects_unknown_or_outside_words():
    with pytest.raises(EditError, match="no existe"):
        merge_word_edits(WORDS, {}, {99: "x"}, 10.0, 13.2)
    with pytest.raises(EditError, match="fuera del clip"):
        merge_word_edits(WORDS, {}, {5: "x"}, 10.0, 13.2)


def test_merge_word_edits_rejects_long_text():
    with pytest.raises(EditError, match=str(MAX_WORD_CHARS)):
        merge_word_edits(WORDS, {}, {0: "x" * (MAX_WORD_CHARS + 1)}, 10.0, 13.2)


def test_clip_word_views_show_overrides_and_originals():
    views = clip_word_views(WORDS, 12.0, 13.0, {3: "era"})
    assert views == [
        {"i": 2, "text": "esto", "original": "esto", "start": 12.0, "end": 12.4},
        {"i": 3, "text": "era", "original": "es", "start": 12.4, "end": 12.6},
        {"i": 4, "text": "genial", "original": "genial", "start": 12.6, "end": 13.2},
    ]


def test_words_file_round_trip(tmp_path):
    path = tmp_path / "words.json"
    assert load_words(path) is None
    save_words(path, WORDS, (0.0, 600.0))
    words, bounds = load_words(path)
    assert words == WORDS and bounds == (0.0, 600.0)
    save_words(path, WORDS, None)
    assert load_words(path)[1] is None


# -- runner: single-clip re-render -----------------------------------------------------

from clipmaker.web import runner as runner_mod  # noqa: E402


def edit_job(tmp_path):
    job_dir = tmp_path / "job"
    job_dir.mkdir()
    (job_dir / "01_a.mp4").write_bytes(b"original")
    (job_dir / "01_a.jpg").write_bytes(b"orig-thumb")
    save_words(job_dir / "words.json", WORDS, (0.0, 600.0))
    job = {
        "id": "abcabcabcabc",
        "source": {"type": "upload", "upload_id": "u1"},
        "options": {"clip_length": "auto", "caption_style": "mozi"},
        "clips": [{"title": "A", "score": 80, "hook": "", "start": 10.0, "end": 40.0, "duration": 30.0,
                   "video": "01_a.mp4", "thumbnail": "01_a.jpg", "word_edits": {"5": "afuera"}}],
    }  # fmt: skip
    return job, job_dir


def fake_source(monkeypatch, tmp_path):
    video = tmp_path / "source.mp4"
    video.write_bytes(b"src")
    monkeypatch.setattr(runner_mod, "resolve_source", lambda job, workdir, options: (video, tmp_path, 0.0))
    return video


def test_clip_edit_renders_to_temp_then_replaces_original(tmp_path, monkeypatch):
    job, job_dir = edit_job(tmp_path)
    video = fake_source(monkeypatch, tmp_path)
    calls = []

    def render(source, clip, words, mp4, options, source_offset=0.0):
        calls.append((source, clip.start, clip.end, [w.text for w in words], mp4.name))
        assert (job_dir / "01_a.mp4").read_bytes() == b"original"  # untouched while rendering
        mp4.write_bytes(b"edited")
        mp4.with_suffix(".ass").write_text("ass")
        return mp4

    progress = []
    fields = runner_mod.run_clip_edit(
        job, 1, {"start": 10.0, "end": 12.5, "words": {"1": "planeta."}}, lambda f, m="": progress.append(f),
        job_dir, tmp_path, thumbnail=lambda v, out, at=1.0: out.write_bytes(b"new-thumb"), render=render,
    )  # fmt: skip
    assert calls == [(video, 10.0, 12.5, ["hola", "planeta.", "esto", "es"], "01_a.editing.mp4")]
    assert (job_dir / "01_a.mp4").read_bytes() == b"edited"
    assert (job_dir / "01_a.jpg").read_bytes() == b"new-thumb"
    assert (job_dir / "01_a.ass").read_text() == "ass"
    assert not list(job_dir.glob("*.editing.*"))
    assert fields == {"start": 10.0, "end": 12.5, "duration": 2.5, "word_edits": {"1": "planeta.", "5": "afuera"}}
    assert progress == sorted(progress) and progress


def test_clip_edit_failure_keeps_original_output(tmp_path, monkeypatch):
    job, job_dir = edit_job(tmp_path)
    fake_source(monkeypatch, tmp_path)

    def render(source, clip, words, mp4, options, source_offset=0.0):
        mp4.write_bytes(b"half")
        raise RuntimeError("ffmpeg failed")

    with pytest.raises(RuntimeError, match="ffmpeg failed"):
        runner_mod.run_clip_edit(job, 1, {"start": 10.0, "end": 20.0, "words": {}}, lambda f, m="": None,
                                 job_dir, tmp_path, thumbnail=lambda *a, **k: None, render=render)  # fmt: skip
    assert (job_dir / "01_a.mp4").read_bytes() == b"original"
    assert not list(job_dir.glob("*.editing.*"))


def test_clip_edit_revalidates_against_source_bounds(tmp_path, monkeypatch):
    job, job_dir = edit_job(tmp_path)
    fake_source(monkeypatch, tmp_path)
    with pytest.raises(EditError, match="duración del video"):
        runner_mod.run_clip_edit(job, 1, {"start": 590.0, "end": 620.0, "words": {}}, lambda f, m="": None,
                                 job_dir, tmp_path, thumbnail=lambda *a, **k: None, render=lambda *a, **k: None)  # fmt: skip


def test_clip_edit_builds_word_cache_for_older_jobs(tmp_path, monkeypatch):
    job, job_dir = edit_job(tmp_path)
    (job_dir / "words.json").unlink()
    fake_source(monkeypatch, tmp_path)
    transcript = {"segments": [{"start": 10.0, "end": 11.0, "text": "hola mundo",
                                "words": [{"word": " hola", "start": 10.0, "end": 10.5},
                                          {"word": " mundo", "start": 10.5, "end": 11.0}]}]}  # fmt: skip
    monkeypatch.setattr(runner_mod, "prepare_transcript", lambda *a, **k: transcript)
    monkeypatch.setattr(runner_mod, "probe_video", lambda video: (1920, 1080, 30.0, 300.0))
    seen = []

    def render(source, clip, words, mp4, options, source_offset=0.0):
        seen.append([w.text for w in words])
        mp4.write_bytes(b"x")

    job["clips"][0]["word_edits"] = {}
    runner_mod.run_clip_edit(job, 1, {"start": 10.0, "end": 11.0, "words": {}}, lambda f, m="": None,
                             job_dir, tmp_path, thumbnail=lambda v, out, at=1.0: out.write_bytes(b"t"), render=render)  # fmt: skip
    assert seen == [["hola", "mundo"]]
    words, bounds = load_words(job_dir / "words.json")
    assert [w.text for w in words] == ["hola", "mundo"] and bounds == (0.0, 300.0)
