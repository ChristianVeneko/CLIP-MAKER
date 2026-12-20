import pytest
from fastapi.testclient import TestClient

from clipmaker.web.app import Services, Settings, create_app

URL_SOURCE = {"type": "url", "url": "https://youtu.be/abc"}


def fake_runner(job, report, job_dir):
    report("download", 1.0, "downloaded")
    report("render", 0.5, "clip 1/1")
    (job_dir / "01_hello.mp4").write_bytes(b"0123456789" * 100)
    (job_dir / "01_hello.jpg").write_bytes(b"\xff\xd8jpeg")
    return [{"title": "Hello", "score": 91, "hook": "Because", "start": 10.0, "end": 55.0,
             "duration": 45.0, "video": "01_hello.mp4", "thumbnail": "01_hello.jpg"}]  # fmt: skip


def failing_runner(job, report, job_dir):
    raise RuntimeError("yt-dlp could not download the video")


def make_client(tmp_path, runner=fake_runner, api_key=True):
    (tmp_path / "secret.txt").write_text("top secret")
    services = Services(
        probe_url=lambda url: {"id": "abc", "title": "A talk", "duration": 600.0, "thumbnail": "https://img/x.jpg"},
        probe_file=lambda path: {"duration": 42.0, "width": 1920, "height": 1080},
        make_thumbnail=lambda video, out, at=1.0: out.write_bytes(b"\xff\xd8thumb"),
        runner=runner,
        has_api_key=lambda: api_key,
    )
    settings = Settings(workdir=tmp_path / "work", output_dir=tmp_path / "out", web_dist=None)
    app = create_app(settings, services)
    return TestClient(app), app


def run_job(client, app, body):
    r = client.post("/api/jobs", json=body)
    assert r.status_code == 200, r.text
    app.state.worker.wait_idle()
    return r.json()["id"]


def test_config(tmp_path):
    client, _ = make_client(tmp_path)
    cfg = client.get("/api/config").json()
    assert cfg["openai_key_present"] is True
    assert set(cfg["models"]) == {"powerful", "light"}
    ids = [p["id"] for p in cfg["caption_presets"]]
    assert "mozi" in ids and "none" in ids
    mozi = next(p for p in cfg["caption_presets"] if p["id"] == "mozi")
    assert mozi["font_url"].startswith("/api/fonts/") and mozi["colors"]["active"]
    assert "podcast" in cfg["genres"] and "auto" in cfg["clip_lengths"]
    assert cfg["aspect_ratios"] == ["9:16", "1:1", "4:5", "16:9"]
    assert cfg["languages"][0]["code"] == "auto" and any(x["code"] == "es" for x in cfg["languages"])
    assert make_client(tmp_path, api_key=False)[0].get("/api/config").json()["openai_key_present"] is False


def test_fonts_served_only_from_catalog(tmp_path):
    client, _ = make_client(tmp_path)
    ok = client.get("/api/fonts/Montserrat-Black.ttf")
    assert ok.status_code == 200 and len(ok.content) > 1000
    assert client.get("/api/fonts/OFL-anton.txt").status_code == 404
    assert client.get("/api/fonts/..%2F..%2Fpyproject.toml").status_code == 404


def test_probe(tmp_path):
    client, _ = make_client(tmp_path)
    r = client.post("/api/probe", json={"url": "https://youtu.be/abc"})
    assert r.status_code == 200 and r.json()["title"] == "A talk" and r.json()["duration"] == 600.0


def test_probe_error_is_readable(tmp_path):
    client, app = make_client(tmp_path)
    app.state.services.probe_url = lambda url: (_ for _ in ()).throw(RuntimeError("Unsupported URL"))
    r = client.post("/api/probe", json={"url": "nope"})
    assert r.status_code == 400 and "Unsupported URL" in r.json()["detail"]


def test_upload_video_and_srt(tmp_path):
    client, _ = make_client(tmp_path)
    r = client.post("/api/uploads/video", files={"file": ("my talk.mp4", b"video-bytes", "video/mp4")})
    assert r.status_code == 200
    up = r.json()
    assert up["title"] == "my talk.mp4" and up["duration"] == 42.0 and up["thumbnail"].endswith(f"{up['id']}/thumbnail")
    assert client.get(up["thumbnail"]).status_code == 200
    s = client.post("/api/uploads/srt", files={"file": ("subs.srt", b"1\n00:00:01,000 --> 00:00:02,000\nhi\n", "text/plain")})
    assert s.status_code == 200 and s.json()["filename"] == "subs.srt"


def test_upload_rejects_bad_extension(tmp_path):
    client, _ = make_client(tmp_path)
    assert client.post("/api/uploads/video", files={"file": ("x.exe", b"x", "application/octet-stream")}).status_code == 400
    assert client.post("/api/uploads/srt", files={"file": ("x.txt", b"x", "text/plain")}).status_code == 400


def test_create_job_validation(tmp_path):
    client, _ = make_client(tmp_path)
    assert client.post("/api/jobs", json={"source": URL_SOURCE, "caption_style": "nope"}).status_code == 422
    assert client.post("/api/jobs", json={"source": {"type": "upload", "upload_id": "abcabcabcabc"}}).status_code == 400


def test_create_job_without_key_needs_ranges(tmp_path):
    client, app = make_client(tmp_path, api_key=False)
    r = client.post("/api/jobs", json={"source": URL_SOURCE, "specific_moments": "the funny part"})
    assert r.status_code == 422 and "OPENAI_API_KEY" in r.json()["detail"]
    ok = client.post("/api/jobs", json={"source": URL_SOURCE, "specific_moments": "10:40-11:35"})
    assert ok.status_code == 200
    app.state.worker.wait_idle()


def test_job_lifecycle_and_clips(tmp_path):
    client, app = make_client(tmp_path)
    jid = run_job(client, app, {"source": URL_SOURCE, "caption_style": "mozi", "auto_zoom": True, "aspect_ratio": "9:16"})
    job = client.get(f"/api/jobs/{jid}").json()
    assert job["status"] == "done" and job["percent"] == 100
    assert job["options"]["caption_style"] == "mozi" and job["options"]["auto_zoom"] is True
    clips = client.get(f"/api/jobs/{jid}/clips").json()
    assert len(clips) == 1
    c = clips[0]
    assert (c["title"], c["score"], c["hook"], c["duration"]) == ("Hello", 91, "Because", 45.0)
    v = client.get(c["video_url"])
    assert v.status_code == 200 and v.headers["content-type"].startswith("video/mp4")
    assert client.get(c["thumbnail_url"]).status_code == 200
    d = client.get(c["download_url"])
    assert d.status_code == 200 and "attachment" in d.headers["content-disposition"]
    assert [j["id"] for j in client.get("/api/jobs").json()] == [jid]


def test_media_supports_range_requests(tmp_path):
    client, app = make_client(tmp_path)
    jid = run_job(client, app, {"source": URL_SOURCE})
    r = client.get(f"/api/jobs/{jid}/media/01_hello.mp4", headers={"Range": "bytes=0-9"})
    assert r.status_code == 206 and len(r.content) == 10


def test_failed_job_surfaces_message(tmp_path):
    client, app = make_client(tmp_path, runner=failing_runner)
    jid = run_job(client, app, {"source": URL_SOURCE})
    job = client.get(f"/api/jobs/{jid}").json()
    assert job["status"] == "failed" and "yt-dlp could not download" in job["error"]


def test_unknown_job_404(tmp_path):
    client, _ = make_client(tmp_path)
    assert client.get("/api/jobs/aaaaaaaaaaaa").status_code == 404
    assert client.get("/api/jobs/aaaaaaaaaaaa/clips").status_code == 404


@pytest.mark.parametrize(
    "name",
    ["../job.json", "..%2Fjob.json", "%2e%2e%2f%2e%2e%2fsecret.txt", "/etc/passwd", "job.json", "..%5Cjob.json", "01_hello.mp4%00.jpg"],
)
def test_media_blocks_traversal_and_non_media(tmp_path, name):
    client, app = make_client(tmp_path)
    jid = run_job(client, app, {"source": URL_SOURCE})
    r = client.get(f"/api/jobs/{jid}/media/{name}")
    assert r.status_code in (404, 400)
    assert b"top secret" not in r.content


def test_media_rejects_bad_job_id(tmp_path):
    client, _ = make_client(tmp_path)
    assert client.get("/api/jobs/..%2F..%2Fout/media/x.mp4").status_code == 404
    assert client.get("/api/uploads/..%2F/thumbnail").status_code == 404


def test_finished_jobs_survive_restart(tmp_path):
    client, app = make_client(tmp_path)
    jid = run_job(client, app, {"source": URL_SOURCE})
    client2, _ = make_client(tmp_path)
    assert client2.get(f"/api/jobs/{jid}").json()["status"] == "done"
    assert len(client2.get(f"/api/jobs/{jid}/clips").json()) == 1


def test_spa_fallback_serves_index_when_built(tmp_path):
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<html>app</html>")
    (dist / "assets" / "a.js").write_text("console.log(1)")
    settings = Settings(workdir=tmp_path / "w", output_dir=tmp_path / "o", web_dist=dist)
    client = TestClient(create_app(settings, Services(has_api_key=lambda: True)))
    assert "app" in client.get("/").text
    assert client.get("/assets/a.js").status_code == 200
    assert "app" in client.get("/some/route").text
    assert client.get("/api/nothing").status_code == 404


def test_retry_failed_job_requeues_same_job(tmp_path):
    calls = []

    def flaky(job, report, job_dir):
        calls.append(job["id"])
        if len(calls) == 1:
            raise RuntimeError("temporary")
        return fake_runner(job, report, job_dir)

    client, app = make_client(tmp_path, runner=flaky)
    jid = run_job(client, app, {"source": URL_SOURCE})
    assert client.get(f"/api/jobs/{jid}").json()["status"] == "failed"
    r = client.post(f"/api/jobs/{jid}/retry")
    assert r.status_code == 200 and r.json()["id"] == jid and r.json()["status"] == "queued"
    app.state.worker.wait_idle()
    job = client.get(f"/api/jobs/{jid}").json()
    assert job["status"] == "done" and job["error"] is None and len(job["clips"]) == 1
    assert calls == [jid, jid] and len(client.get("/api/jobs").json()) == 1


def test_retry_rejects_non_failed_and_unknown(tmp_path):
    client, app = make_client(tmp_path)
    jid = run_job(client, app, {"source": URL_SOURCE})
    assert client.post(f"/api/jobs/{jid}/retry").status_code == 409
    assert client.post("/api/jobs/aaaaaaaaaaaa/retry").status_code == 404


def test_probe_passes_platform_fields_through(tmp_path):
    client, app = make_client(tmp_path)
    app.state.services.probe_url = lambda url: {
        "id": "s", "title": "C", "duration": 27.0, "thumbnail": "", "platform": "twitch", "kind": "clip", "uploader": "x",
    }
    body = client.post("/api/probe", json={"url": "https://clips.twitch.tv/s"}).json()
    assert body["platform"] == "twitch" and body["kind"] == "clip" and body["uploader"] == "x"


def test_probe_rejects_live_streams_before_probing(tmp_path):
    client, app = make_client(tmp_path)
    app.state.services.probe_url = lambda url: (_ for _ in ()).throw(AssertionError("must not probe"))
    r = client.post("/api/probe", json={"url": "https://www.twitch.tv/ibai"})
    assert r.status_code == 400 and "directo" in r.json()["detail"]


def test_create_job_rejects_live_stream_url(tmp_path):
    client, _ = make_client(tmp_path)
    r = client.post("/api/jobs", json={"source": {"type": "url", "url": "https://kick.com/westcol"}})
    assert r.status_code == 422 and "directo" in r.json()["detail"]



# -- OpenAI key settings ----------------------------------------------------------
KEY = "sk-test-1234567890abcd"


def key_client(tmp_path):
    settings = Settings(
        workdir=tmp_path / "work", output_dir=tmp_path / "out", web_dist=None,
        settings_file=tmp_path / "home" / "settings.json",
    )  # fmt: skip
    return TestClient(create_app(settings, Services(runner=fake_runner))), settings


def test_save_key_applies_to_env_and_never_leaks(tmp_path):
    import os
    import stat

    client, settings = key_client(tmp_path)
    assert client.get("/api/config").json()["openai_key_present"] is False
    r = client.put("/api/settings/openai-key", json={"key": f"  {KEY} "})
    assert r.status_code == 200
    assert r.json() == {"openai_key_present": True, "openai_key_hint": "…abcd"}
    assert os.environ["OPENAI_API_KEY"] == KEY
    assert stat.S_IMODE(settings.settings_file.stat().st_mode) == 0o600
    cfg = client.get("/api/config")
    assert cfg.json()["openai_key_present"] is True and cfg.json()["openai_key_hint"] == "…abcd"
    assert KEY not in cfg.text and KEY not in r.text


def test_save_key_rejects_bad_format(tmp_path):
    client, settings = key_client(tmp_path)
    for bad in ["", "   ", "not-a-key"]:
        r = client.put("/api/settings/openai-key", json={"key": bad})
        assert r.status_code == 400
        assert bad.strip() == "" or bad not in r.text
    assert not settings.settings_file.exists()


def test_delete_key_clears_file_and_env(tmp_path):
    import os

    client, settings = key_client(tmp_path)
    client.put("/api/settings/openai-key", json={"key": KEY})
    r = client.delete("/api/settings/openai-key")
    assert r.status_code == 200
    assert r.json() == {"openai_key_present": False, "openai_key_hint": ""}
    assert "OPENAI_API_KEY" not in os.environ
    assert client.get("/api/config").json()["openai_key_present"] is False
    assert client.delete("/api/settings/openai-key").status_code == 200


def test_saved_key_is_loaded_on_startup(tmp_path):
    import os

    client, settings = key_client(tmp_path)
    client.put("/api/settings/openai-key", json={"key": KEY})
    del os.environ["OPENAI_API_KEY"]
    restarted = TestClient(create_app(settings, Services(runner=fake_runner)))
    assert os.environ["OPENAI_API_KEY"] == KEY
    assert restarted.get("/api/config").json()["openai_key_present"] is True


# -- clip editor ---------------------------------------------------------------------------


def runner_with_words(job, report, job_dir):
    from clipmaker.editing import save_words
    from clipmaker.subtitles import Word

    words = [Word("hola", 10.0, 10.5), Word("mundo.", 10.5, 11.0), Word("adiós", 54.0, 54.5), Word("tarde", 70.0, 71.0)]
    save_words(job_dir / "words.json", words, (0.0, 600.0))
    return fake_runner(job, report, job_dir)


def make_editor_client(tmp_path, editor=None):
    calls = []

    def default_editor(job, index, request, report, job_dir):
        calls.append((job["id"], index, request))
        report(0.5, "Renderizando el clip")
        (job_dir / "01_hello.mp4").write_bytes(b"edited")
        return {"start": request["start"], "end": request["end"], "duration": round(request["end"] - request["start"], 2),
                "word_edits": request["words"]}  # fmt: skip

    client, app = make_client(tmp_path, runner=runner_with_words)
    app.state.services.clip_editor = editor or default_editor
    jid = run_job(client, app, {"source": URL_SOURCE})
    return client, app, jid, calls


def test_clip_words_endpoint_lists_words_in_range(tmp_path):
    client, app, jid, _ = make_editor_client(tmp_path)
    r = client.get(f"/api/jobs/{jid}/clips/1/words")
    assert r.status_code == 200
    body = r.json()
    assert body["available"] is True and body["bounds"] == [0.0, 600.0]
    assert body["min_duration"] == 1.0 and body["max_duration"] == 90.0
    assert [w["text"] for w in body["words"]] == ["hola", "mundo.", "adiós"]
    wider = client.get(f"/api/jobs/{jid}/clips/1/words", params={"start": 50, "end": 75}).json()
    assert [(w["i"], w["text"]) for w in wider["words"]] == [(2, "adiós"), (3, "tarde")]
    assert client.get(f"/api/jobs/{jid}/clips/9/words").status_code == 404


def test_image_suggestions_are_anchored_to_the_requested_transcript(tmp_path):
    from clipmaker.clip_images import ImageMention

    client, app, jid, _ = make_editor_client(tmp_path)

    def suggest(words, model):
        assert [(w["i"], w["text"]) for w in words] == [(0, "hola"), (1, "Anuel AA.")]
        return [
            ImageMention(word_index=1, query="Anuel AA foto de concierto"),
            ImageMention(word_index=3, query="Fuera del recorte"),
        ]

    app.state.services.image_mentions = suggest
    root = f"/api/jobs/{jid}/clips/1"
    res = client.post(root + "/image-suggestions",
                      json={"start": 10, "end": 12, "words": [{"i": 1, "text": "Anuel AA."}]})
    assert res.status_code == 200, res.text
    assert res.json() == [{"start": 10.5, "end": 12, "query": "Anuel AA foto de concierto", "image": None}]
    assert "image_slots" not in client.get(f"/api/jobs/{jid}").json()["clips"][0]
    app.state.services.has_api_key = lambda: False
    assert client.post(root + "/image-suggestions", json={"start": 10, "end": 12}).status_code == 409


def test_clip_image_upload_and_edit_use_validated_job_local_assets(tmp_path):
    import cv2
    import numpy as np

    from clipmaker.render import find_ffmpeg

    try:
        find_ffmpeg()
    except RuntimeError as exc:
        pytest.skip(str(exc))
    seen = []

    def editor(job, index, request, report, job_dir):
        seen.append(request)
        return {"image_slots": request["image_slots"], "start": request["start"], "end": request["end"]}

    client, app, jid, _ = make_editor_client(tmp_path, editor=editor)
    root = f"/api/jobs/{jid}/clips/1"
    _, png = cv2.imencode(".png", np.zeros((12, 16, 3), dtype=np.uint8))
    assert client.post(root + "/images", files={"file": ("fake.png", b"fake", "image/png")}).status_code == 422
    upload = client.post(root + "/images", files={"file": ("../photo.png", png.tobytes(), "image/png")})
    assert upload.status_code == 200, upload.text
    name = upload.json()["image"]
    assert name.startswith("insert-1-") and name.endswith(".jpg")
    photo = client.get(f"/api/jobs/{jid}/media/{name}")
    assert photo.headers["content-type"] == "image/jpeg" and photo.content.startswith(b"\xff\xd8")
    slot = {"start": 11, "end": 15, "query": "Anuel AA", "image": name}
    body = {"start": 10, "end": 20, "image_slots": [slot]}
    for invalid in (
        [dict(slot, image="../" + name)],
        [dict(slot, image="01_hello.jpg")],
        [dict(slot, end=21)],
        [slot, dict(slot, start=14, end=18)],
    ):
        res = client.post(root + "/edit", json=dict(body, image_slots=invalid))
        assert res.status_code == 422, res.text
    assert not seen
    assert client.post(root + "/edit", json=body).status_code == 200
    app.state.worker.wait_idle()
    assert seen[0]["image_slots"] == [slot]
    assert client.get(f"/api/jobs/{jid}").json()["clips"][0]["image_slots"] == [slot]
    assert client.post(root + "/edit", json={"start": 13, "end": 20}).status_code == 200
    app.state.worker.wait_idle()
    assert seen[1]["image_slots"] == [dict(slot, start=13)]
    assert client.post(root + "/edit", json=dict(body, image_slots=[])).status_code == 200
    app.state.worker.wait_idle()
    assert client.get(f"/api/jobs/{jid}").json()["clips"][0]["image_slots"] == []


def test_rejected_image_slots_preserve_public_job_state(tmp_path):
    client, app, jid, calls = make_editor_client(tmp_path)
    url = f"/api/jobs/{jid}"
    before = client.get(url).content
    cases = [
        [{"start": 10, "end": 11, "image": "../x.jpg"}],
        [{"start": 10, "end": 12}, {"start": 11, "end": 13}],
        [{"start": 10, "end": 10.1}],
        [{"start": 10, "end": 11}] * 7,
    ]
    for slots in cases:
        response = client.post(
            url + "/clips/1/edit",
            json={"start": 10, "end": 20, "image_slots": slots},
        )
        assert response.status_code == 422
        app.state.worker.wait_idle()
        assert client.get(url).content == before
        assert calls == []


def test_edit_clip_rerenders_in_background_and_persists(tmp_path):
    client, app, jid, calls = make_editor_client(tmp_path)
    r = client.post(f"/api/jobs/{jid}/clips/1/edit",
                    json={"start": 10.0, "end": 30.0, "words": [{"i": 1, "text": "planeta."}]})  # fmt: skip
    assert r.status_code == 200, r.text
    assert r.json()["clips"][0]["edit"]["status"] in ("queued", "running", "done")
    app.state.worker.wait_idle()
    assert calls == [(jid, 1, {"start": 10.0, "end": 30.0, "words": {"1": "planeta."}})]
    clip = client.get(f"/api/jobs/{jid}").json()["clips"][0]
    assert (clip["start"], clip["end"], clip["duration"]) == (10.0, 30.0, 20.0)
    assert clip["edit"]["status"] == "done" and "request" not in clip["edit"]
    assert clip["video_url"].endswith("01_hello.mp4?v=1") and "v=1" in clip["thumbnail_url"]
    assert client.get(clip["video_url"]).content == b"edited"
    words = client.get(f"/api/jobs/{jid}/clips/1/words").json()["words"]
    assert [(w["text"], w["original"]) for w in words][:2] == [("hola", "hola"), ("planeta.", "mundo.")]
    reloaded = TestClient(create_app(Settings(workdir=tmp_path / "work", output_dir=tmp_path / "out", web_dist=None),
                                     app.state.services))  # fmt: skip
    assert reloaded.get(f"/api/jobs/{jid}").json()["clips"][0]["end"] == 30.0


def test_failed_clip_edit_is_reported_on_the_clip(tmp_path):
    def broken(job, index, request, report, job_dir):
        raise RuntimeError("ffmpeg exploded")

    client, app, jid, _ = make_editor_client(tmp_path, editor=broken)
    assert client.post(f"/api/jobs/{jid}/clips/1/edit", json={"start": 10.0, "end": 30.0}).status_code == 200
    app.state.worker.wait_idle()
    job = client.get(f"/api/jobs/{jid}").json()
    clip = job["clips"][0]
    assert job["status"] == "done" and clip["edit"]["status"] == "failed" and "ffmpeg exploded" in clip["edit"]["error"]
    assert (clip["start"], clip["end"]) == (10.0, 55.0)
    assert client.get(clip["video_url"]).content == b"0123456789" * 100


@pytest.mark.parametrize(
    ("body", "status", "fragment"),
    [
        ({"start": 30.0, "end": 20.0}, 422, "antes del final"),
        ({"start": -1.0, "end": 20.0}, 422, "negativo"),
        ({"start": 580.0, "end": 610.0}, 422, "duración del video"),
        ({"start": 0.0, "end": 200.0}, 422, "máximo"),
        ({"start": 10.0, "end": 30.0, "words": [{"i": 3, "text": "x"}]}, 422, "fuera del clip"),
        ({"start": 10.0, "end": 30.0, "words": [{"i": 42, "text": "x"}]}, 422, "no existe"),
        ({"start": 10.0, "end": 30.0, "words": [{"i": 0, "text": "x" * 41}]}, 422, "40"),
    ],
)
def test_edit_clip_validates_input(tmp_path, body, status, fragment):
    client, app, jid, calls = make_editor_client(tmp_path)
    r = client.post(f"/api/jobs/{jid}/clips/1/edit", json=body)
    assert r.status_code == status and fragment in r.json()["detail"]
    app.state.worker.wait_idle()
    assert calls == [] and client.get(f"/api/jobs/{jid}").json()["clips"][0]["edit"] is None


def test_edit_clip_requires_existing_clip_and_finished_job(tmp_path):
    client, app, jid, _ = make_editor_client(tmp_path)
    r = client.post(f"/api/jobs/{jid}/clips/2/edit", json={"start": 10.0, "end": 30.0})
    assert r.status_code == 404 and "clip" in r.json()["detail"]
    assert client.post("/api/jobs/aaaaaaaaaaaa/clips/1/edit", json={"start": 1, "end": 5}).status_code == 404
    (tmp_path / "f").mkdir()
    failed_client, failed_app = make_client(tmp_path / "f", runner=failing_runner)
    fid = run_job(failed_client, failed_app, {"source": URL_SOURCE})
    r = failed_client.post(f"/api/jobs/{fid}/clips/1/edit", json={"start": 10.0, "end": 30.0})
    assert r.status_code == 409 and "terminados" in r.json()["detail"]


def test_retry_and_listing_unchanged_by_editor(tmp_path):
    client, app, jid, _ = make_editor_client(tmp_path)
    client.post(f"/api/jobs/{jid}/clips/1/edit", json={"start": 10.0, "end": 30.0})
    app.state.worker.wait_idle()
    listing = client.get("/api/jobs").json()
    assert [j["id"] for j in listing] == [jid] and "clips" not in listing[0]
    assert listing[0]["clip_count"] == 1 and listing[0]["status"] == "done"
    assert client.post(f"/api/jobs/{jid}/retry").status_code == 409
    assert client.post("/api/jobs/aaaaaaaaaaaa/retry").status_code == 404
