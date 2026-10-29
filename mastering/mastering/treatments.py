"""The treatment file (DESIGN, "The treatment file"): an entry per clip; for
each region a rule: a method's name, or segments, each the source frames
it covers and its method."""

import yaml

from .methods import METHODS

ENTRY_KEYS = {"pal", "ntsc", "cuts", "by", "note"}
CROSSINGS = ("nearest", "blend")    # how a cut is crossed (DESIGN, "the cuts"); nearest unless said


def load(path):
    with open(path) as f:
        doc = yaml.safe_load(f) or {}
    if not isinstance(doc, dict):
        raise SystemExit(f"{path}: expected an entry for each clip")
    for clip, entry in doc.items():
        if not isinstance(clip, str):
            raise SystemExit(f"{path}: {clip!r}: quote the clip's name")
        if not isinstance(entry, dict):
            raise SystemExit(f"{path}: {clip}: expected pal, ntsc, by")
        unknown = set(entry) - ENTRY_KEYS
        if unknown:
            raise SystemExit(f"{path}: {clip}: unknown keys {sorted(unknown)}")
        if entry.get("cuts", "nearest") not in CROSSINGS:
            raise SystemExit(f"{path}: {clip}: cuts: {' or '.join(CROSSINGS)}")
    return doc


def segments(rule, n, where):
    """A rule as [(first, last, method)], covering source frames 0 to n - 1
    in order, each once. Frames are written "0-71", or "94-" to the end."""
    if isinstance(rule, str):
        rule = [{"method": rule, "frames": "0-"}]
    if not isinstance(rule, list):
        raise SystemExit(f"{where}: a method's name, or a list of segments")
    out = []
    expect = 0
    for seg in rule:
        if not isinstance(seg, dict) or set(seg) != {"frames", "method"}:
            raise SystemExit(f"{where}: each segment is frames and a method")
        if seg["method"] not in METHODS:
            raise SystemExit(f"{where}: unknown method {seg['method']!r} (known: {', '.join(METHODS)})")
        first, _, last = str(seg["frames"]).partition("-")
        first, last = int(first), int(last) if last else n - 1
        if first != expect or not first <= last < n:
            raise SystemExit(f"{where}: segments must cover frames 0 to {n - 1} in order, "
                             f"each once (got {seg['frames']})")
        out.append((first, last, seg["method"]))
        expect = last + 1
    if expect != n:
        raise SystemExit(f"{where}: the segments end at frame {expect - 1}; the clip has {n}")
    return out
