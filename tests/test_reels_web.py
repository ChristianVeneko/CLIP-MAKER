import io

from fastapi.testclient import TestClient

from clipmaker.web import app as web_app
from clipmaker.web.app import Services, Settings, create_app
from clipmaker.web.runner import run_reel_job


def fake_reels_runner(job, report, job_dir):
    report("script", 1.0, "scripts ready")
    report("reels", 0.5, "Reel 1/1: rendering")
    (job_dir / "reel_01.mp4").write_bytes(b"0" * 100)
    (job_dir / "reel_01.jpg").write_bytes(b"\xff\xd8jpeg")
    return [{"title": "Reel", "score": 0, "hook": "Hook", "start": 0.0, "end": 30.0, "duration": 30.0,
             "video": "reel_01.mp4", "thumbnail": "reel_01.jpg", "background": "stock",
             "credits": ["https://www.pexels.com/video/1/"]}]  # fmt: skip


def clips_runner(job, report, job_dir):
    (job_dir / "01_a.mp4").write_bytes(b"x")
    (job_dir / "01_a.jpg").write_bytes(b"x")
    return [{"title": "A", "score": 90, "hook": "", "start": 0, "end": 5, "duration": 5,
             "video": "01_a.mp4", "thumbnail": "01_a.jpg"}]  # fmt: skip


def make_client(tmp_path, api_key=True, pexels=True, reels_runner=fake_reels_runner):
    services = Services(
        probe_url=lambda url: {},
        probe_file=lambda path: {"duration": 8.0, "width": 1080, "height": 1920},
        make_thumbnail=lambda video, out, at=1.0: out.write_bytes(b"t"),
        runner=clips_runner, reels_runner=reels_runner,
        has_api_key=lambda: api_key, has_pexels_key=lambda: pexels,
    )  # fmt: skip
    settings = Settings(workdir=tmp_path / "work", output_dir=tmp_path / "out", web_dist=None)
    app = create_app(settings, services)
    return TestClient(app), app


def upload(client, path, name, data=b"data"):
    return client.post(path, files={"file": (name, io.BytesIO(data), "application/octet-stream")})


def test_reels_config_reports_keys_and_limits(tmp_path):
    cfg = make_client(tmp_path, pexels=False)[0].get("/api/reels/config").json()
    assert cfg["openai_key_present"] is True and cfg["pexels_key_present"] is False
    assert "coral" in cfg["voices"] and cfg["default_voice"] in cfg["voices"]
    assert cfg["backgrounds"] == ["web", "stock", "uploads", "solid", "gradient"]
    assert cfg["max_count"] == 10 and cfg["topic_max"] == 200
    assert "PEXELS" not in str(cfg.values())  # flags only, never key material


def test_reel_job_lifecycle_uses_reels_runner_and_its_own_list(tmp_path):
    client, app = make_client(tmp_path)
    r = client.post("/api/reels", json={"topic": "datos del espacio", "count": 1, "background": "stock"})
    assert r.status_code == 200, r.text
    jid = r.json()["id"]
    assert r.json()["kind"] == "reels" and [s["id"] for s in r.json()["stages"]] == ["script", "reels"]
    app.state.worker.wait_idle()
    job = client.get(f"/api/jobs/{jid}").json()
    assert job["status"] == "done" and job["clips"][0]["credits"] == ["https://www.pexels.com/video/1/"]
    assert client.get(job["clips"][0]["video_url"]).status_code == 200
    assert [j["id"] for j in client.get("/api/reels").json()] == [jid]
    assert client.get("/api/jobs").json() == []


def test_existing_clip_jobs_behave_as_before(tmp_path):
    client, app = make_client(tmp_path)
    r = client.post("/api/jobs", json={"source": {"type": "url", "url": "https://youtu.be/abc"}})
    assert r.status_code == 200
    body = r.json()
    assert [s["id"] for s in body["stages"]] == ["download", "transcribe", "select", "render"]
    app.state.worker.wait_idle()
    job = client.get(f"/api/jobs/{body['id']}").json()
    assert job["status"] == "done" and job["clips"][0]["title"] == "A" and "credits" not in job["clips"][0]
    assert [j["id"] for j in client.get("/api/jobs").json()] == [body["id"]]
    assert client.get("/api/reels").json() == []


def test_create_reels_validation(tmp_path):
    client, _ = make_client(tmp_path)
    post = lambda body: client.post("/api/reels", json={"topic": "datos del espacio", **body})  # noqa: E731
    assert post({"topic": "x"}).status_code == 422
    assert post({"count": 0}).status_code == 422
    assert post({"count": 11}).status_code == 422
    assert post({"voice": "darth"}).status_code == 422
    assert post({"background": "uploads"}).status_code == 422  # no clips
    assert post({"background": "uploads", "clip_upload_ids": ["abcabcabcabc"]}).status_code == 422
    assert post({"music_upload_id": "../../etc"}).status_code == 422
    assert client.post("/api/reels", json={"topic": "y" * 501}).status_code == 422


def test_create_reels_requires_openai_and_pexels_for_stock(tmp_path):
    no_ai, _ = make_client(tmp_path / "a", api_key=False)
    r = no_ai.post("/api/reels", json={"topic": "datos del espacio"})
    assert r.status_code == 422 and "OPENAI_API_KEY" in r.json()["detail"]
    no_px, _ = make_client(tmp_path / "b", pexels=False)
    r = no_px.post("/api/reels", json={"topic": "datos del espacio", "background": "stock"})
    assert r.status_code == 422 and "PEXELS_API_KEY" in r.json()["detail"]
    assert no_px.post("/api/reels", json={"topic": "datos del espacio", "background": "gradient"}).status_code == 200
    assert no_px.post("/api/reels", json={"topic": "datos del espacio", "background": "web"}).status_code == 200


def test_reel_uploads_feed_the_job_options(tmp_path):
    client, app = make_client(tmp_path)
    clip = upload(client, "/api/reels/uploads/clip", "b-roll.mp4").json()
    music = upload(client, "/api/reels/uploads/music", "song.mp3").json()
    assert clip["filename"] == "b-roll.mp4" and clip["duration"] == 8.0
    r = client.post("/api/reels", json={"topic": "datos del espacio", "background": "uploads",
                                        "clip_upload_ids": [clip["id"]], "music_upload_id": music["id"]})  # fmt: skip
    assert r.status_code == 200, r.text
    opts = app.state.store.get(r.json()["id"])["options"]
    assert opts["clip_paths"][0].endswith(f"{clip['id']}/clip.mp4")
    assert opts["music_path"].endswith(f"{music['id']}/music.mp3")


def test_reel_uploads_reject_bad_types_and_oversize(tmp_path, monkeypatch):
    client, _ = make_client(tmp_path)
    assert upload(client, "/api/reels/uploads/clip", "x.exe").status_code == 400
    assert upload(client, "/api/reels/uploads/music", "x.txt").status_code == 400
    monkeypatch.setattr(web_app, "MAX_MUSIC_BYTES", 10)  # read at request time
    client, _ = make_client(tmp_path / "small")
    r = upload(client, "/api/reels/uploads/music", "big.mp3", b"x" * 2048)
    assert r.status_code == 413
    assert not list((tmp_path / "small" / "work" / "uploads").glob("*/music.mp3"))


def test_failed_reel_job_can_be_retried_and_keeps_kind(tmp_path):
    calls = []

    def flaky(job, report, job_dir):
        calls.append(job["id"])
        if len(calls) == 1:
            raise RuntimeError("ffmpeg died")
        return fake_reels_runner(job, report, job_dir)

    client, app = make_client(tmp_path, reels_runner=flaky)
    jid = client.post("/api/reels", json={"topic": "datos del espacio"}).json()["id"]
    app.state.worker.wait_idle()
    assert client.get(f"/api/jobs/{jid}").json()["status"] == "failed"
    r = client.post(f"/api/jobs/{jid}/retry")
    assert r.status_code == 200 and [s["id"] for s in r.json()["stages"]] == ["script", "reels"]
    app.state.worker.wait_idle()
    assert client.get(f"/api/jobs/{jid}").json()["status"] == "done" and calls == [jid, jid]


def test_run_reel_job_wires_options_and_cache_dir(tmp_path, monkeypatch):
    seen = {}

    def fake_run_batch(options, job_dir, cache_dir, deps, report):
        seen.update(topic=options.topic, cache=cache_dir, deps=deps)
        return []

    monkeypatch.setattr("clipmaker.reels.batch.run_batch", fake_run_batch)
    monkeypatch.setenv("PEXELS_API_KEY", "k")
    factory_args = []
    job = {"options": {"topic": "datos del espacio", "background": "stock"}}
    run_reel_job(job, lambda *a: None, tmp_path / "job", tmp_path / "work",
                 deps_factory=lambda model, key: factory_args.append((model, key)) or "deps")  # fmt: skip
    assert seen["topic"] == "datos del espacio" and seen["cache"] == tmp_path / "work" / "reels" / "stock"
    assert factory_args[0][1] == "k" and seen["deps"] == "deps"
