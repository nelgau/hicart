"""First guesses for the clips the treatment file doesn't have yet (DESIGN,
"The workflow", 1).

PAL by the clip study's first rule (studies/clips/catalogue.py, guess):
nearest where a clip flashes, cuts fast, can't be followed, or is stop motion;
nearest where hardly anything moves (any method looks the same); else
rife-4.25. NTSC: pass for a steady 30, rife-4.25 for the rest (until
clips on a 30 fps grid have their own way: DESIGN, "Open").

The entries are appended, so what the file has, its notes and comments,
stays as it is. Every one is `by: guess`, its note saying why.
"""

import csv
import json
from fractions import Fraction
from pathlib import Path

import yaml

from . import source

FLASH = 6           # brightness swings in a second
CUTS = 4            # new shots in a second
FOLLOW = 0.15       # the share of the frame whose motion can't be followed
STILL = 0.25        # pixels of motion, camera or within the frame


def pal(measures, what):
    f = {k: float(v) for k, v in measures.items() if k in ("flash_swings_1s", "cuts_max_1s", "disagree",
                                                            "cam_p90", "local_p90")}
    reasons = []
    if f["flash_swings_1s"] >= FLASH:
        reasons.append("flashes")
    if f["cuts_max_1s"] >= CUTS:
        reasons.append("cuts fast")
    if f["disagree"] >= FOLLOW:
        reasons.append("hard to follow")
    if "stop motion" in what:
        reasons.append("stop motion")
    if reasons:
        return "nearest", ", ".join(reasons)
    if max(f["cam_p90"], f["local_p90"]) < STILL:
        return "nearest", "still"
    return "rife-4.25", "smooth motion"


def steady_30(times):
    return all(b - a == Fraction(1, 30) for a, b in zip(times, times[1:]))


def seed(treatments_path, entries, sources, study):
    measures = {r["clip"]: r for r in csv.DictReader(open(study / "clips-video.csv"))}
    what = {r["clip"]: r["what"] for r in csv.DictReader(open(study / "descriptions.csv"))}
    added = []
    for path in sorted(Path(sources).glob("*.mp4")):
        clip = path.stem
        if clip in entries:
            continue
        if clip not in measures:
            raise SystemExit(f"{clip}: not in the clip study's measures ({study})")
        pal_method, why = pal(measures[clip], what.get(clip, ""))
        steady = steady_30(source.probe(str(path)).times)
        ntsc_method = "pass" if steady else "rife-4.25"
        note = f"seeded 10-28 from the clip study: {why}; {'steady 30' if steady else 'uneven'}"
        added.append(f'\n"{clip}":\n  pal: {pal_method}\n  ntsc: {ntsc_method}\n  by: guess\n'
                     f'  note: {json.dumps(note)}\n')
        print(f"[seed] {clip}: pal {pal_method}, ntsc {ntsc_method} ({why})")
    if added:
        yaml.safe_load("".join(added))     # it reads back, before it's written
        with open(treatments_path, "a") as f:
            f.write("".join(added))
    print(f"[seed] {len(added)} added, {len(entries)} already there")
