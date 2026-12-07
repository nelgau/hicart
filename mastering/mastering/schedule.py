"""The schedule: for each tick of a region's clock, which source frames make
the master's frame, and how (DESIGN, "The schedule")."""

import bisect
import math
from fractions import Fraction
from typing import NamedTuple

from .methods import METHODS


class Row(NamedTuple):
    tick: int
    method: str
    a: int
    b: int
    fraction: Fraction

    @property
    def made(self):
        return self.a != self.b


def length(times):
    """How long a clip lasts: its last frame shown as long as the gap before
    it."""
    return times[-1] + (times[-1] - times[-2])


def ticks(times, rate):
    """How many frames the master has: the clip's length at the region's
    rate, to the nearest frame (DESIGN, "A clip's length")."""
    return math.floor(length(times) * rate + Fraction(1, 2))


def schedule(times, segments, rate, where, cuts=(), crossing="nearest"):
    """A Row per tick. times: each source frame's, exact, from the first;
    segments: [(first, last, method)] covering every source frame. The
    earlier frame's segment decides a tick between two. cuts: the frames a
    cut comes after; no frame is made across one, but by `crossing`
    (nearest or blend), and the row says so."""
    cuts = set(cuts)
    rows = []
    for k in range(ticks(times, rate)):
        t = Fraction(k, rate)
        a = bisect.bisect_right(times, t) - 1
        b = a + 1 if a + 1 < len(times) else None
        f = (t - times[a]) / (times[b] - times[a]) if b is not None else Fraction(0)
        name = next(m for first, last, m in segments if first <= a <= last)
        try:
            ra, rb, rf = METHODS[name].pick(a, b, f)
        except ValueError as e:
            raise SystemExit(f"{where}: tick {k}: {e}")
        if ra != rb and ra in cuts and METHODS[name].make != METHODS[crossing].make:
            name = crossing
            ra, rb, rf = METHODS[name].pick(a, b, f)
        rows.append(Row(k, name, ra, rb, rf))
    if any(r.method == "pass" for r in rows) and len(rows) != len(times):
        raise SystemExit(f"{where}: pass: the source has {len(times)} frames, the region's "
                         f"clock {len(rows)}: it isn't at this rate")
    return rows
