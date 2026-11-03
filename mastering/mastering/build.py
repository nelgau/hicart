"""One clip, one region: its master, its review copy and its schedule, in
mastering's build/ (Outputs, below).

The source's frames go in their slots first, if the timing file says it
has them on a grid (timing.py), then the schedule works from those times,
making no frame across a break, crossing each as the treatment says. A
break is a cut the cuts file names (cuts.py) or a long hole, where the
phone dropped timing.HOLE frames or more.

The fingerprint is a hash of what decides the master: the source's bytes,
its timing, the clip's rule for the region, the methods' versions, the
settings. A
master whose fingerprint matches is left alone. Where it was made (the
machine, the tools' versions) is written down beside it, not hashed: the
same decisions elsewhere aren't new decisions (DESIGN, "A fingerprint per
master").
"""

import hashlib
import json
import os
import platform
import subprocess
import tempfile
from fractions import Fraction
from pathlib import Path

import numpy as np

from . import picture, review, sound, source, timing
from .interpolate import networks, sha256
from .methods import METHODS
from .schedule import length, schedule
from .treatments import segments, trimmed

RATES = {"pal": 25, "ntsc": 30}     # exact: 25/1 and 30/1, never 30000/1001
COMPARED = ["nearest", "blend", "rife-4.25"]   # beside the entry, in the comparison copy (EMA-VFI left it 11-01)

# Bumped by hand when the output changes for the same decisions.
PIPELINE = 6    # 2: the review copy's sound; 3: the master's sound; 4: long holes are breaks; 5: six tiles;
                # 6: four tiles again


class Outputs:
    """Where a card's masters go, in mastering/build/ (NOTES, "The restructure":
    never committed, safe to delete; the masters apart from what's only for
    reviewing them):

        masters/<card>/<region>/<clip>.mov          the master, picture and sound:
                                                    what the cards step reads
        masters/<card>/ratings.txt                  the card's ratings (ratings.write_card),
                                                    for the cards step's feed
        review/<card>/<region>-review/<clip>.mov    the review copy
        review/<card>/<region>-review/<clip>.csv    the schedule, the fingerprint at its head
        review/<card>/<region>-compare/<clip>.mov   the comparison copy: the entry beside
                                                    COMPARED, each over the whole clip
    """

    def __init__(self, build_dir, card):
        self.masters = Path(build_dir) / "masters" / card
        self.review = Path(build_dir) / "review" / card
        self.ratings = self.masters / "ratings.txt"

    def master(self, region, clip):
        return self.masters / region / f"{clip}.mov"

    def review_copy(self, region, clip):
        return self.review / f"{region}-review" / f"{clip}.mov"

    def schedule(self, region, clip):
        return self.review / f"{region}-review" / f"{clip}.csv"

    def compare(self, region, clip):
        return self.review / f"{region}-compare" / f"{clip}.mov"


def fingerprint(source_hash, clip_timing, clip_cuts, holes, crossing, region, rule, segs, working, trim=None):
    what = {
        "pipeline": PIPELINE,
        "source": source_hash,
        "timing": clip_timing,
        "cuts": clip_cuts,
        "holes": holes,
        "hole": timing.HOLE,
        "crossing": crossing,
        "region": region,
        "rate": RATES[region],
        "rule": rule,
        "methods": {m: METHODS[m].version for _, _, m in segs},
        "picture": {"size": picture.SIZE, "codec": picture.PRORES, "working": working, "scale": "area"},
        "sound": sound.SETTINGS,
        "compared": COMPARED,
    }
    if trim is not None:
        what["trim"] = trim     # only when there is one: every other master's fingerprint stays as it was
    return hashlib.sha256(json.dumps(what, sort_keys=True).encode()).hexdigest()


def recorded(csv):
    """The fingerprint at the head of a schedule, if there is one."""
    try:
        with open(csv) as f:
            first = f.readline()
    except FileNotFoundError:
        return None
    return first.split(": ", 1)[1].strip() if first.startswith("# fingerprint: ") else None


def conformed(times, clip_timing, where):
    """The source's times, put in their slots if the timing file has the
    clip (timing.py), and a line saying so."""
    if not clip_timing:
        return times, "its own timestamps"
    times_, moved = timing.conform(times, timing.runs(clip_timing, len(times), where), where)
    worst = max(range(len(moved)), key=lambda i: abs(moved[i]))
    return times_, (f"{json.dumps(clip_timing)}; the most a frame moved: "
                    f"{float(abs(moved[worst])) * 1000:.1f} ms (frame {worst})")


def long_holes(times, clip_timing, where):
    """The long holes in a source's own times (timing.holes): breaks, like
    cuts. A clip with no timing entry is steady: none."""
    if not clip_timing:
        return []
    return timing.holes(times, timing.runs(clip_timing, len(times), where))


def compared(times, rule, rate, where, clip_cuts, crossing):
    """The comparison copy's other tiles: [(method, rows)], each method over
    the whole clip. None for `pass`: a source already at the region's rate
    gives the same frames whatever the method, so there's nothing to
    compare."""
    if rule == "pass":
        return []
    return [(m, schedule(times, [(0, len(times) - 1, m)], rate, where, clip_cuts, crossing)) for m in COMPARED]


def kept(rows, first):
    """A trimmed clip's rows, its frames numbered as the source's again."""
    return [r._replace(a=r.a + first, b=r.b + first) for r in rows]


def build(clip, region, rule, clip_timing, clip_cuts, crossing, sources, outputs, models_dir,
          working="source", on="cpu", force=False, trim=None):
    where = f"{clip}: {region}"
    src = os.path.join(sources, clip + ".mp4")
    if not os.path.exists(src):
        raise SystemExit(f"{where}: no source at {src}")
    clean = str(outputs.master(region, clip))
    copy = str(outputs.review_copy(region, clip))
    csv = str(outputs.schedule(region, clip))
    compare = str(outputs.compare(region, clip))

    s = source.probe(src)
    times, timing_line = conformed(s.times, clip_timing, where)
    holes = long_holes(s.times, clip_timing, where)
    breaks = sorted(set(clip_cuts) | set(holes))
    segs = segments(rule, len(times), where)
    first, last = trimmed(trim, len(times), where)
    source_hash = sha256(src)
    fp = fingerprint(source_hash, clip_timing, clip_cuts, holes, crossing, region, rule, segs, working,
                     None if trim is None else [first, last])
    if not force and recorded(csv) == fp and os.path.exists(clean) and os.path.exists(copy):
        print(f"[master] {region} {clip}: up to date")
        return

    rate = RATES[region]
    # A trim: the schedule made over the frames kept, from the first's time,
    # then numbered as the source's again (segments, cuts and holes in the
    # kept frames' numbers for it). Without one, the same as ever.
    part = [t - times[first] for t in times[first:last + 1]]
    part_segs = [(max(a, first) - first, min(b, last) - first, m) for a, b, m in segs if b >= first and a <= last]
    part_breaks = [c - first for c in breaks if first <= c < last]
    rows = kept(schedule(part, part_segs, rate, where, part_breaks, crossing), first)
    others = [(m, kept(rs, first)) for m, rs in compared(part, rule, rate, where, part_breaks, crossing)]
    width, height = (s.width, s.height) if working == "source" else (int(working), int(working))
    frames = source.frames(src, width, height, len(s.times))
    made_by = networks(rows + [r for _, rs in others for r in rs], frames, s.colour, on, models_dir)
    master_sound, sound_line = sound.master(src, len(rows), rate, skip=s.times[first])

    for path in (clean, copy) + ((compare,) if others else ()):
        os.makedirs(os.path.dirname(path), exist_ok=True)
    # Made under temporary names, then moved into place, the schedule last:
    # an interrupted build never looks done.
    with tempfile.TemporaryDirectory(dir=outputs.masters) as tmp:
        t_sound = os.path.join(tmp, "sound.wav")
        t_clean = os.path.join(tmp, "clean.mov")
        t_copy = os.path.join(tmp, "review.mov")
        t_csv = os.path.join(tmp, "schedule.csv")
        sound.write_wav(master_sound, t_sound)
        picture.encode(picture.render(frames, rows, made_by), width, height, "yuv444p", rate, s.colour,
                       t_clean, sound=t_sound)
        review.copy(t_clean, rows, rate, s.colour, t_copy)
        if others:
            tiles = [("entry", t_clean, rows)]
            for name, their_rows in others:
                path = t_clean
                if rule != name:
                    path = os.path.join(tmp, f"{name}.mov")
                    picture.encode(picture.render(frames, their_rows, made_by), width, height, "yuv444p", rate,
                                   s.colour, path)
                tiles.append((name, path, their_rows))
            t_compare = os.path.join(tmp, "compare.mov")
            review.grid(tiles, rate, s.colour, t_clean, t_compare)
        write_schedule(t_csv, fp, clip, region, rule, timing_line, clip_cuts, holes, crossing, source_hash, s,
                       width, height, sound_line, rows, None if trim is None else (first, last))
        os.replace(t_clean, clean)
        os.replace(t_copy, copy)
        if others:
            os.replace(t_compare, compare)
        elif os.path.exists(compare):
            os.remove(compare)      # an entry now `pass`: an old comparison would mislead
        os.replace(t_csv, csv)

    made = sum(r.made for r in rows)
    shown = len({r.a for r in rows if not r.made})
    methods = ", ".join(dict.fromkeys(r.method for r in rows))
    print(f"[master] {region} {clip}: {methods}; {len(s.times)} frames in"
          f"{f', {first} to {last} kept' if trim is not None else ''}, {len(rows)} out "
          f"({len(rows) / rate:.3f} s), {made} made, {shown} source frames shown")
    for name, net in made_by.items():
        if net.count:
            print(f"[master]   {name}: {net.count} frames at {width}x{height} on {on} in {net.seconds:.1f} s, "
                  f"{net.seconds / net.count * 1000:.0f} ms a frame")
    print(f"[master]   sound: {sound_line}")


def write_schedule(path, fp, clip, region, rule, timing_line, clip_cuts, holes, crossing, source_hash, s, width,
                   height, sound_line, rows, trim=None):
    rate = RATES[region]
    ffmpeg = subprocess.run(["ffmpeg", "-version"], capture_output=True, text=True).stdout.splitlines()[0]
    with open(path, "w") as f:
        f.write(f"# fingerprint: {fp}\n")
        f.write(f"# clip: {clip}\n# region: {region}, {rate} fps\n")
        f.write(f"# rule: {json.dumps(rule)}\n")
        f.write(f"# source: {source_hash}, {len(s.times)} frames, {s.width}x{s.height}, "
                f"{float(length(s.times)):.4f} s\n")
        f.write(f"# timing: {timing_line}\n")
        if trim:
            f.write(f"# trim: source frames {trim[0]} to {trim[1]} kept\n")
        f.write(f"# cuts: after frames {clip_cuts}, crossed by {crossing}\n" if clip_cuts else "# cuts: none\n")
        f.write(f"# holes: {timing.HOLE} or more frames missing after frames {holes}, crossed by {crossing}\n"
                if holes else "# holes: none\n")
        f.write(f"# working size: {width}x{height}\n")
        f.write(f"# sound: {sound_line}\n")
        f.write(f"# made with: {ffmpeg}; numpy {np.__version__}; Python {platform.python_version()}; "
                f"{platform.platform()}\n")
        f.write("out,time,method,a,b,fraction\n")
        for r in rows:
            f.write(f"{r.tick},{float(Fraction(r.tick, rate)):.6f},{r.method},{r.a},{r.b},{float(r.fraction):.6f}\n")
