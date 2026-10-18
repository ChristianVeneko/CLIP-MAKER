from types import SimpleNamespace

import pytest

from clipmaker.reels import script as sc


def beat(text, keyword="city night"):
    return sc.Beat(text=text, keyword=keyword)


def make_script(words_per_part=14, beats=4, **kw):
    filler = " ".join(["palabra"] * words_per_part)
    data = dict(
        title="Título", hook=filler, closing=filler,
        beats=[beat(filler, f"keyword {i}") for i in range(beats)],
    )
    data.update(kw)
    return sc.ReelScript(**data)


def test_spoken_parts_order_and_estimate():
    s = make_script(words_per_part=10, beats=3)
    assert len(sc.spoken_parts(s)) == 5
    assert sc.word_count(sc.spoken_text(s)) == 50
    assert sc.estimate_seconds(s) == pytest.approx(50 / sc.WORDS_PER_SECOND)


def test_valid_script_has_no_problems():
    assert sc.script_problems(make_script()) == []  # 84 words ~ 33.6 s


@pytest.mark.parametrize("beats", [2, 6])
def test_beat_count_bounds(beats):
    problems = sc.script_problems(make_script(words_per_part=80 // (beats + 2), beats=beats))
    assert any("beats" in p for p in problems)


def test_too_short_and_too_long_are_rejected():
    assert any("short" in p for p in sc.script_problems(make_script(words_per_part=3)))
    assert any("long" in p for p in sc.script_problems(make_script(words_per_part=40)))


def test_empty_fields_and_keywords_are_rejected():
    assert any("hook" in p for p in sc.script_problems(make_script(hook="  ")))
    bad = make_script()
    bad.beats[1].keyword = " "
    assert any("keyword" in p for p in sc.script_problems(bad))


def test_validate_topic():
    assert sc.validate_topic("  datos   curiosos del  espacio ") == "datos curiosos del espacio"
    with pytest.raises(ValueError):
        sc.validate_topic("ab")
    with pytest.raises(ValueError):
        sc.validate_topic("x" * (sc.TOPIC_MAX + 1))


def test_prompt_mentions_count_language_and_rules():
    p = sc.build_script_prompt(3, "es")
    assert "3" in p and "Spanish" in p and "English" in p  # keywords stay in English for stock search
    assert f"{sc.MIN_BEATS}" in p and f"{sc.MAX_SECONDS}" in p


class FakeResponses:
    def __init__(self, batches):
        self.batches = list(batches)
        self.calls = []

    def parse(self, **kwargs):
        self.calls.append(kwargs)
        return SimpleNamespace(output_parsed=self.batches.pop(0))


def fake_client(*batches):
    return SimpleNamespace(responses=FakeResponses(batches))


def test_generate_scripts_keeps_valid_and_retries_for_missing():
    good, bad = make_script(), make_script(words_per_part=2)
    client = fake_client(sc.ScriptBatch(scripts=[good, bad]), sc.ScriptBatch(scripts=[good]))
    out = sc.generate_scripts("tema", 2, "es", model="m", client=client)
    assert len(out) == 2 and len(client.responses.calls) == 2
    assert client.responses.calls[0]["model"] == "m"
    assert client.responses.calls[0]["text_format"] is sc.ScriptBatch
    assert "tema" in client.responses.calls[0]["input"][1]["content"]


def test_generate_scripts_raises_when_still_missing():
    bad = make_script(words_per_part=2)
    client = fake_client(sc.ScriptBatch(scripts=[bad]), sc.ScriptBatch(scripts=[bad]))
    with pytest.raises(RuntimeError, match="valid"):
        sc.generate_scripts("tema", 1, "es", model="m", client=client)


def test_generate_scripts_without_key_is_explicit(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="OPENAI_API_KEY"):
        sc.generate_scripts("tema", 1, "es", model="m")


def test_segment_keywords_maps_hook_and_closing_to_neighbour_beats():
    s = make_script(beats=3)
    assert sc.segment_keywords(s) == ["keyword 0", "keyword 0", "keyword 1", "keyword 2", "keyword 2"]


def test_beats_carry_real_world_queries_for_video_and_photo_search():
    b = sc.Beat(text="t", keyword="football goal", video_query="Joselu goles Bayern 2024 resumen", photo_query="Joselu")
    assert (b.video_query, b.photo_query) == ("Joselu goles Bayern 2024 resumen", "Joselu")
    schema = sc.Beat.model_json_schema()
    assert {"video_query", "photo_query"} <= set(schema["required"])  # strict outputs: the model must fill them
    assert all("default" not in p for p in schema["properties"].values())


def test_scripts_cached_before_the_queries_existed_still_load():
    old = {"text": "t", "keyword": "football goal"}
    b = sc.Beat(**old)
    assert (b.video_query, b.photo_query) == ("", "")


def test_segment_queries_follow_the_keyword_mapping():
    s = make_script(beats=3)
    for i, b in enumerate(s.beats):
        b.video_query, b.photo_query = f"v{i}", f"p{i}"
    assert sc.segment_queries(s) == [("v0", "p0"), ("v0", "p0"), ("v1", "p1"), ("v2", "p2"), ("v2", "p2")]


def test_prompt_asks_for_real_names_in_every_footage_field():
    p = sc.build_script_prompt(2, "es")
    assert "video_query" in p and "photo_query" in p
    assert "name the people" in p  # people, teams, brands, places, events, dates
    assert "no brands" not in p and "no people" not in p  # names are welcome everywhere now


def test_prompt_asks_for_one_concrete_moment_per_beat_on_any_topic():
    p = sc.build_script_prompt(1, "es")
    assert "ONE concrete moment" in p and "vertical" in p
    assert "football" not in p.lower() and "soccer" not in p.lower()  # examples are not sport-specific


def test_hook_and_closing_get_their_own_video_searches():
    s = make_script(beats=3)
    for i, b in enumerate(s.beats):
        b.video_query, b.photo_query = f"v{i}", f"p{i}"
    s.hook_video_query, s.closing_video_query = "iconic", "trophy lift"
    assert sc.segment_queries(s) == [("iconic", "p0"), ("v0", "p0"), ("v1", "p1"), ("v2", "p2"), ("trophy lift", "p2")]
    assert {"hook_video_query", "closing_video_query"} <= set(sc.ReelScript.model_json_schema()["required"])
    legacy = sc.ReelScript(title="t", hook="h", closing="c", beats=[beat("x")])
    assert legacy.hook_video_query == "" and sc.segment_queries(legacy)[0] == ("", "")
