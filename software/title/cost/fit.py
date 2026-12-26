#!/usr/bin/env python3
"""The cost model, from what the cost bench measured (scripts/cost-bench.sh).

    cost/fit.py DIR

reads DIR/names.txt and DIR/logs/<name>.log: for each scene, the bench's
"clear only" and "both" lines (the whole scene; once, the room and the
title's own umbrella, now gone; "room" in runs from before "both"), twice
each. A scene's cost is its time less the
clear frame's, in milliseconds a frame: the RDP's busy time
(the same counter as the title's "RDP busy"), its pipe's, and the whole
frame's (CPU, RSP and RDP). What each scene hands the RDP is counted by
the preview (glb2scene.py), over the camera's drift: triangles, their rows of
pixels, pixels (opaque, textured, fogged, glass) and texture loads.

The fit is made from the test scenes alone, each coefficient at least
zero; then it predicts the cart's own scenes (real_*), which it hasn't
seen, beside what they measured. If those predictions hold, the model is
worth something.

numpy, and glb2scene.py's preview (numpy and Pillow)."""

import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
import glb2scene                                 # noqa: E402

FEATURES = ("triangles", "rows", "drawn_pixels", "hidden_pixels", "textured_pixels", "fog_pixels",
            "glass_pixels", "loads", "load_bytes")
UNITS = {"triangles": "a triangle", "rows": "a row of a triangle", "drawn_pixels": "an opaque pixel, drawn",
         "hidden_pixels": "an opaque pixel, hidden", "textured_pixels": "a textured pixel, more",
         "fog_pixels": "a fogged pixel, more", "glass_pixels": "a glass pixel", "loads": "a texture load",
         "load_bytes": "a byte loaded, more"}
# The moments counted, over one swing of the drift (title.c: 14 s).
MOMENTS_MS = range(0, 14000, 2000)

LINE = re.compile(r"^(clear only|room|both|room without depth|room in two colours|both dissolving): ([\d.]+) frames a second; drawn in ([\d.]+) ms; RDP pipe ([\d.]+) ms, "
                  r"texture memory ([\d.]+), commands waiting ([\d.]+)")


def lines(path):
    """Each experiment's (drawn, pipe, busy) ms a frame, averaged over its
    rounds, by its name."""
    runs = {}
    with open(path, errors="replace") as f:
        for line in f:
            m = LINE.search(line.strip())
            if m:
                runs.setdefault(m.group(1), []).append([float(m.group(i)) for i in (3, 4, 6)])
    return {k: [sum(r[i] for r in v) / len(v) for i in range(3)] for k, v in runs.items()}


def second_run(np, base, names, a_of):
    """The second run's questions, where its experiments were measured: the
    room without the depth buffer (refitted), textures blending two colours
    (against multiplying one), and a crossfade's snapshot over the scene."""
    found = {n: lines(os.path.join(base, "logs", n + ".log")) for n in names
             if os.path.exists(os.path.join(base, "logs", n + ".log"))}
    found = {n: l for n, l in found.items() if "room without depth" in l}
    if not found:
        return
    pipe = 1
    tests = [n for n in found if not n.startswith("real_")]
    if len(tests) >= len(FEATURES):
        a = np.array([[a_of[n][f] for f in FEATURES] for n in tests])
        b = np.array([found[n]["room without depth"][pipe] - found[n]["clear only"][pipe] for n in tests])
        with_depth = np.array([found[n]["room"][pipe] - found[n]["clear only"][pipe] for n in tests])
        x = nonnegative_fit(np, a, b)
        x0 = nonnegative_fit(np, a, with_depth)
        print("\nWithout the depth buffer (RDP pipe): what each thing costs, beside with it")
        for f, v, v0 in zip(FEATURES, x, x0):
            print(f"  {UNITS[f]:28} {v * 1e6:9.1f} ns   (with depth {v0 * 1e6:9.1f})")
    print("\nTwo-colour textures against one, RDP pipe ms (the room's, each way):")
    for n, l in found.items():
        if "room in two colours" in l and a_of[n]["loads"]:
            print(f"    {n:24} {l['room'][pipe] - l['clear only'][pipe]:6.2f} -> "
                  f"{l['room in two colours'][pipe] - l['clear only'][pipe]:6.2f}")
    dissolve = [l["both dissolving"][pipe] - l["both"][pipe] for l in found.values() if "both dissolving" in l]
    if dissolve:
        print(f"\nA crossfade's snapshot over the scene: {sum(dissolve) / len(dissolve):.2f} ms more "
              f"(from {min(dissolve):.2f} to {max(dissolve):.2f}, over {len(dissolve)} scenes)")


def measured(path):
    """(drawn, pipe, busy) ms a frame, the room's less the clear frame's,
    and how far apart the two rounds were (busy)."""
    runs = {"clear only": [], "room": [], "both": []}
    with open(path, errors="replace") as f:
        for line in f:
            m = LINE.search(line.strip())
            if m:
                runs.setdefault(m.group(1), []).append([float(m.group(i)) for i in (3, 4, 6)])
    # The whole scene: the room and the umbrella ("both"), where it was
    # measured; before it was (the first run), the room.
    scene = runs["both"] or runs["room"]
    if not runs["clear only"] or not scene:
        return None
    mean = lambda rows: [sum(r[i] for r in rows) / len(rows) for i in range(3)]
    clear, room = mean(runs["clear only"]), mean(scene)
    busy = [r[2] for r in scene]
    return [room[i] - clear[i] for i in range(3)], max(busy) - min(busy)


WAVES = re.compile(r"waves: ([\d.]+) ms a frame, for (\d+) vertices \(([\d.]+) us each\)")


def waves(base, rows):
    """The wave tests: the CPU's time moving the cloth, and the frame's
    time against the same cloth still."""
    if not rows:
        return
    print("\nWaves (a cloth of 1,040 vertices): the CPU moving it, and the frame against it still")
    still = {r[0]: r for r in rows}.get("wave_still")
    for name, _, drawn, pipe, busy, _ in rows:
        found = []
        with open(os.path.join(base, "logs", name + ".log"), errors="replace") as log:
            for line in log:
                m = WAVES.search(line)
                if m:
                    found.append((float(m.group(1)), int(m.group(2)), float(m.group(3))))
        moved = (f"CPU {sum(w[0] for w in found) / len(found):.2f} ms a frame for {found[0][1]} vertices, "
                 f"{sum(w[2] for w in found) / len(found):.2f} us each") if found else "nothing moved"
        against = (f"; drawn {drawn - still[2]:+.2f} ms, RDP pipe {pipe - still[3]:+.2f} against still"
                   if still and name != "wave_still" else "")
        print(f"  {name:12} {moved}{against}")


def soft_glass(rows):
    """Glass with its alpha in its texture, against glass_1 (the same full
    screen of glass, untextured): the RDP's time."""
    plain = {r[0]: r for r in rows}.get("glass_1")
    textured = [r for r in rows if r[0] != "glass_1"]
    if not plain or not textured:
        return
    print("\nGlass with its alpha in its texture: a full screen of it, against glass_1 untextured")
    for name, _, drawn, pipe, busy, _ in textured:
        print(f"  {name:16} RDP pipe {pipe:6.2f} ms ({pipe - plain[3]:+.2f}), busy {busy:6.2f} ({busy - plain[4]:+.2f})")


def counted(path):
    scene = glb2scene.read_scene(path)
    rgbas = [glb2scene.texture_rgba(t) for t in scene["textures"]]
    totals = dict.fromkeys(FEATURES, 0.0)
    for ms in MOMENTS_MS:
        for name, value in glb2scene.spend(scene, glb2scene.draw_frame(scene, rgbas, ms)).items():
            if name in totals:
                totals[name] += value
    return {k: v / len(MOMENTS_MS) for k, v in totals.items()}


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
    glb2scene.np = np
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

    second_run(np, base, names, {r[0]: r[1] for r in rows})
    for name, _, drawn, pipe, busy, _ in rows:
        scene = glb2scene.read_scene(os.path.join(base, name, "scene.glb"))
        if any(m.get("background") for m in scene["meshes"]):
            rgbas = [glb2scene.texture_rgba(t) for t in scene["textures"]]
            estimate = sum(glb2scene.scene_ms(scene, glb2scene.draw_frame(scene, rgbas, ms)) for ms in MOMENTS_MS) / len(MOMENTS_MS)
            print(f"\nWith a background drawn first, without depth: {name} measured {pipe:.2f} ms (RDP pipe), "
                  f"the preview estimates {estimate:.2f}")
    waves(base, [r for r in rows if r[0].startswith("wave_")])
    soft_glass([r for r in rows if r[0].startswith("glass_1")])
    tests = [r for r in rows if not r[0].startswith(("real_", "wave_", "glass_1_"))]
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
