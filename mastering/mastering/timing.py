"""The timing file, timing.yaml: our account of when each frame of a source
was captured (DESIGN, "The grid"). Not a decision about the clip, which is
the treatment file's, but a claim about it, checked against its own
timestamps.

An entry is runs of frames, each on the grid of its own frame rate,
anchored at the run's first frame:

    "2013-04-13.bFBFLjjnDg2":
      - {frames: 0-99, fps: 24}       # worst 1.7 ms
      - {frames: 100-, fps: 30}       # worst 0.0 ms

Within a run, each gap between frames is a whole number of slots, give
or take TOLERANCE: one slot, or more where the phone dropped frames. The
frames are put in their slots by counting them, gap by gap, so a camera
clock that runs a hair slow (a unit's slip now and then) doesn't move a
frame into the wrong slot; how far each frame moved is reported. A clip
with no entry goes by its own timestamps (the steady clips: already
exact).

`master timing` measures the clips and writes their entries. Every build
checks the claim: a gap that isn't a whole number of slots stops it.
"""

import json
from fractions import Fraction

import yaml

TOLERANCE = Fraction(2, 1000)       # just over one 1/600 s unit, the sources' time base
HOLE = 3        # frames missing from which a hole is a break: no frame is made across it (DESIGN, "breaks")
GRIDS = (30, 24, 20, 15)            # the rates `measure` tries


def load(path):
    try:
        with open(path) as f:
            doc = yaml.safe_load(f) or {}
    except FileNotFoundError:
        return {}
    if not isinstance(doc, dict) or not all(isinstance(c, str) and isinstance(e, list) for c, e in doc.items()):
        raise SystemExit(f"{path}: expected, for each clip (its name quoted), a list of runs")
    return doc


def runs(entry, n, where):
    """An entry as [(first, last, fps)], covering frames 0 to n - 1 in order."""
    out = []
    expect = 0
    for run in entry:
        if not isinstance(run, dict) or set(run) != {"frames", "fps"} or not isinstance(run["fps"], int):
            raise SystemExit(f"{where}: each run is frames and a whole fps")
        first, _, last = str(run["frames"]).partition("-")
        first, last = int(first), int(last) if last else n - 1
        if first != expect or not first <= last < n:
            raise SystemExit(f"{where}: runs must cover frames 0 to {n - 1} in order (got {run['frames']})")
        out.append((first, last, run["fps"]))
        expect = last + 1
    if expect != n:
        raise SystemExit(f"{where}: the runs end at frame {expect - 1}; the clip has {n}")
    return out


def conform(times, clip_runs, where):
    """Each frame's time put in its slot: the conformed times, and how far
    each frame moved (its own time less its slot's)."""
    out = []
    for first, last, fps in clip_runs:
        period = Fraction(1, fps)
        slot = times[first]
        out.append(slot)
        for i in range(first + 1, last + 1):
            gap = times[i] - times[i - 1]
            if not fits(gap, fps):
                raise SystemExit(f"{where}: the gap before frame {i}, {float(gap) * 1000:.1f} ms, isn't a "
                                 f"whole number of {fps} fps slots: the timing file's claim doesn't hold")
            slot += round(gap / period) * period
            out.append(slot)
    return out, [t - c for t, c in zip(times, out)]


def holes(times, clip_runs):
    """The frames a long hole comes after: within a run, a gap of HOLE or
    more missing slots. Across one, RIFE would be inventing a tenth of a
    second of motion or more it never saw, so it's a break, like a cut
    (Nelson, 10-29). Measured over all 266: 1,343 holes of one missing
    frame, 212 of two, then 83, 46, and about 50 longer, up to 39."""
    out = []
    for first, last, fps in clip_runs:
        for i in range(first, last):
            if round((times[i + 1] - times[i]) * fps) - 1 >= HOLE:
                out.append(i)
    return out


def fits(gap, fps):
    period = Fraction(1, fps)
    k = round(gap / period)
    return k >= 1 and abs(gap - k * period) <= TOLERANCE


def measure(times):
    """The runs that explain a clip's timestamps, or None for a steady clip
    (its own timestamps exact). From each run's first frame, the grid that
    explains the most gaps in a row; where none does, the next run starts."""
    gaps = [b - a for a, b in zip(times, times[1:])]
    if len(set(gaps)) == 1:
        return None
    out, first = [], 0
    while first < len(times):
        def reach(fps):
            i = first
            while i < len(gaps) and fits(gaps[i], fps):
                i += 1
            return i
        fps = max(GRIDS, key=reach)
        last = reach(fps)
        out.append((first, last, fps))
        first = last + 1
    return out


def worst(times, clip_runs, first, last):
    _, moved = conform(times, clip_runs, "measure")
    return max(abs(m) for m in moved[first:last + 1])


def write(path, measured):
    """Adds entries for the clips measured: {clip: [(first, last, fps, worst)]},
    each run with its worst shift beside it. What the file has stays."""
    lines = []
    for clip, clip_runs in measured.items():
        lines.append(f"\n{json.dumps(clip)}:\n")
        for i, (first, last, fps, w) in enumerate(clip_runs):
            frames = f"{first}-" if i == len(clip_runs) - 1 else f"{first}-{last}"
            lines.append(f"  - {{frames: {frames}, fps: {fps}}}".ljust(36) + f"# worst {float(w) * 1000:.1f} ms\n")
    text = "".join(lines)
    yaml.safe_load(text)        # it reads back, before it's written
    with open(path, "a") as f:
        f.write(text)
