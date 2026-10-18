import pytest

from clipmaker.reels.timeline import Shot, Span, plan_shots, segment_spans
from clipmaker.subtitles import Word


def words(n, step=0.5):
    return [Word(f"w{i}", i * step, i * step + 0.4) for i in range(n)]


def test_segment_spans_follow_word_proportions():
    # 2 script parts of 4 and 6 words -> boundary at word 4 of 10
    spans = segment_spans(["a b c d", "e f g h i j"], words(10), total=5.2)
    assert spans == [Span(0.0, 2.0, 0), Span(2.0, 5.2, 1)]


def test_segment_spans_without_words_split_time_proportionally():
    spans = segment_spans(["a", "b c c"], [], total=8.0)
    assert spans == [Span(0.0, 2.0, 0), Span(2.0, 8.0, 1)]


def test_segment_spans_are_contiguous_and_monotonic_with_few_words():
    spans = segment_spans(["a", "b", "c", "d"], words(2), total=3.0)
    assert spans[0].start == 0.0 and spans[-1].end == 3.0
    for prev, cur in zip(spans, spans[1:]):
        assert prev.end == cur.start and cur.start >= prev.start


def test_plan_shots_splits_long_beats_and_covers_everything():
    shots = plan_shots([Span(0.0, 2.0, 0), Span(2.0, 9.5, 1)], max_shot=3.5, min_shot=1.2)
    assert shots[0] == Shot(0.0, 2.0, 0)
    assert [s.segment for s in shots] == [0, 1, 1, 1]
    assert all(s.end - s.start <= 3.5 + 1e-9 for s in shots)
    assert shots[-1].end == 9.5
    for prev, cur in zip(shots, shots[1:]):
        assert prev.end == pytest.approx(cur.start)


def test_plan_shots_merges_too_short_beats_into_neighbours():
    shots = plan_shots([Span(0.0, 0.5, 0), Span(0.5, 3.0, 1), Span(3.0, 3.6, 2)], max_shot=3.5, min_shot=1.2)
    # 0.5 s hook joins the next beat, 0.6 s closing joins the previous one; 3.6 s > max -> 2 cuts
    assert shots == [Shot(0.0, 1.8, 1), Shot(1.8, 3.6, 1)]


def test_plan_shots_empty():
    assert plan_shots([]) == []


def W(text, start, end):
    from clipmaker.subtitles import Word

    return Word(text, start, end)


def test_captions_use_the_script_spelling_with_whisper_timing():
    from clipmaker.reels.timeline import align_to_script

    words = [W("Con", 0.0, 0.3), W("Lundin", 0.3, 0.8), W("deteniendo", 0.8, 1.4), W("dos.", 1.4, 1.8)]
    out = align_to_script(words, "Con Lunin deteniendo dos.")
    assert [(w.text, w.start, w.end) for w in out] == [
        ("Con", 0.0, 0.3), ("Lunin", 0.3, 0.8), ("deteniendo", 0.8, 1.4), ("dos.", 1.4, 1.8)]


def test_split_or_merged_names_take_the_whole_span():
    from clipmaker.reels.timeline import align_to_script

    words = [W("En", 0.0, 0.2), W("semifinales,", 0.2, 0.9), W("José", 1.0, 1.3), W("Lu", 1.3, 1.6), W("marcó", 1.6, 2.0)]
    out = align_to_script(words, "En semifinales, Joselu marcó")
    assert [w.text for w in out] == ["En", "semifinales,", "Joselu", "marcó"]
    assert (out[2].start, out[2].end) == (1.0, 1.6)


def test_missing_and_extra_words_keep_time_order():
    from clipmaker.reels.timeline import align_to_script

    words = [W("ganó", 0.0, 0.4), W("eh", 0.4, 0.6), W("al", 0.6, 0.8), W("City", 1.2, 1.6)]
    out = align_to_script(words, "ganó al Manchester City")
    assert [w.text for w in out] == ["ganó", "al", "Manchester", "City"]
    assert all(a.start <= b.start for a, b in zip(out, out[1:])) and all(w.end > w.start for w in out)
    assert 0.8 <= out[2].start and out[2].end <= 1.2


def test_alignment_without_whisper_words_or_script_is_a_no_op():
    from clipmaker.reels.timeline import align_to_script

    assert align_to_script([], "hola") == []
    ws = [W("hola", 0, 1)]
    assert align_to_script(ws, "  ") == ws
