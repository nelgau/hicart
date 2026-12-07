"""The treatment file (DESIGN, "The treatment file"): an entry per clip; for
each region a rule: a method's name, or segments, each the source frames
it covers and its method.

Read with PyYAML; changed (by the review page) with ruamel.yaml, which
writes back what it read as it was, comments, quotes and blank lines: the
file goes through it byte for byte, and only the lines changed differ."""

import io
import os

import yaml
from ruamel.yaml import YAML
from ruamel.yaml.comments import CommentedMap, CommentedSeq
from ruamel.yaml.scalarstring import DoubleQuotedScalarString

from .methods import METHODS

ENTRY_KEYS = ("pal", "ntsc", "trim", "cuts", "by", "note")     # in the order an entry has them
CROSSINGS = ("nearest", "blend")    # how a cut is crossed (DESIGN, "the cuts"); nearest unless said
REGIONS = ("pal", "ntsc")
BY = ("guess", "nelson")            # who decided: a guess (`seed`), or Nelson, having looked


def load(path):
    with open(path) as f:
        return check(yaml.safe_load(f) or {}, path)


def check(doc, path):
    if not isinstance(doc, dict):
        raise SystemExit(f"{path}: expected an entry for each clip")
    for clip, entry in doc.items():
        if not isinstance(clip, str):
            raise SystemExit(f"{path}: {clip!r}: quote the clip's name")
        if not isinstance(entry, dict):
            raise SystemExit(f"{path}: {clip}: expected pal, ntsc, by")
        unknown = set(entry) - set(ENTRY_KEYS)
        if unknown:
            raise SystemExit(f"{path}: {clip}: unknown keys {sorted(unknown)}")
        if "trim" in entry:
            first, _, last = str(entry["trim"]).partition("-")
            if not (first.isdigit() and (last == "" or last.isdigit() and int(last) > int(first))
                    and "-" in str(entry["trim"])):
                raise SystemExit(f"{path}: {clip}: trim: the source frames kept, like 0-163, or 2- to the end")
        if entry.get("cuts", "nearest") not in CROSSINGS:
            raise SystemExit(f"{path}: {clip}: cuts: {' or '.join(CROSSINGS)}")
        by = entry.get("by", "guess")
        if not (by in BY or isinstance(by, dict) and set(by) <= set(REGIONS) and all(v in BY for v in by.values())):
            raise SystemExit(f"{path}: {clip}: by: guess, nelson, or each region's, like {{pal: nelson, ntsc: guess}}")
    return doc


def accepted(entry):
    """The regions Nelson has accepted: `by: nelson` is every region; each
    region's own, `by: {pal: nelson, ntsc: guess}` (11-01: PAL and NTSC are
    looked at in passes of their own)."""
    by = entry.get("by", "guess")
    if by == "nelson":
        return {r for r in REGIONS if r in entry}
    if isinstance(by, dict):
        return {r for r, v in by.items() if v == "nelson" and r in entry}
    return set()


def by_value(entry, regions):
    """The `by` that says these regions are accepted: nelson for all the
    entry's regions, guess for none, each region's for some."""
    have = [r for r in REGIONS if r in entry]
    regions = set(regions) & set(have)
    if not regions:
        return "guess"
    if regions == set(have):
        return "nelson"
    out = CommentedMap([(r, "nelson" if r in regions else "guess") for r in have])
    out.fa.set_flow_style()
    return out


def round_trip():
    y = YAML()
    y.preserve_quotes = True
    y.width = 4096                                  # a long note stays on its line
    y.indent(mapping=2, sequence=4, offset=2)       # the file's own indents
    return y


def change(path, clip, **values):
    """Sets keys of a clip's entry (None takes one out), keeping the rest of
    the file as it is. A note is written in double quotes, as `seed` writes
    them. The file is checked as `load` checks it before it's replaced."""
    y = round_trip()
    with open(path) as f:
        doc = y.load(f)
    if clip not in doc:
        raise SystemExit(f"{path}: no entry for {clip}")
    entry = doc[clip]
    for key, value in values.items():
        if key not in ENTRY_KEYS:
            raise SystemExit(f"{path}: {clip}: unknown key {key}")
        if value is None:
            entry.pop(key, None)
            continue
        if key == "note":
            value = DoubleQuotedScalarString(value)
        if key in entry:
            entry[key] = value
        else:
            after = [k for k in ENTRY_KEYS[:ENTRY_KEYS.index(key)] if k in entry]
            entry.insert(list(entry).index(after[-1]) + 1 if after else 0, key, value)
    out = io.StringIO()
    y.dump(doc, out)
    check(yaml.safe_load(out.getvalue()), path)
    tmp = f"{path}.tmp"
    with open(tmp, "w") as f:
        f.write(out.getvalue())
    os.replace(tmp, path)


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


def trimmed(trim, n, where):
    """The source frames a clip keeps, (first, last): an entry's `trim`
    (Nelson, 11-03: an editorial fix, like the elevator Vine's frame through
    the floor at its end), "2-163", or "2-" to the end; without one, all
    of them. Frames are the source's, from 0, as segments' are: a trim
    changes no other number in the entry."""
    if trim is None:
        return 0, n - 1
    first, _, last = str(trim).partition("-")
    first, last = int(first), int(last) if last else n - 1
    if not first < last < n:
        raise SystemExit(f"{where}: trim {trim}: the source has frames 0 to {n - 1}, and a trim keeps two or more")
    return first, last


def block(lines, clip):
    """Where a clip's entry is in the file's lines: (first, end), the header
    line and the indented lines under it."""
    head = f'"{clip}":'
    start = next((n for n, line in enumerate(lines) if line.split(" #")[0].rstrip() == head), None)
    if start is None:
        raise SystemExit(f"no entry for {clip}")
    end = start + 1
    while end < len(lines) and lines[end].startswith((" ", "\t")):
        end += 1
    return start, end


def entry_text(path, clip):
    """A clip's entry as the file has it, comments and all, for the review
    page to show and edit."""
    with open(path) as f:
        lines = f.read().split("\n")
    start, end = block(lines, clip)
    return "\n".join(lines[start:end]) + "\n"


def replace(path, clip, text, frames):
    """A clip's entry, edited on the review page, in place of the file's: only
    its lines change. It must be that clip's entry, its rules must cover the
    source's frames, and the file must still load, or nothing is written."""
    new = text.strip("\n").split("\n")
    try:
        doc = yaml.safe_load("\n".join(new))
    except yaml.YAMLError as e:
        raise SystemExit(f"that doesn't read as YAML: {e}")
    if not isinstance(doc, dict) or list(doc) != [clip]:
        raise SystemExit(f'the entry starts "{clip}": and has only that clip')
    with open(path) as f:
        lines = f.read().split("\n")
    start, end = block(lines, clip)
    out = "\n".join(lines[:start] + new + lines[end:])
    entry = check(yaml.safe_load(out), path)[clip]
    for region in ("pal", "ntsc"):
        if region in entry:
            segments(entry[region], frames, f"{clip}: {region}")
    tmp = f"{path}.tmp"
    with open(tmp, "w") as f:
        f.write(out)
    os.replace(tmp, path)


def with_shot(rule, n, first, last, method, where):
    """A rule with source frames first to last (a shot) given to method: the
    rule's segments, frame by frame, that shot's frames changed, and the
    runs written as segments again, in the file's style. One run is just the
    method's name."""
    if not 0 <= first <= last < n:
        raise SystemExit(f"{where}: frames {first}-{last} aren't in the clip (0 to {n - 1})")
    per = []
    for a, b, m in segments(rule, n, where):
        per += [m] * (b - a + 1)
    per[first:last + 1] = [method] * (last - first + 1)
    runs, start = [], 0
    for i in range(1, n + 1):
        if i == n or per[i] != per[start]:
            runs.append((start, i - 1, per[start]))
            start = i
    if len(runs) == 1:
        return runs[0][2]
    out = CommentedSeq()
    for a, b, m in runs:
        seg = CommentedMap([("frames", f"{a}-{b}" if b < n - 1 else f"{a}-"), ("method", m)])
        seg.fa.set_flow_style()
        out.append(seg)
    return out
