import json
from types import SimpleNamespace

from clipmaker.reels import curate as cu
from clipmaker.reels.webmedia import WebPhoto, WebVideo

VIDEOS = [[WebVideo("a", "Rodrygo goal vs Man City 2024", 20, "UCL"), WebVideo("b", "Rodri goals", 75)], []]
PHOTOS = [[WebPhoto("commons-1", "https://upload.wikimedia.org/1.jpg",
                    "https://commons.wikimedia.org/wiki/File:Real_Madrid_campe%C3%B3n_2016.jpg", 2000, 1500)], []]  # fmt: skip


def client_returning(parsed, calls=None):
    def parse(**kwargs):
        if calls is not None:
            calls.append(kwargs)
        return SimpleNamespace(output_parsed=parsed)

    return SimpleNamespace(responses=SimpleNamespace(parse=parse))


def test_input_lists_each_beat_with_short_ids_titles_and_photo_file_names():
    data = json.loads(cu.build_curation_input("Real Madrid 2024", ["Rodrygo marcó", "Final"], VIDEOS, PHOTOS))
    beat = data["beats"][0]
    assert data["topic"] == "Real Madrid 2024" and beat["narration"] == "Rodrygo marcó"
    assert beat["videos"][0] == {"id": "v0", "title": "Rodrygo goal vs Man City 2024", "channel": "UCL", "seconds": 20}
    assert beat["photos"] == [{"id": "p0", "title": "Real Madrid campeón 2016.jpg"}]
    assert data["beats"][1]["videos"] == []


def test_curation_filters_and_reorders_and_ignores_invented_ids():
    curation = cu.Curation(beats=[cu.BeatPick(beat=0, videos=["v1", "v9", "x", "v1", "v0"], photos=[])])
    videos, photos = cu.apply_curation(curation, VIDEOS, PHOTOS)
    assert [v.id for v in videos[0]] == ["b", "a"]
    assert photos == [[], []] and videos[1] == []  # rejected photo; a beat missing from the answer keeps nothing


def test_curate_calls_the_model_with_structured_output():
    calls = []
    parsed = cu.Curation(beats=[cu.BeatPick(beat=0, videos=["v0"], photos=[])])
    videos, photos = cu.curate_footage("t", ["a", "b"], VIDEOS, PHOTOS, "m", client=client_returning(parsed, calls))
    assert [v.id for v in videos[0]] == ["a"] and photos[0] == []
    assert calls[0]["model"] == "m" and calls[0]["text_format"] is cu.Curation
    assert "same year" in calls[0]["input"][0]["content"]


def test_curator_failure_keeps_the_uncurated_candidates():
    def boom(**kwargs):
        raise RuntimeError("api down")

    client = SimpleNamespace(responses=SimpleNamespace(parse=boom))
    assert cu.curate_footage("t", ["a", "b"], VIDEOS, PHOTOS, "m", client=client) == (VIDEOS, PHOTOS)
    assert cu.curate_footage("t", ["a", "b"], VIDEOS, PHOTOS, "m", client=client_returning(None)) == (VIDEOS, PHOTOS)


def test_nothing_to_curate_makes_no_call():
    def never(**kwargs):
        raise AssertionError("no call expected")

    client = SimpleNamespace(responses=SimpleNamespace(parse=never))
    assert cu.curate_footage("t", ["a"], [[]], [[]], "m", client=client) == ([[]], [[]])
