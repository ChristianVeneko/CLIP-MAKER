from clipmaker.web.store import JobStore
from clipmaker.web.worker import JobWorker


def new_job(store):
    return store.create(source={"type": "url", "url": "u"}, options={}, has_download=True, has_transcribe=True)


def test_worker_runs_job_to_done(tmp_path):
    store = JobStore(tmp_path)

    def runner(job, report):
        report("download", 1.0, "d")
        report("render", 0.5, "clip 1/2")
        return [{"title": "A", "video": "01_a.mp4"}]

    worker = JobWorker(store, runner)
    worker.start()
    job = new_job(store)
    worker.submit(job["id"])
    worker.wait_idle()
    cur = store.get(job["id"])
    assert cur["status"] == "done" and cur["clips"][0]["title"] == "A"
    worker.stop()


def test_worker_marks_failure_with_message(tmp_path):
    store = JobStore(tmp_path)

    def runner(job, report):
        raise RuntimeError("yt-dlp could not download")

    worker = JobWorker(store, runner)
    worker.start()
    job = new_job(store)
    worker.submit(job["id"])
    worker.wait_idle()
    cur = store.get(job["id"])
    assert cur["status"] == "failed" and "yt-dlp could not download" in cur["error"]
    worker.stop()


def test_worker_processes_queue_in_order_one_at_a_time(tmp_path):
    store = JobStore(tmp_path)
    order, active = [], []

    def runner(job, report):
        active.append(1)
        assert len(active) == 1
        order.append(job["id"])
        active.pop()
        return []

    worker = JobWorker(store, runner)
    worker.start()
    jobs = [new_job(store) for _ in range(3)]
    for j in jobs:
        worker.submit(j["id"])
    worker.wait_idle()
    assert order == [j["id"] for j in jobs]
    assert all(store.get(j["id"])["status"] == "done" for j in jobs)
    worker.stop()


def test_worker_survives_failure_and_continues(tmp_path):
    store = JobStore(tmp_path)

    def runner(job, report):
        if job["options"].get("boom"):
            raise ValueError("bad")
        return []

    worker = JobWorker(store, runner)
    worker.start()
    a = store.create(source={}, options={"boom": True}, has_download=True, has_transcribe=True)
    b = new_job(store)
    worker.submit(a["id"])
    worker.submit(b["id"])
    worker.wait_idle()
    assert store.get(a["id"])["status"] == "failed"
    assert store.get(b["id"])["status"] == "done"
    worker.stop()


def test_worker_stores_friendly_message_for_openai_errors(tmp_path):
    import httpx
    import openai

    store = JobStore(tmp_path)

    def runner(job, report):
        req = httpx.Request("POST", "https://api.openai.com/v1/x")
        raise openai.PermissionDeniedError(
            "Error code: 403", response=httpx.Response(403, request=req),
            body={"code": "unsupported_country_region_territory"},
        )

    worker = JobWorker(store, runner)
    worker.start()
    job = new_job(store)
    worker.submit(job["id"])
    worker.wait_idle()
    worker.stop()
    assert "VPN" in store.get(job["id"])["error"]


def test_worker_runs_clip_edit_and_reports_progress(tmp_path):
    store = JobStore(tmp_path)
    seen = []

    def editor(job, index, request, report):
        report(0.5, "Renderizando")
        seen.append((index, request, store.get(job["id"])["clips"][0]["edit"]["status"]))
        return {"start": 1.0, "end": 5.0, "duration": 4.0, "word_edits": {}}

    worker = JobWorker(store, lambda job, report: [{"title": "A", "start": 0.0, "end": 9.0, "video": "01_a.mp4"}], editor)
    worker.start()
    job = new_job(store)
    worker.submit(job["id"])
    worker.wait_idle()
    assert store.begin_clip_edit(job["id"], 1, {"start": 1.0, "end": 5.0, "words": {}})
    worker.submit_clip_edit(job["id"], 1)
    worker.wait_idle()
    clip = store.get(job["id"])["clips"][0]
    assert seen == [(1, {"start": 1.0, "end": 5.0, "words": {}}, "running")]
    assert clip["edit"]["status"] == "done" and (clip["start"], clip["end"]) == (1.0, 5.0)
    worker.stop()


def test_worker_marks_clip_edit_failure_without_touching_the_job(tmp_path):
    store = JobStore(tmp_path)

    def editor(job, index, request, report):
        raise RuntimeError("ffmpeg exploded")

    worker = JobWorker(store, lambda job, report: [{"title": "A", "start": 0.0, "end": 9.0, "video": "01_a.mp4"}], editor)
    worker.start()
    job = new_job(store)
    worker.submit(job["id"])
    worker.wait_idle()
    store.begin_clip_edit(job["id"], 1, {"start": 1.0, "end": 5.0, "words": {}})
    worker.submit_clip_edit(job["id"], 1)
    worker.wait_idle()
    cur = store.get(job["id"])
    assert cur["status"] == "done" and cur["clips"][0]["edit"]["status"] == "failed"
    assert "ffmpeg exploded" in cur["clips"][0]["edit"]["error"]
    worker.stop()
