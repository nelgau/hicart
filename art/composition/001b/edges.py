#!/usr/bin/env python3
"""edges.py: where a framing runs off the edge of a scene's set.

The scenes are built to fill the frame as their own cameras see it, and
little more: pan, tilt or dolly a scene far and the cart draws its
background colour where the set stops. This finds those pixels, for a
framing given to compose.scene(), so a layout can be checked against what
the sets cover today.

    python3 edges.py                 how far each scene can move before its edge shows
    python3 edges.py NAME [pan=N] [tilt=N] [dolly=N]
                                     one framing, at seven moments of the drift

    undrawn(name, ms, pan=, tilt=, dolly=)   a 240x320 array, True where nothing is drawn
    worst(name, pan=, tilt=, dolly=)         (pixels undrawn, of them inside the safe area),
                                             the worst of seven moments of the drift
    marked(image, name, ms, ...)             the image with those pixels in magenta

Sits beside compose.py. A scene whose background is its backdrop on purpose
(jacket: all black) has nothing to run off, and is skipped.
"""

import sys

import numpy as np

import compose
import glb2c

BACKDROP_ONLY = ("jacket",)     # nothing behind the subject but the background colour, by design
# The stills' three moments, and the drift's four corners (swung right or
# left, 2.5 degrees, while dipped or raised, 0.8): the camera's extremes.
MOMENTS_MS = (0, 3500, 10500, 101250, 87750, 38250, 24750)


def undrawn(name, ms=0, **framing):
    """True where the cart draws nothing, background mesh included."""
    seen = {}
    draw = glb2c.draw_frame

    def spy(*args, **kwargs):
        seen["frame"] = draw(*args, **kwargs)
        return seen["frame"]

    glb2c.draw_frame = spy
    try:
        compose.scene(name, ms, **framing)
    finally:
        glb2c.draw_frame = draw
    frame = seen["frame"]
    empty = (frame.depth == 65536) & (frame.bg_depth == 65536)
    if name in BACKDROP_ONLY:
        empty[:] = False
    return empty


def inside_safe(empty):
    x0, y0, x1, y1 = compose.SAFE
    return empty[y0:y1 + 1, x0:x1 + 1]


def worst(name, **framing):
    found = (0, 0)
    for ms in MOMENTS_MS:
        empty = undrawn(name, ms, **framing)
        found = max(found, (int(empty.sum()), int(inside_safe(empty).sum())))
    return found


def marked(image, name, ms=0, **framing):
    from PIL import Image
    empty = undrawn(name, ms, **framing)
    if not empty.any():
        return image
    pixels = np.array(image)
    pixels[empty] = (255, 0, 255)
    return Image.fromarray(pixels)


def reach(name, key, sign, dolly=1.0, limit=64):
    """How far `key` (pan or tilt) can go, in pixels, before the edge shows
    at any of the seven moments."""
    best = 0
    for step in range(2, limit + 1, 2):
        if worst(name, dolly=dolly, **{key: sign * step})[0]:
            break
        best = step
    return best


def main():
    if len(sys.argv) > 1:
        name = sys.argv[1]
        framing = {k: float(v) for k, v in (a.split("=") for a in sys.argv[2:])}
        for ms in MOMENTS_MS:
            empty = undrawn(name, ms, **framing)
            print(f"{name} {framing} at {ms:>6} ms: {int(empty.sum()):>6} undrawn, "
                  f"{int(inside_safe(empty).sum()):>6} inside the safe area")
        return
    print("How far each scene moves before its set's edge shows (pixels; 0 = none), camera where the file has it:")
    print(f"{'':10}{'left':>6}{'right':>6}{'up':>6}{'down':>6}   further away (dolly 1.1)")
    for name in compose.scenes():
        if name in BACKDROP_ONLY:
            print(f"{name:10}  (backdrop only: moves freely)")
            continue
        row = [reach(name, "pan", -1), reach(name, "pan", 1), reach(name, "tilt", -1), reach(name, "tilt", 1)]
        away = worst(name, dolly=1.1)
        print(f"{name:10}" + "".join(f"{v:>6}" for v in row) + f"   {away[0]} undrawn, {away[1]} inside the safe area")


if __name__ == "__main__":
    main()
