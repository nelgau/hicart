#!/usr/bin/env python3
"""layout_marquee.py: the title on one line across the top.

FERKOVIAN BRAINWORMS on a single line, smaller, across the top of the
safe area, PRESS START centred at the bottom. The title takes 18 rows, not
50, so the scenes come closer: each subject is bigger than its own camera
has it, and the type scene stands clear of the lettering as it is.

    python3 layout_marquee.py OUT.png            the sheet: the seven scenes, titled
    python3 layout_marquee.py --check OUT.png    each scene at the stills' three moments, the
                                      safe area outlined, and, in magenta, anywhere
                                      the framing runs off the edge of the scene's
                                      set (edges.py), with a count of it

Sits beside compose.py (and edges.py, for --check).
"""

import sys

import compose

SIZE = 17
# Each scene's framing: closer, and lifted, into the room the one line leaves.
FRAMING = {
    "chair": dict(dolly=0.88, tilt=-4),
    "gallery": dict(tilt=-8),
    "horse": dict(dolly=0.9, tilt=-8),
    "house": dict(dolly=0.9, tilt=-16),
    "jacket": dict(dolly=1.15, tilt=2),
    "mask": dict(dolly=0.9, tilt=-10),
    # type: as its own camera has it, 19 rows under the title
}


def lettering(image):
    """The title and PRESS START; returns their boxes."""
    return [compose.title(image, compose.W // 2 - 1, 26, SIZE, lines=("FERKOVIAN BRAINWORMS",)),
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
                        print(f"layout_marquee.py: lettering outside the safe area: {box}")
                compose.safe_area(image)
                images.append(image)
            undrawn, inside = edges.worst(name, **FRAMING.get(name, {}))
            print(f"{name:8} {str(FRAMING.get(name, {})):44} "
                  + ("fits its set" if not undrawn else f"runs off its set: {undrawn} pixels, {inside} inside the safe area"))
        compose.sheet(images, columns=3, scale=1).save(out)
    print(f"layout_marquee.py: wrote {out}")


if __name__ == "__main__":
    main()
