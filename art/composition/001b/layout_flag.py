#!/usr/bin/env python3
"""layout_flag.py: the title top-left, left-justified, on two lines.

The title hangs from the top-left corner of the safe area, both lines
flush left; PRESS START stays centred at the bottom, where every scene is
darkest. Each scene is nudged right, as far as its set allows, so its
subject sits right of centre and its top reaches into the end of the
second line; the top-right corner is left to the scene.

    python3 layout_flag.py OUT.png            the sheet: the seven scenes, titled
    python3 layout_flag.py --check OUT.png    each scene at the stills' three moments, the
                                      safe area outlined, and, in magenta, anywhere
                                      the framing runs off the edge of the scene's
                                      set (edges.py), with a count of it

Sits beside compose.py (and edges.py, for --check).
"""

import sys

import compose

SIZE = 24
# Each scene's framing: the subject right of centre, as far as its set allows.
FRAMING = {
    "chair": dict(pan=4, tilt=4),
    "gallery": dict(pan=12),
    "horse": dict(tilt=4),
    "house": dict(pan=8),
    "jacket": dict(dolly=1.25, pan=32, tilt=12),
    "mask": dict(pan=28, tilt=4),
    "type": dict(dolly=1.1, tilt=16),       # lettering: kept clear of the title and of PRESS START
}


def lettering(image):
    """The title and PRESS START; returns their boxes."""
    return [compose.title(image, 34, 25, SIZE, align="left"),
            compose.press_start(image, compose.W // 2, 206)]


def frame(name, ms=0):
    return compose.scene(name, ms, **FRAMING.get(name, {}))


def main():
    args = sys.argv[1:]
    check = args[:1] == ["--check"]
    if len(args) != (2 if check else 1):
        sys.exit(__doc__.split("\n\n")[2])
    out = args[-1]
    if not check:
        images = []
        for name in compose.scenes():
            image = frame(name)
            lettering(image)
            images.append(image)
        compose.sheet(images, columns=4).save(out)
    else:
        import edges
        x0, y0, x1, y1 = compose.SAFE
        images = []
        for name in compose.scenes():
            for ms in compose.MOMENTS_MS:
                image = edges.marked(frame(name, ms), name, ms, **FRAMING.get(name, {}))
                for box in lettering(image):
                    if box[0] < x0 or box[1] < y0 or box[2] > x1 + 1 or box[3] > y1 + 1:
                        print(f"layout_flag.py: lettering outside the safe area: {box}")
                compose.safe_area(image)
                images.append(image)
            undrawn, inside = edges.worst(name, **FRAMING.get(name, {}))
            print(f"{name:8} {str(FRAMING.get(name, {})):44} "
                  + ("fits its set" if not undrawn else f"runs off its set: {undrawn} pixels, {inside} inside the safe area"))
        compose.sheet(images, columns=3, scale=1).save(out)
    print(f"layout_flag.py: wrote {out}")


if __name__ == "__main__":
    main()
