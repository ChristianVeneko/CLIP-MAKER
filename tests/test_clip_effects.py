from clipmaker.clip_effects import effect_filter


def test_off_effects_are_empty():
    assert effect_filter("off", 20) == ""


def test_podcast_effects_are_clip_relative_and_bounded():
    graph = effect_filter("podcast", 12)
    assert "between(t," in graph
    assert "hue=s=0" in graph
    assert "colorchannelmixer" in graph
    assert "zoom_filter" not in graph
    assert effect_filter("podcast", 1) == ""
