import pytest

from karaoke.engine import align_core as core


def test_spans_to_word_times_with_ratio_and_offset():
    spans = [(10, 15, 0.8), (15, 20, 0.6), (30, 35, 0.9)]
    words = core.spans_to_words([2, 0, 1], spans, ratio=0.02, offset=100.0)
    assert words[0] == pytest.approx((100.2, 100.4, 0.7))
    assert words[1] is None
    assert words[2] == pytest.approx((100.6, 100.7, 0.9))


def test_zero_token_word_is_interpolated_with_score_zero():
    words = core.interpolate([(1.0, 2.0, 0.9), None, None, (4.0, 5.0, 0.9)], 0.0, 10.0)
    assert words[1] == (2.0, 3.0, 0.0)
    assert words[2] == (3.0, 4.0, 0.0)


def test_enforce_order():
    lines = [[(1.0, 3.0, 1.0), (2.0, 2.5, 1.0)], [(1.5, 4.0, 1.0), (5.0, 99.0, 1.0)]]
    flat = [w for line in core.enforce_order(lines, duration=10.0) for w in line]
    assert all(s <= e for s, e, _ in flat)
    assert all(flat[i][1] <= flat[i + 1][0] for i in range(len(flat) - 1))
    assert flat[-1][1] == 10.0


def _lines(n):
    return [{"words": [{"text": f"w{i}", "tokens": ["a", "b"]}]} for i in range(n)]


def test_line_starts_skip_pass_one():
    calls = []

    def aligner(groups, start, end):
        calls.append((len(groups), start, end))
        return [(start + 0.6, start + 1.0, 0.9)]

    core.align_song(_lines(2), 20.0, aligner, line_starts=[2.0, 8.0])
    assert calls == [(1, 2.0 - core.PAD, 8.0 + core.PAD), (1, 8.0 - core.PAD, 20.0)]


def test_two_passes_and_flags():
    calls = []

    def aligner(groups, start, end):
        calls.append(len(groups))
        if len(groups) == 2:
            return [(2.0, 3.0, 0.9), (8.0, 9.0, 0.9)]
        score = 0.9 if start < 5 else 0.05
        return [(start + 0.6, start + 1.0, score)]

    lines = core.align_song(_lines(2), 20.0, aligner)
    assert calls == [2, 1, 1]
    assert [line["flagged"] for line in lines] == [False, True]
    assert lines[0]["words"][0]["text"] == "w0"


def test_failed_line_is_spread_and_flagged_but_all_failing_raises():
    def one_bad(groups, start, end):
        if len(groups) == 1 and start > 5:
            raise RuntimeError("cannot align")
        return [(2.0, 3.0, 0.9), (8.0, 9.0, 0.9)] if len(groups) == 2 else [(2.0, 3.0, 0.9)]

    lines = core.align_song(_lines(2), 20.0, one_bad)
    assert lines[1]["flagged"] is True and lines[1]["words"][0]["score"] == 0.0

    def always_bad(groups, start, end):
        raise RuntimeError("broken")

    with pytest.raises(RuntimeError):
        core.align_song(_lines(2), 20.0, always_bad, line_starts=[1.0, 2.0])


def test_chunks_cover_every_frame_once():
    n = 100 * core.SAMPLE_RATE + 1234
    chunks = core.plan_chunks(n)
    assert all(stop - start <= 30 * core.SAMPLE_RATE for start, stop, _, _ in chunks)
    position = 0
    for index, (start, stop, skip, keep) in enumerate(chunks):
        assert start // core.HOP + skip == position
        if index < len(chunks) - 1:
            position += keep
        else:
            assert keep is None and stop == n


def test_job_without_any_tokens_is_spread_and_flagged():
    def never(groups, start, end):
        raise AssertionError("the aligner must not be called without tokens")

    lines = [{"words": [{"text": "12", "tokens": []}]}, {"words": [{"text": "34", "tokens": []}]}]
    for starts in (None, [1.0, 5.0]):
        out = core.align_song(lines, 10.0, never, line_starts=starts)
        words = [w for line in out for w in line["words"]]
        assert [line["flagged"] for line in out] == [True, True]
        assert 0 <= words[0]["start"] < words[0]["end"] <= words[1]["start"] < words[1]["end"] <= 10.0


def test_one_low_word_flags_a_two_word_line():
    line = {"words": [{"text": "a", "tokens": ["a"]}, {"text": "b", "tokens": ["b"]}]}

    def aligner(groups, start, end):
        return [(1.0, 2.0, 0.9), (3.0, 4.0, 0.05)]

    assert core.align_song([line], 10.0, aligner)[0]["flagged"] is True
