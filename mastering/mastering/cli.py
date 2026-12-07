"""The command.

    master build [clip ...] [--card full|test] [--region pal|ntsc]
                 [--working source|<side>] [--device auto|cpu|mps|cuda] [--force]

builds the masters, for every clip in treatments.yaml or the ones named,
that are missing or out of date, and prints what it made. It writes the
card's ratings beside them first (build/masters/<card>/ratings.txt, from
ratings.yaml: what the cards step makes the card's feed from), every time,
for every clip on the card.

    master seed [--card full|test]

adds a first guess to treatments.yaml for each source clip it doesn't have.

    master timing [--card full|test]

measures each source clip timing.yaml doesn't have, and adds its runs.

    master cuts [--card full|test]

finds the cuts in each source clip cuts.yaml doesn't have, and adds them.

    master review [--card full|test] [--port 8064] [--lan]

serves the review page (serve.py), and prints its address.
"""

import argparse
from pathlib import Path

from . import cuts, ratings, seed, source, timing, treatments
from .build import RATES, Outputs, build
from .interpolate import device

PROJECT = Path(__file__).resolve().parents[1]    # mastering/: its decisions and timing
REPO = PROJECT.parent
BUILD = PROJECT / "build"       # derived, never committed, safe to delete (NOTES, "The restructure")


def main():
    parser = argparse.ArgumentParser(prog="master", description="Alex's Vines, mastered (DESIGN, \"Mastering\").")
    commands = parser.add_subparsers(dest="command", required=True)
    b = commands.add_parser("build", help="make the masters that are missing or out of date")
    b.add_argument("clips", nargs="*", help="only these (default: every clip in the treatment file)")
    b.add_argument("--card", default="full", choices=["full", "test"],
                   help="sources from media/<card>/vines, masters into build/masters/<card>")
    b.add_argument("--region", choices=list(RATES), help="only this region (default: both)")
    b.add_argument("--treatments", default=str(PROJECT / "treatments.yaml"))
    b.add_argument("--ratings", default=str(PROJECT / "ratings.yaml"))
    b.add_argument("--working", default="source",
                   help="the size frames are made at: source (default) or a side in pixels, e.g. 224")
    b.add_argument("--device", default="auto", choices=["auto", "cpu", "mps", "cuda"],
                   help="where a network runs (default: a GPU if there is one)")
    b.add_argument("--force", action="store_true", help="make them even if up to date")
    s = commands.add_parser("seed", help="add a first guess for each source clip the treatment file doesn't have")
    s.add_argument("--card", default="full", choices=["full", "test"], help="the sources in media/<card>/vines")
    s.add_argument("--treatments", default=str(PROJECT / "treatments.yaml"))
    t = commands.add_parser("timing", help="measure the source clips timing.yaml doesn't have, and add them")
    t.add_argument("--card", default="full", choices=["full", "test"], help="the sources in media/<card>/vines")
    c = commands.add_parser("cuts", help="find the cuts in the source clips cuts.yaml doesn't have, and add them")
    c.add_argument("--card", default="full", choices=["full", "test"], help="the sources in media/<card>/vines")
    r = commands.add_parser("review", help="serve the review page")
    r.add_argument("--card", default="full", choices=["full", "test"],
                   help="the sources in media/<card>/vines, their masters in build/masters/<card>")
    r.add_argument("--port", type=int, default=8064)
    r.add_argument("--lan", action="store_true", help="listen on the network too, for the phone")
    r.add_argument("--working", default="source", help="as for build, when a clip is made again")
    r.add_argument("--device", default="auto", choices=["auto", "cpu", "mps", "cuda"])
    for p in (b, t):
        p.add_argument("--timing", default=str(PROJECT / "timing.yaml"))
    for p in (b, c):
        p.add_argument("--cuts", default=str(PROJECT / "cuts.yaml"))
    args = parser.parse_args()

    if args.command == "review":
        from .serve import serve
        serve(PROJECT, REPO, args.card, args.port, args.lan, args.working, args.device)
        return

    if args.command == "cuts":
        find_cuts(args.cuts, REPO / "media" / args.card / "vines")
        return

    if args.command == "timing":
        measure(args.timing, REPO / "media" / args.card / "vines")
        return

    if args.command == "seed":
        seed.seed(args.treatments, treatments.load(args.treatments),
                  REPO / "media" / args.card / "vines", PROJECT / "studies" / "clips")
        return

    if args.working != "source" and not args.working.isdigit():
        raise SystemExit(f"--working: source, or a side in pixels (got {args.working})")
    entries = treatments.load(args.treatments)
    timings = timing.load(args.timing)
    found = cuts.load(args.cuts)
    sources = REPO / "media" / args.card / "vines"
    # The card's clips: the entries whose source is on this card. Unnamed,
    # they're the clips made.
    card_clips = [c for c in entries if (sources / f"{c}.mp4").exists()]
    ratings.write_card(Outputs(BUILD, args.card).ratings, ratings.load(args.ratings), card_clips)
    clips = args.clips or card_clips
    for clip in clips:
        if clip not in entries:
            raise SystemExit(f"{clip}: not in {args.treatments}")
    regions = [args.region] if args.region else list(RATES)
    # Any rule but pass has a comparison copy, and RIFE is one of its tiles.
    needs_network = any(entries[c].get(r, "pass") != "pass" for c in clips for r in regions)
    on = device(args.device) if needs_network else "cpu"

    for clip in clips:
        make(clip, entries[clip], regions, timings, found, args.card, args.working, on, args.force)


def make(clip, entry, regions, timings, found, card, working, on, force=False):
    """One clip's masters, for the regions its entry has (the review page
    calls this too)."""
    for region in regions:
        if region in entry:
            build(clip, region, entry[region], timings.get(clip), found.get(clip, []),
                  entry.get("cuts", "nearest"),
                  sources=REPO / "media" / card / "vines",
                  outputs=Outputs(BUILD, card),
                  models_dir=BUILD / "models",
                  working=working, on=on, force=force, trim=entry.get("trim"))


def measure(timing_path, sources):
    have = timing.load(timing_path)
    measured, steady = {}, 0
    for path in sorted(Path(sources).glob("*.mp4")):
        if path.stem in have:
            continue
        times = source.probe(str(path)).times
        runs = timing.measure(times)
        if runs is None:
            steady += 1
            continue
        measured[path.stem] = [(first, last, fps, timing.worst(times, runs, first, last))
                               for first, last, fps in runs]
        print(f"[timing] {path.stem}: " + ", ".join(f"{first}-{last} at {fps}" for first, last, fps in runs))
    timing.write(timing_path, measured)
    print(f"[timing] {len(measured)} added, {steady} steady (no entry needed), {len(have)} already there")


def find_cuts(cuts_path, sources):
    have = cuts.load(cuts_path)
    measured = {}
    for path in sorted(Path(sources).glob("*.mp4")):
        if path.stem in have:
            continue
        measured[path.stem] = cuts.detect(cuts.lumas(str(path)))
        if measured[path.stem]:
            print(f"[cuts] {path.stem}: after " + ", ".join(str(i) for i, _, _ in measured[path.stem]))
    cuts.write(cuts_path, measured)
    found = sum(len(v) for v in measured.values())
    print(f"[cuts] {len(measured)} measured, {found} cuts in {sum(1 for v in measured.values() if v)} clips; "
          f"{len(have)} already there")
