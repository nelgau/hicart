#!/usr/bin/env python3
"""layout_crown.py: the title centred at the top, on two lines.

The title is a crown over each scene: two lines, centred, as high as the
safe area lets it go, with PRESS START centred at the bottom. Each scene is
framed so the top of its subject just reaches into the second line (a
boot, a mane, the peak of a hood); the type scene is drawn back and
lowered to stand clear of it.

    python3 layout_crown.py OUT.png            the sheet: the seven scenes, titled
    python3 layout_crown.py --check OUT.png    each scene at the stills' three moments, the
                                      safe area outlined, and, in magenta, anywhere
                                      the framing runs off the edge of the scene's
                                      set (edges.py), with a count of it

Sits beside compose.py (and edges.py, for --check).
"""

import sys

import compose

SIZE = 26
# Each scene's framing: the subject's top tucked a few pixels into BRAINWORMS.
FRAMING = {
    "gallery": dict(tilt=-6),               # the umbrella's rim up into the title
    "horse": dict(tilt=3),
    "jacket": dict(dolly=1.28, tilt=17),    # smaller and lower: the hood's peak at the title's foot
    "mask": dict(dolly=1.08, tilt=8),
    "type": dict(dolly=1.1, tilt=16),       # lettering: kept clear of the title and of PRESS START
}


def lettering(image):
    """The title and PRESS START; returns their boxes."""
    return [compose.title(image, compose.W // 2, 25, SIZE),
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
                        print(f"layout_crown.py: lettering outside the safe area: {box}")
                compose.safe_area(image)
                images.append(image)
            undrawn, inside = edges.worst(name, **FRAMING.get(name, {}))
            print(f"{name:8} {str(FRAMING.get(name, {})):44} "
                  + ("fits its set" if not undrawn else f"runs off its set: {undrawn} pixels, {inside} inside the safe area"))
        compose.sheet(images, columns=3, scale=1).save(out)
    print(f"layout_crown.py: wrote {out}")


if __name__ == "__main__":
    main()
