"""The cuts file, cuts.yaml: where each source's shots change (DESIGN,
"Mastering", the cuts). Like timing.yaml, a claim about the source, not a
decision about it: for each clip, the frames a cut comes after.

    "2014-06-25.Mtj3awQHMqD":
      - 74      # layouts -0.30, change 109.1

says the shot changes between frames 74 and 75. An empty list: measured,
no cuts. No frame is made across a cut; how one is crossed is the
treatment's choice (`cuts: nearest`, the default, or `cuts: blend`).

`master cuts` measures them with the clip study's detector
(studies/clips/measure_video.py): at 224x224, two frames whose coarse
layouts (28x28, normalised) hardly correlate, and whose picture changes a
lot. Moving the camera keeps the coarse layout; a new shot doesn't. A
detection near either threshold is marked "borderline", to be looked at.
Every cut can be added or taken out by hand.
"""

import json
import os
import re
import subprocess

import numpy as np
import yaml

SIZE, COARSE = 224, 28
CORR = 0.5          # coarse layouts correlating less than this ...
DIFF = 10.0         # ... and a mean change of luma (of 255) more than this: a cut


def load(path):
    try:
        with open(path) as f:
            return load_text(f.read(), path)
    except FileNotFoundError:
        return {}


def load_text(text, path):
    doc = yaml.safe_load(text) or {}
    if not isinstance(doc, dict) or not all(isinstance(c, str) and isinstance(v, list) and
                                            all(isinstance(i, int) for i in v) for c, v in doc.items()):
        raise SystemExit(f"{path}: expected, for each clip (its name quoted), a list of frame numbers")
    return doc


def lumas(path):
    """Every frame's luma at 224x224, as the clip study measured it."""
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-vf", f"scale={SIZE}:{SIZE}:flags=area",
                          "-fps_mode", "passthrough", "-pix_fmt", "rgb24", "-f", "rawvideo", "-"],
                         check=True, capture_output=True).stdout
    rgb = np.frombuffer(raw, np.uint8).reshape(-1, SIZE, SIZE, 3).astype(np.float32)
    return rgb[..., 0] * 0.299 + rgb[..., 1] * 0.587 + rgb[..., 2] * 0.114


def detect(luma):
    """[(i, layouts' correlation, change)] for each cut after frame i."""
    n = len(luma)
    block = SIZE // COARSE
    coarse = luma.reshape(n, COARSE, block, COARSE, block).mean(axis=(2, 4))
    flat = coarse.reshape(n, -1)
    norm = (flat - flat.mean(axis=1, keepdims=True)) / np.maximum(flat.std(axis=1, keepdims=True), 1.0)
    corr = (norm[:-1] * norm[1:]).mean(axis=1)
    diff = np.abs(np.diff(luma, axis=0)).reshape(n - 1, -1).mean(axis=1)
    return [(int(i), float(corr[i]), float(diff[i])) for i in np.flatnonzero((corr < CORR) & (diff > DIFF))]


def borderline(corr, diff):
    """Within a tenth of a threshold: the layouts correlating more than
    0.45, or the picture changing less than 12."""
    return corr > CORR - 0.05 or diff < DIFF * 1.2


def write(path, measured):
    """Adds entries for the clips measured: {clip: [(i, corr, diff)]}. What
    the file has stays."""
    blocks = []
    for clip, found in measured.items():
        items = [(i, f"layouts {corr:+.2f}, change {diff:.1f}" + (", borderline" if borderline(corr, diff) else ""))
                 for i, corr, diff in found]
        blocks.append("\n" + block(clip, items))
    text = "".join(blocks)
    yaml.safe_load(text)        # it reads back, before it's written
    with open(path, "a") as f:
        f.write(text)


CHECKED = "  # checked"      # on a clip's first line: Nelson has looked at its cuts, and they're right


def block(clip, items, checked=False):
    """A clip's entry as the file has it: [(i, note)] -> its lines."""
    mark = CHECKED if checked else ""
    if not items:
        return f"{json.dumps(clip)}: []{mark}\n"
    return f"{json.dumps(clip)}:{mark}\n" + "".join(f"  - {i}".ljust(12) + f"# {note}\n" for i, note in items)


ITEM = re.compile(r"  - (\d+)\s*(?:# (.*))?$")
HEAD = re.compile(r'^(".+"):( \[\])?\s*(?:#.*)?$')


def checked(path):
    """The clips whose cuts Nelson has checked (CHECKED on their first line)."""
    try:
        with open(path) as f:
            lines = f.read().split("\n")
    except FileNotFoundError:
        return set()
    return {json.loads(m[1]) for line in lines if (m := HEAD.match(line)) and line.endswith(CHECKED)}


def notes(path):
    """{clip: [(i, note)]}: the cuts with what the file says of each (its
    measures, "borderline", "looked at"), for the review page."""
    out, clip = {}, None
    try:
        with open(path) as f:
            lines = f.read().split("\n")
    except FileNotFoundError:
        return {}
    for line in lines:
        head = HEAD.match(line)
        if head:
            clip = json.loads(head[1])
            out[clip] = []
        elif clip and (m := ITEM.match(line)):
            out[clip].append((int(m[1]), m[2] or ""))
        elif not line.startswith("  "):
            clip = None
    return out


def change(path, clip, remove=(), confirm=(), add=(), checked=None):
    """The review page's changes to one clip's cuts: some taken out, some
    looked at (a borderline one's mark becomes "looked at"), some added (a
    cut the detector missed); the clip marked checked, or not (None: as it
    was). Only that clip's lines are written again; the rest of the file
    stays as it is."""
    with open(path) as f:
        lines = f.read().split("\n")
    head = json.dumps(clip) + ":"
    start = next((n for n, line in enumerate(lines) if line.split(" #")[0].rstrip() in (head, head + " []")), None)
    items, end = [], None
    if checked is None:
        checked = start is not None and lines[start].endswith(CHECKED)
    if start is not None:
        end = start + 1
        if lines[start].split(" #")[0].rstrip() == head:
            while end < len(lines) and lines[end].startswith("  - "):
                m = ITEM.match(lines[end])
                if not m:
                    raise SystemExit(f"{path}: {clip}: can't read {lines[end]!r}; change it by hand")
                items.append((int(m[1]), m[2] or ""))
                end += 1
    have = {i for i, _ in items}
    for i in add:
        if i in have:
            raise SystemExit(f"{clip}: already a cut after frame {i}")
    for i in list(remove) + list(confirm):
        if i not in have:
            raise SystemExit(f"{clip}: no cut after frame {i}")
    items = [(i, note.replace(", borderline", ", looked at") if i in confirm else note)
             for i, note in items if i not in remove]
    items = sorted(items + [(i, "added on the review page") for i in add])
    new = block(clip, items, checked).rstrip("\n").split("\n")
    lines = lines[:start] + new + lines[end:] if start is not None else lines + new + [""]
    text = "\n".join(lines)
    load_text(text, path)
    with open(f"{path}.tmp", "w") as f:
        f.write(text)
    os.replace(f"{path}.tmp", path)
