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
import subprocess

import numpy as np
import yaml

SIZE, COARSE = 224, 28
CORR = 0.5          # coarse layouts correlating less than this ...
DIFF = 10.0         # ... and a mean change of luma (of 255) more than this: a cut


def load(path):
    try:
        with open(path) as f:
            doc = yaml.safe_load(f) or {}
    except FileNotFoundError:
        return {}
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
    lines = []
    for clip, found in measured.items():
        if not found:
            lines.append(f"\n{json.dumps(clip)}: []\n")
            continue
        lines.append(f"\n{json.dumps(clip)}:\n")
        for i, corr, diff in found:
            note = f"layouts {corr:+.2f}, change {diff:.1f}" + (", borderline" if borderline(corr, diff) else "")
            lines.append(f"  - {i}".ljust(12) + f"# {note}\n")
    text = "".join(lines)
    yaml.safe_load(text)        # it reads back, before it's written
    with open(path, "a") as f:
        f.write(text)
