import json

from clipmaker.web.store import JobStore


def make(store, **kw):
    return store.create(
        source={"type": "url", "url": "https://youtu.be/x", "title": "T"},
        options={"max_clips": 3},
        has_download=True, has_transcribe=True, **kw,
    )


def test_create_and_get(tmp_path):
    store = JobStore(tmp_path)
    job = make(store)
    assert job["status"] == "queued" and job["percent"] == 0
    assert store.get(job["id"])["options"] == {"max_clips": 3}
    assert (tmp_path / job["id"] / "job.json").exists()


def test_transitions_running_progress_done(tmp_path):
    store = JobStore(tmp_path)
    job = make(store)
    store.mark_running(job["id"])
    store.report(job["id"], "transcribe", 0.5, "working")
    cur = store.get(job["id"])
    assert cur["status"] == "running" and cur["stage"] == "transcribe" and cur["message"] == "working"
    statuses = {s["id"]: s["status"] for s in cur["stages"]}
    assert statuses == {"download": "done", "transcribe": "running", "select": "pending", "render": "pending"}
    assert 0 < cur["percent"] < 100
    clips = [{"title": "A", "score": 80, "video": "01_a.mp4"}]
    store.mark_done(job["id"], clips)
    done = store.get(job["id"])
    assert done["status"] == "done" and done["percent"] == 100
    assert all(s["status"] in ("done", "skipped") for s in done["stages"])
    assert done["clips"] == clips and done["finished_at"]


def test_mark_failed_keeps_message(tmp_path):
    store = JobStore(tmp_path)
    job = make(store)
    store.mark_running(job["id"])
    store.mark_failed(job["id"], "boom: yt-dlp failed")
    cur = store.get(job["id"])
    assert cur["status"] == "failed" and cur["error"] == "boom: yt-dlp failed"


def test_percent_never_decreases(tmp_path):
    store = JobStore(tmp_path)
    job = make(store)
    store.mark_running(job["id"])
    store.report(job["id"], "select", 0.5, "")
    p = store.get(job["id"])["percent"]
    store.report(job["id"], "select", 0.1, "")
    assert store.get(job["id"])["percent"] >= p


def test_list_newest_first_and_survives_restart(tmp_path):
    store = JobStore(tmp_path)
    a = make(store)
    b = make(store)
    store.mark_running(a["id"])
    store.mark_done(a["id"], [])
    reloaded = JobStore(tmp_path)
    ids = [j["id"] for j in reloaded.list()]
    assert set(ids) == {a["id"], b["id"]}
    assert ids[0] == b["id"]
    assert reloaded.get(a["id"])["status"] == "done"


def test_unfinished_jobs_fail_after_restart(tmp_path):
    store = JobStore(tmp_path)
    a = make(store)
    b = make(store)
    store.mark_running(b["id"])
    reloaded = JobStore(tmp_path)
    for jid in (a["id"], b["id"]):
        job = reloaded.get(jid)
        assert job["status"] == "failed" and "restart" in job["error"].lower()


def test_corrupt_job_file_is_ignored(tmp_path):
    (tmp_path / "abc123abc123").mkdir()
    (tmp_path / "abc123abc123" / "job.json").write_text("{not json")
    assert JobStore(tmp_path).list() == []


def test_get_unknown_returns_none(tmp_path):
    assert JobStore(tmp_path).get("nope") is None
    assert JobStore(tmp_path).get("../etc") is None


def test_json_is_valid_on_disk(tmp_path):
    store = JobStore(tmp_path)
    job = make(store)
    data = json.loads((tmp_path / job["id"] / "job.json").read_text())
    assert data["id"] == job["id"]


def test_retry_resets_failed_job_keeping_id(tmp_path):
    store = JobStore(tmp_path)
    job = make(store)
    store.mark_running(job["id"])
    store.report(job["id"], "select", 0.0)
    store.mark_failed(job["id"], "boom")
    assert store.retry(job["id"]) is True
    j = store.get(job["id"])
    assert j["status"] == "queued" and j["error"] is None and j["finished_at"] is None
    assert j["percent"] == 0 and j["stage"] is None
    assert [s["status"] for s in j["stages"]] == ["pending"] * 4


def test_retry_only_failed_jobs(tmp_path):
    store = JobStore(tmp_path)
    job = make(store)
    assert store.retry(job["id"]) is False
    assert store.retry("aaaaaaaaaaaa") is False


# -- clip edits ------------------------------------------------------------------------


def done_job(store):
    job = make(store)
    store.mark_running(job["id"])
    store.mark_done(job["id"], [{"title": "A", "start": 10.0, "end": 40.0, "duration": 30.0, "video": "01_a.mp4"}])
    return job["id"]


def test_clip_edit_lifecycle_updates_the_clip(tmp_path):
    store = JobStore(tmp_path)
    jid = done_job(store)
    request = {"start": 12.0, "end": 30.0, "words": {"3": "hola"}}
    assert store.begin_clip_edit(jid, 1, request) is True
    clip = store.get(jid)["clips"][0]
    assert clip["edit"]["status"] == "queued" and clip["edit"]["request"] == request
    assert store.begin_clip_edit(jid, 1, request) is False  # one edit at a time per clip
    store.report_clip_edit(jid, 1, 0.5, "Renderizando")
    assert store.get(jid)["clips"][0]["edit"]["percent"] == 50
    store.finish_clip_edit(jid, 1, {"start": 12.0, "end": 30.0, "duration": 18.0, "word_edits": {"3": "hola"}})
    job = JobStore(tmp_path).get(jid)  # persisted: a reload shows the edited clip
    clip = job["clips"][0]
    assert (clip["start"], clip["end"], clip["duration"], clip["version"]) == (12.0, 30.0, 18.0, 1)
    assert clip["word_edits"] == {"3": "hola"} and clip["edit"]["status"] == "done"
    assert "request" not in clip["edit"]
    assert job["status"] == "done" and job["percent"] == 100


def test_clip_edit_failure_keeps_the_clip(tmp_path):
    store = JobStore(tmp_path)
    jid = done_job(store)
    store.begin_clip_edit(jid, 1, {"start": 12.0, "end": 30.0, "words": {}})
    store.fail_clip_edit(jid, 1, "ffmpeg falló")
    clip = store.get(jid)["clips"][0]
    assert clip["edit"]["status"] == "failed" and clip["edit"]["error"] == "ffmpeg falló"
    assert (clip["start"], clip["end"]) == (10.0, 40.0) and "version" not in clip
    assert store.begin_clip_edit(jid, 1, {"start": 1.0, "end": 9.0, "words": {}}) is True


def test_clip_edit_requires_a_finished_job_and_a_real_clip(tmp_path):
    store = JobStore(tmp_path)
    queued = make(store)["id"]
    assert store.begin_clip_edit(queued, 1, {}) is False
    jid = done_job(store)
    assert store.begin_clip_edit(jid, 2, {}) is False
    assert store.begin_clip_edit(jid, 0, {}) is False
    assert store.begin_clip_edit("aaaaaaaaaaaa", 1, {}) is False


def test_unfinished_clip_edit_fails_after_restart(tmp_path):
    store = JobStore(tmp_path)
    jid = done_job(store)
    store.begin_clip_edit(jid, 1, {"start": 12.0, "end": 30.0, "words": {}})
    edit = JobStore(tmp_path).get(jid)["clips"][0]["edit"]
    assert edit["status"] == "failed" and "reinici" in edit["error"]
