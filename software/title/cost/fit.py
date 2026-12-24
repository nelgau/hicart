#!/usr/bin/env python3
"""The cost model, from what the cost bench measured (scripts/cost-bench.sh).

    cost/fit.py DIR

reads DIR/names.txt and DIR/logs/<name>.log: for each scene, the bench's
"clear only" and "room" lines, twice each. A scene's cost is the room's
time less the clear frame's, in milliseconds a frame: the RDP's busy time
(the same counter as the title's "RDP busy"), its pipe's, and the whole
frame's (CPU, RSP and RDP). What each scene hands the RDP is counted by
the preview (glb2c.py), over the camera's drift: triangles, their rows of
pixels, pixels (opaque, textured, fogged, glass) and texture loads.

The fit is made from the test scenes alone, each coefficient at least
zero; then it predicts the cart's own scenes (real_*), which it hasn't
seen, beside what they measured. If those predictions hold, the model is
worth something.

numpy, and glb2c.py's preview (numpy and Pillow)."""

import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
import glb2c                                     # noqa: E402

FEATURES = ("triangles", "rows", "drawn_pixels", "hidden_pixels", "textured_pixels", "fog_pixels",
            "glass_pixels", "loads", "load_bytes")
UNITS = {"triangles": "a triangle", "rows": "a row of a triangle", "drawn_pixels": "an opaque pixel, drawn",
         "hidden_pixels": "an opaque pixel, hidden", "textured_pixels": "a textured pixel, more",
         "fog_pixels": "a fogged pixel, more", "glass_pixels": "a glass pixel", "loads": "a texture load",
         "load_bytes": "a byte loaded, more"}
# The moments counted, over one swing of the drift (title.c: 14 s).
MOMENTS_MS = range(0, 14000, 2000)

LINE = re.compile(r"^(clear only|room): ([\d.]+) frames a second; drawn in ([\d.]+) ms; RDP pipe ([\d.]+) ms, "
                  r"texture memory ([\d.]+), commands waiting ([\d.]+)")


def measured(path):
    """(drawn, pipe, busy) ms a frame, the room's less the clear frame's,
    and how far apart the two rounds were (busy)."""
    runs = {"clear only": [], "room": []}
    with open(path, errors="replace") as f:
        for line in f:
            m = LINE.search(line.strip())
            if m:
                runs[m.group(1)].append([float(m.group(i)) for i in (3, 4, 6)])
    if not runs["clear only"] or not runs["room"]:
        return None
    mean = lambda rows: [sum(r[i] for r in rows) / len(rows) for i in range(3)]
    clear, room = mean(runs["clear only"]), mean(runs["room"])
    busy = [r[2] for r in runs["room"]]
    return [room[i] - clear[i] for i in range(3)], max(busy) - min(busy)


def counted(path):
    scene = glb2c.read_scene(path)
    rgbas = [glb2c.texture_rgba(t) for t in scene["textures"]]
    totals = dict.fromkeys(FEATURES, 0.0)
    for ms in MOMENTS_MS:
        frame = glb2c.draw_frame(scene, rgbas, ms)
        for name in FEATURES[:-2]:
            if name == "drawn_pixels":
                totals[name] += frame.pixels - frame.hidden_pixels
            else:
                totals[name] += getattr(frame, name)
    counts = {k: v / len(MOMENTS_MS) for k, v in totals.items()}
    # Every textured surface loads its texture (and palette) each frame.
    textured = [scene["textures"][m["texture"]] for m in scene["meshes"] if m["texture"] >= 0]
    counts["loads"] = len(textured)
    counts["load_bytes"] = sum(len(t["texels"]) + 2 * len(t["palette"] or ()) for t in textured)
    return counts


def nonnegative_fit(np, a, b):
    """Least squares with every coefficient at least zero: fit, drop what
    comes out negative, fit again (enough for a handful of columns)."""
    active = list(range(a.shape[1]))
    while True:
        x, *_ = np.linalg.lstsq(a[:, active], b, rcond=None)
        if (x >= 0).all() or not active:
            out = np.zeros(a.shape[1])
            out[active] = x
            return out
        active = [c for c, v in zip(active, x) if v >= 0]


def main():
    import numpy as np
    glb2c.np = np
    if len(sys.argv) != 2:
        sys.exit(__doc__.split("\n\n")[1])
    base = sys.argv[1]
    names = open(os.path.join(base, "names.txt")).read().split()
    rows = []
    for name in names:
        log = os.path.join(base, "logs", name + ".log")
        result = measured(log) if os.path.exists(log) else None
        if result is None:
            print(f"fit: no measurements for {name}")
            continue
        (drawn, pipe, busy), spread = result
        rows.append((name, counted(os.path.join(base, name, "scene.glb")), drawn, pipe, busy, spread))

    tests = [r for r in rows if not r[0].startswith("real_")]
    real = [r for r in rows if r[0].startswith("real_")]
    if len(tests) < len(FEATURES):
        sys.exit(f"fit: {len(tests)} test scenes measured, too few to fit {len(FEATURES)} costs")

    a = np.array([[r[1][f] for f in FEATURES] for r in tests])
    for column, label in ((4, "RDP busy"), (3, "RDP pipe"), (2, "whole frame")):
        b = np.array([r[column] for r in tests])
        x = nonnegative_fit(np, a, b)
        print(f"\n{label}, ms a frame: what each thing costs")
        for f, v in zip(FEATURES, x):
            print(f"  {UNITS[f]:28} {v * 1e6:9.1f} ns")
        print(f"  the test scenes: measured, fitted")
        for r, fitted in zip(tests, a @ x):
            print(f"    {r[0]:24} {r[column]:6.2f} {fitted:6.2f}   (rounds {r[5]:.2f} apart)")
        if real:
            print(f"  the cart's own scenes, not fitted: measured, predicted")
            ar = np.array([[r[1][f] for f in FEATURES] for r in real])
            for r, predicted in zip(real, ar @ x):
                print(f"    {r[0]:24} {r[column]:6.2f} {predicted:6.2f}")


if __name__ == "__main__":
    main()
