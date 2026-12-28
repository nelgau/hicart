#!/usr/bin/env python3
"""The facts a test run's log promises, and the rules for comparing them.

    verify_facts.py facts KIND LOG            print the facts of one run
    verify_facts.py compare BASELINE FACTS    one line: PASS, FAIL or TIMING, and why

KIND is what the ROM is: playback, playback-short, rewind, sync, stream,
two-decoders, reopen, flip, front-door or title-in-player. Facts are
"key: value" lines, the same format as the baselines in tests/baselines/, so
a baseline can be read as a list of what a run promises.

compare exits 1 when a rule fails. Its verdict is TIMING when every broken
rule is a timing fact's (TIMING_FACTS: holds, frames shown late, skips, A/V,
decode time), which layout alone can move: scripts/verify.sh then runs the
same test at other layouts before calling it a failure (VINES, "A failure
that moves with layout"). The rules (scripts/verify.sh prints them):

  - Exact, unless listed below: whether the run finished, the passes played,
    frames shown late, the heard clock's check, the frame hash, and every
    line of the sync, stream, two-decoders, reopen, flip and front door
    tests.
  - Holds (how many vblanks each frame stayed up): frames held 0, 3 or 4+
    must match exactly; at our clips' cadences a frame is held 1 or 2, and
    anything longer is late. Up to NEAR_TIES frames may trade between 1 and
    2: a frame whose time falls within a fraction of a millisecond of a
    vblank goes up one vblank earlier or later depending on where the code
    sits in memory (NOTES: the clock follow-up, the files move).
  - Frames let go (skips): within SKIPS_TOLERANCE, for the same reason.
  - A/V median and p95: within AV_TOLERANCE_MS. Layout alone has moved the
    PAL hard clip's median between +9.0 and +11.1 ms. A short run
    (playback-short: the smoke tier's two passes, about 190 frames on PAL)
    has no p95: there it's about the 9th-latest frame, which layout alone
    moves by more than the tolerance. Only the full runs compare it.
  - Peak memory: within MEMORY_TOLERANCE_KB.
  - Decode time per picture: within DECODE_TOLERANCE of the baseline. Layout
    alone has moved decode time by up to 20% in ares (direct-mapped caches).
"""

import difflib
import re
import sys

NEAR_TIES = 2
SKIPS_TOLERANCE = 1
AV_TOLERANCE_MS = 2.0
MEMORY_TOLERANCE_KB = 16
DECODE_TOLERANCE = 0.25

# The facts layout alone can move past their tolerance: a run that breaks
# only these rules is TIMING, not FAIL. Everything else is exact.
TIMING_FACTS = ("frame log held", "on screen held", "shown late", "skips",
                "av median ms", "av p95 ms", "decode ms per picture")

# How many of the facts that moved within tolerance a PASS line names, and
# how many broken rules a FAIL lists, to keep a tier to one screen.
MOVED_SHOWN = 3
FAILURES_SHOWN = 6


# --- Facts -------------------------------------------------------------------

def finished(log):
    return "finished: " + ("yes" if re.search(r"^DONE", log, re.M) else "no")


def playback_facts(log, with_p95=True):
    facts = [finished(log)]
    m = re.search(r"^n=\d+ loops=(\d+) skips=(\d+) back=(\d+)", log, re.M)
    if m:
        facts.append("passes: " + m.group(1))
        facts.append("skips: " + m.group(2))
        facts.append("back: " + m.group(3))
    m = re.search(r"^held (0:.*)$", log, re.M)
    if m:
        facts.append("frame log held: " + m.group(1))
    m = re.search(r"^av: on screen, held (0:.*)$", log, re.M)
    if m:
        facts.append("on screen held: " + m.group(1))
    m = re.search(r"show-to-appear vblanks 0:\d+ 1:\d+ (2:\d+ 3\+:\d+)", log)
    if m:
        facts.append("shown late: " + m.group(1))
    m = re.search(r"heard clock self-check: (\d+) of", log)
    if m:
        facts.append("heard clock steps off: " + m.group(1))
    m = re.search(r"^av: steady .* median ([+-][\d.]+) p95 ([+-][\d.]+)", log, re.M)
    if m:
        facts.append("av median ms: " + m.group(1))
        if with_p95:
            facts.append("av p95 ms: " + m.group(2))
    m = re.search(r"^mem: peak used +(\d+) KB", log, re.M)
    if m:
        facts.append("peak used KB: " + m.group(1))
    m = re.search(r"^frames: (\d+) hash=(\w+)", log, re.M)
    if m:
        facts.append("frame hash: %s frames, %s" % (m.group(1), m.group(2)))
    return facts


def lines_starting(log, prefixes):
    return [l for l in log.splitlines() if l.startswith(prefixes)]


def sync_facts(log):
    return [finished(log)] + lines_starting(log, ("SYNC",))


def stream_facts(log):
    facts = [finished(log)]
    for l in lines_starting(log, ("STREAM", "fake SD: ")):
        if l.startswith("fake SD: image at"):
            continue                    # where the image sits in the ROM: layout
        facts.append(re.sub(r" try_misses=\d+", "", l))     # timing
    return facts


def two_decoders_facts(log):
    facts = [finished(log)]
    for l in lines_starting(log, ("TD", "TWO DECODERS")):
        m = re.match(r"TD time (.*): \d+ pictures in \d+ ms, ([\d.]+) ms per picture", l)
        if m:
            facts.append("decode ms per picture, %s: %s" % (m.group(1), m.group(2)))
        else:
            # When the decoder reuses a released buffer depends on how far
            # it had decoded ahead: timing. That it's reused is the fact.
            facts.append(re.sub(r"reused at picture \d+, \d+ after release",
                                "reused after release", l))
    return facts


def reopen_facts(log):
    """The reopen test (tests/reopen.c): its REOPEN lines, exactly (its
    "reopen:" lines are the numbers behind them: timing and layout)."""
    return [finished(log)] + lines_starting(log, ("REOPEN",))


def flip_facts(log):
    """The flip test (tests/flip.c): its FLIP lines, exactly (its "flip:"
    lines are the timings behind them). Not the frame log's holds: the feed
    holds a 25 fps clip, whose frames are held 2 or 3 vblanks on NTSC as
    timing falls, and a few frames each from many clips are too few to
    compare."""
    return [finished(log)] + lines_starting(log, ("FLIP",))


def front_door_facts(log):
    """The front door test (tests/front_door.c): its FRONT DOOR lines,
    exactly (its "front door:" lines are the timings behind them), and how
    many times the first Vine's frame 0 was drawn (the frame log's
    "pre-roll:" line, once per trip into the Vines)."""
    facts = [finished(log)] + lines_starting(log, ("FRONT DOOR",))
    facts.append("first frames drawn: %d" % len(re.findall(r"^pre-roll: .*frame 0 drawn", log, re.M)))
    return facts


def title_in_player_facts(log):
    """The 3D title inside the player (tests/title_in_player.c): its TITLE
    IN PLAYER lines, exactly (its "title in player:" lines are the numbers
    behind them), and how many rounds of the scenes it ran."""
    facts = [finished(log)] + lines_starting(log, ("TITLE IN PLAYER",))
    facts.append("rounds of the scenes: %d" % len(re.findall(r"^round \d+ of \d+ scenes: ", log, re.M)))
    return facts


def playback_short_facts(log):
    return playback_facts(log, with_p95=False)


def rewind_facts(log):
    """The rewind test (tests/rewind.c): a short playback's facts, how many
    times the Vine started over, the runs played, and whether memory was the
    same across each restart (its KB move with the code's size: layout)."""
    facts = playback_facts(log, with_p95=False)
    facts.append("restarts: %d" % len(re.findall(r"^restart: ", log, re.M)))
    for m in re.finditer(r"^REWIND memory across restart (\d+): .*: (the same|DIFFERENT)$", log, re.M):
        facts.append("memory across restart %s: %s" % (m.group(1), m.group(2)))
    m = re.search(r"^REWIND runs played: (\d+)", log, re.M)
    if m:
        facts.append("runs played: " + m.group(1))
    return facts


KINDS = {
    "playback": playback_facts,
    "playback-short": playback_short_facts,
    "rewind": rewind_facts,
    "sync": sync_facts,
    "stream": stream_facts,
    "two-decoders": two_decoders_facts,
    "reopen": reopen_facts,
    "flip": flip_facts,
    "front-door": front_door_facts,
    "title-in-player": title_in_player_facts,
}


# --- Comparing -----------------------------------------------------------------

TEST_LINE = ("SYNC", "STREAM", "TD", "TWO", "REOPEN", "FLIP", "FRONT DOOR", "TITLE IN PLAYER", "fake SD")


def parse(path):
    """A facts file: its "key: value" facts by key, and its test lines (the
    sync, stream and two-decoders tests' own output), in order."""
    facts, test_lines = {}, []
    for l in open(path).read().splitlines():
        if not l:
            continue
        if l.startswith(TEST_LINE):
            test_lines.append(l)
        else:
            key, _, value = l.partition(": ")
            facts[key] = value
    return facts, test_lines


def compare_test_lines(base, now):
    """The lines that differ, as was/now pairs, in order."""
    out = []
    for op, b1, b2, n1, n2 in difflib.SequenceMatcher(None, base, now, autojunk=False).get_opcodes():
        if op != "equal":
            out += ["was: " + l for l in base[b1:b2]]
            out += ["now: " + l for l in now[n1:n2]]
    return out


def holds(value):
    return {k: int(v) for k, v in (b.split(":") for b in value.split())}


def compare_holds(base, now):
    b, n = holds(base), holds(now)
    for late in ("0", "3", "4+"):
        if b.get(late) != n.get(late):
            return False, "frames held %s: %s, baseline %s" % (late, n.get(late), b.get(late))
    up = sum(max(n[k] - b[k], 0) for k in ("1", "2"))
    down = sum(max(b[k] - n[k], 0) for k in ("1", "2"))
    moved = max(up, down)
    if moved > NEAR_TIES:
        return False, "%d frames changed hold, more than %d near-ties (%s, baseline %s)" % (
            moved, NEAR_TIES, now, base)
    return True, "%d near-tie%s" % (moved, "" if moved == 1 else "s") if moved else ""


def within(base, now, tolerance, relative=False):
    b, n = float(base), float(now)
    allowed = abs(b) * tolerance if relative else tolerance
    ok = abs(n - b) <= allowed
    note = "%s (baseline %s)" % (now, base) if n != b else ""
    return ok, note


def compare_fact(key, base, now):
    """(ok, note) for one fact: note says what moved, if anything."""
    if key.endswith(" held"):
        ok, note = compare_holds(base, now)
        return ok, (key + ": " + note) if note else ""
    if key == "skips":
        ok, note = within(base, now, SKIPS_TOLERANCE)
    elif key in ("av median ms", "av p95 ms"):
        ok, note = within(base, now, AV_TOLERANCE_MS)
    elif key == "peak used KB":
        ok, note = within(base, now, MEMORY_TOLERANCE_KB)
    elif key.startswith("decode ms per picture"):
        ok, note = within(base, now, DECODE_TOLERANCE, relative=True)
    else:
        ok = base == now
        note = "" if ok else "%s, baseline %s" % (now or "missing", base or "missing")
    return ok, (key + ": " + note) if note else ""


def compare(baseline_path, facts_path):
    base, base_lines = parse(baseline_path)
    now, now_lines = parse(facts_path)
    failures, moved = [], []
    exact_failed = False
    for key in base:
        if key not in now:
            failures.append("missing: " + key)
            exact_failed = True
            continue
        ok, note = compare_fact(key, base[key], now[key])
        if not ok:
            failures.append(note)
            exact_failed = exact_failed or not key.startswith(TIMING_FACTS)
        elif note:
            moved.append(note)
    for key in now:
        if key not in base:
            failures.append("new: %s: %s" % (key, now[key]))
            exact_failed = True
    test_lines = compare_test_lines(base_lines, now_lines)
    failures += test_lines
    exact_failed = exact_failed or bool(test_lines)
    if failures:
        print("FAIL" if exact_failed else "TIMING")
        for f in failures[:FAILURES_SHOWN]:
            print("    " + f)
        if len(failures) > FAILURES_SHOWN:
            print("    ...and %d more: %s against %s" % (
                len(failures) - FAILURES_SHOWN, facts_path, baseline_path))
        return 1
    # What moved within its tolerance, briefly: the first few, then a count.
    shown = "; ".join(moved[:MOVED_SHOWN])
    if len(moved) > MOVED_SHOWN:
        shown += "; %d more" % (len(moved) - MOVED_SHOWN)
    print("PASS" + ("  " + shown if moved else ""))
    return 0


def main(argv):
    if len(argv) == 4 and argv[1] == "facts" and argv[2] in KINDS:
        log = open(argv[3], errors="replace").read()
        print("\n".join(KINDS[argv[2]](log)))
        return 0
    if len(argv) == 4 and argv[1] == "compare":
        return compare(argv[2], argv[3])
    print(__doc__.split("\n\n")[1], file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
