from fractions import Fraction

import pytest

from mastering.schedule import schedule, ticks
from mastering.treatments import segments


def steady(n, fps):
    return [Fraction(i, fps) for i in range(n)]


def picks(rows):
    return [(r.a, r.b, r.fraction) for r in rows]


def test_30_to_25_nearest_skips_one_frame_in_six():
    rows = schedule(steady(12, 30), [(0, 11, "nearest")], 25, "test")
    assert [r.a for r in rows] == [0, 1, 2, 4, 5, 6, 7, 8, 10, 11]
    assert not any(r.made for r in rows)


def test_30_to_25_blend_makes_four_frames_in_five():
    rows = schedule(steady(6, 30), [(0, 5, "blend")], 25, "test")
    assert picks(rows) == [(0, 0, 0), (1, 2, Fraction(1, 5)), (2, 3, Fraction(2, 5)),
                           (3, 4, Fraction(3, 5)), (4, 5, Fraction(4, 5))]


def test_pass_keeps_every_frame():
    rows = schedule(steady(9, 30), [(0, 8, "pass")], 30, "test")
    assert [r.a for r in rows] == list(range(9))


def test_pass_refuses_a_source_at_another_rate():
    with pytest.raises(SystemExit):
        schedule(steady(10, 25), [(0, 9, "pass")], 30, "test")


def test_uneven_times_go_by_each_frame():
    times = [Fraction(0), Fraction(1, 20), Fraction(3, 20), Fraction(4, 20)]
    rows = schedule(times, [(0, 3, "blend")], 10, "test")
    # Ticks at 0, 0.1, 0.2: the second falls halfway between 0.05 and 0.15.
    assert picks(rows) == [(0, 0, 0), (1, 2, Fraction(1, 2)), (3, 3, 0)]


def test_length_rounds_to_the_nearest_frame():
    assert ticks(steady(110, 30), 25) == 92     # 91.67
    assert ticks(steady(94, 30), 25) == 78      # 78.33
    assert ticks(steady(110, 30), 30) == 110


def test_the_earlier_frames_segment_decides():
    rows = schedule(steady(6, 30), [(0, 2, "nearest"), (3, 5, "blend")], 25, "test")
    # Tick 3 (0.12 s) falls between frames 3 and 4: blend's.
    assert picks(rows)[3] == (3, 4, Fraction(3, 5))
    # Tick 2 (0.08 s) between 2 and 3: nearest's.
    assert picks(rows)[2] == (2, 2, 0)


def test_segments_must_cover_every_frame_once():
    assert segments("nearest", 10, "test") == [(0, 9, "nearest")]
    assert segments([{"frames": "0-4", "method": "nearest"}, {"frames": "5-", "method": "blend"}], 10, "test") == \
        [(0, 4, "nearest"), (5, 9, "blend")]
    for bad in ([{"frames": "0-4", "method": "nearest"}],
                [{"frames": "1-", "method": "nearest"}],
                [{"frames": "0-4", "method": "nearest"}, {"frames": "4-", "method": "blend"}],
                [{"frames": "0-", "method": "smear"}]):
        with pytest.raises(SystemExit):
            segments(bad, 10, "test")


def test_no_frame_is_made_across_a_cut():
    # A cut after frame 2: the tick between 2 and 3 takes the nearest frame.
    rows = schedule(steady(6, 30), [(0, 5, "rife-4.25")], 25, "test", cuts=[2])
    assert picks(rows)[2] == (2, 2, 0)                  # tick 2: 0.08 s, frame 2.4: nearest is 2
    assert rows[2].method == "nearest"
    assert picks(rows)[3] == (3, 4, Fraction(3, 5))     # past the cut, made as asked
    assert rows[3].method == "rife-4.25"


def test_a_cut_can_be_crossed_by_blending():
    rows = schedule(steady(6, 30), [(0, 5, "rife-4.25")], 25, "test", cuts=[2], crossing="blend")
    assert picks(rows)[2] == (2, 3, Fraction(2, 5)) and rows[2].method == "blend"
