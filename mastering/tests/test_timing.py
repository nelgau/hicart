from fractions import Fraction

import pytest

from mastering.timing import conform, measure, runs

UNIT = Fraction(1, 600)     # the sources' time base


def from_gaps(gaps):
    """Times from gaps in 1/600 s units."""
    times = [Fraction(0)]
    for g in gaps:
        times.append(times[-1] + g * UNIT)
    return times


def test_a_steady_clip_needs_no_entry():
    assert measure(from_gaps([20] * 10)) is None


def test_dropped_frames_and_slips_are_one_grid():
    # 2013-06-21's kinds of gap: a frame, two dropped, a unit's slip.
    times = from_gaps([20, 20, 60, 20, 41, 20, 20])
    assert measure(times) == [(0, 7, 30)]
    conformed, moved = conform(times, [(0, 7, 30)], "test")
    assert [c * 30 for c in conformed] == [0, 1, 2, 5, 6, 8, 9, 10]
    assert max(moved) == UNIT     # the slip: every frame after it a unit late


def test_two_grids_joined():
    times = from_gaps([25, 25, 25, 50, 31, 20, 20, 40])
    assert measure(times) == [(0, 4, 24), (5, 8, 30)]


def test_a_claim_that_doesnt_hold_stops_the_build():
    times = from_gaps([25, 25, 25])
    with pytest.raises(SystemExit):
        conform(times, [(0, 3, 30)], "test")


def test_runs_cover_every_frame():
    assert runs([{"frames": "0-99", "fps": 24}, {"frames": "100-", "fps": 30}], 161, "test") == \
        [(0, 99, 24), (100, 160, 30)]
    with pytest.raises(SystemExit):
        runs([{"frames": "0-99", "fps": 24}], 161, "test")


def test_a_long_hole_is_a_break():
    from fractions import Fraction
    from mastering.timing import HOLE, holes
    slots = [0, 1, 2, 3, 3 + 1 + HOLE, 3 + 1 + HOLE + 1, 3 + 1 + HOLE + 1 + HOLE]    # a hole of HOLE, then HOLE - 1
    times = [Fraction(k, 30) for k in slots]
    assert holes(times, [(0, len(times) - 1, 30)]) == [3]
