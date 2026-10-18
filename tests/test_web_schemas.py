import pytest

from clipmaker.web.schemas import CreateJobRequest, RequestError, build_options


def req(**kw):
    base = {"source": {"type": "url", "url": "https://youtu.be/abc"}}
    base.update(kw)
    return CreateJobRequest(**base)


def test_defaults_map_to_job_options():
    opts = build_options(req(), has_api_key=True)
    assert opts.selector_model_tier == "powerful" and opts.max_clips == 5 and opts.caption_style == "mozi"


def test_full_mapping():
    r = req(
        model_tier="light", genre="comedy", clip_length="30-60s", max_clips=3, auto_zoom=True,
        specific_moments="10:40-11:35, 6:10-6:58", time_range=[60, 900], aspect_ratio="1:1",
        language="ES", caption_style="beasty",
    )
    o = build_options(r, has_api_key=False)
    assert (o.selector_model_tier, o.genre, o.clip_length, o.max_clips, o.auto_zoom) == ("light", "comedy", "30-60s", 3, True)
    assert o.time_range == (60, 900) and o.aspect_ratio == "1:1" and o.language == "es" and o.caption_style == "beasty"


def test_srt_upload_resolves_to_path(tmp_path):
    srt = tmp_path / "s.srt"
    srt.write_text("x")
    o = build_options(req(srt_upload_id="abcabcabcabc"), has_api_key=True, resolve_srt=lambda uid: srt)
    assert o.srt_path == str(srt)


def test_unknown_srt_upload_rejected():
    with pytest.raises(RequestError):
        build_options(req(srt_upload_id="abcabcabcabc"), has_api_key=True, resolve_srt=lambda uid: None)


def test_without_key_requires_explicit_ranges():
    with pytest.raises(RequestError, match="OPENAI_API_KEY"):
        build_options(req(specific_moments="the funny part"), has_api_key=False)
    with pytest.raises(RequestError):
        build_options(req(), has_api_key=False)
    build_options(req(specific_moments="the funny part 1:00-1:30"), has_api_key=False)


def test_invalid_values_rejected():
    with pytest.raises(RequestError):
        build_options(req(caption_style="nope"), has_api_key=True)
    with pytest.raises(RequestError):
        build_options(req(time_range=[10, 5]), has_api_key=True)
    with pytest.raises(RequestError):
        build_options(req(max_clips=99), has_api_key=True)


def test_source_requires_url_or_upload():
    with pytest.raises(Exception):
        CreateJobRequest(source={"type": "url"})
    with pytest.raises(Exception):
        CreateJobRequest(source={"type": "upload"})


def test_short_url_source_does_not_require_api_key():
    from clipmaker.web.schemas import CreateJobRequest, build_options

    req = CreateJobRequest(source={"type": "url", "url": "https://clips.twitch.tv/x", "duration": 27.0})
    assert build_options(req, has_api_key=False).max_clips >= 1
    long = CreateJobRequest(source={"type": "url", "url": "https://youtu.be/x", "duration": 900.0})
    with pytest.raises(RequestError):
        build_options(long, has_api_key=False)


def test_layout_maps_to_job_options():
    assert build_options(req(), has_api_key=True).layout == "auto"
    assert build_options(req(layout="split"), has_api_key=True).layout == "split"
    with pytest.raises(Exception):
        req(layout="grid")


def test_clip_edit_request_maps_words_to_overrides():
    from clipmaker.web.schemas import ClipEditRequest

    req = ClipEditRequest(start=1.5, end=9.0, words=[{"i": 3, "text": "hola"}, {"i": 3, "text": "adiós"}, {"i": 0, "text": ""}])
    assert req.overrides() == {3: "adiós", 0: ""}
    assert ClipEditRequest(start=0, end=5).overrides() == {}
