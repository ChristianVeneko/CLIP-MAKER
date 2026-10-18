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
