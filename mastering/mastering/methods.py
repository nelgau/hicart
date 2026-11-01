"""The methods: how the frames around a tick become the master's frame.

Each picks from the frame at or before the tick (a), the next one (b, None
past the last) and how far between them the tick falls (f). It returns
(a, b, f) again for a frame made between two, or (a, a, 0) for a source
frame shown as it is.

A method's name is its version: a change to what one does is a new name,
so a decision keeps meaning what it meant (DESIGN, "Methods are named with
their version"). The number beside it goes into the fingerprint, bumped
only to fix a mistake.
"""

from fractions import Fraction
from typing import Callable, NamedTuple, Optional

ZERO = Fraction(0)


def nearest(a, b, f):
    """The nearest source frame; halfway goes to the earlier. From 30 to 25 it
    skips a frame in six; up to a higher rate it repeats; over a hole it
    holds; a run off the clock it slides, every real frame shown once.
    (Named drop until 10-29: Nelson, "is it nearest?")"""
    if b is None or f <= Fraction(1, 2):
        return a, a, ZERO
    return b, b, ZERO


def between(a, b, f):
    """The two frames around the tick, at the moment it falls."""
    if b is None or f == 0:
        return a, a, ZERO
    return a, b, f


def passthrough(a, b, f):
    """The source's own frames: only for a source already at the region's
    rate, every tick on a frame."""
    if f != 0:
        raise ValueError("pass: a tick falls between two frames; the source isn't at this rate")
    return a, a, ZERO


class Method(NamedTuple):
    version: int
    pick: Callable
    make: Optional[str]     # how a frame between two is made: "mix", or a network's name


METHODS = {
    "pass": Method(1, passthrough, None),
    "nearest": Method(1, nearest, None),
    "blend": Method(1, between, "mix"),
    "rife-4.25": Method(1, between, "rife-4.25"),
    "ema-vfi": Method(1, between, "ema-vfi"),               # EMA-VFI, its large model (10-29)
    "ema-vfi-small": Method(1, between, "ema-vfi-small"),   # ... and its small one
    "ema-vfi-oneway": Method(1, between, "ema-vfi-oneway"), # the large one, one way only (an experiment, 11-01)
}
