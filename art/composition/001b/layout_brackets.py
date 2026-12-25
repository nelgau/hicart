#!/usr/bin/env python3
"""layout_brackets.py: the title split, a word in each of two corners.

FERKOVIAN top-left, BRAINWORMS bottom-right, the subject held between
them: its top reaches into the first word and its foot into the second.
PRESS START sits under BRAINWORMS, centred on the screen (the darkest
place for it in every scene). Every scene is lifted to meet the bottom
word, which most of the sets can't do as they are: --check shows where
each runs out.

    python3 layout_brackets.py OUT.png            the sheet: the seven scenes, titled
    python3 layout_brackets.py --check OUT.png    each scene at the stills' three moments, the
                                      safe area outlined, and, in magenta, anywhere
                                      the framing runs off the edge of the scene's
                                      set (edges.py), with a count of it

Sits beside compose.py (and edges.py, for --check).
"""

import sys

import compose

SIZE = 26
# Each scene's framing: lifted, so its foot meets BRAINWORMS.
FRAMING = {
    "chair": dict(dolly=1.05, pan=-6, tilt=-14),
    "gallery": dict(tilt=-12),
    "horse": dict(tilt=-12),
    "house": dict(pan=-8, tilt=-6),
    "jacket": dict(dolly=1.3, pan=-4, tilt=-2),
    "mask": dict(pan=-24, tilt=-16),
    "type": dict(dolly=1.2, tilt=-14),      # lettering: drawn back to stand clear of both words
}


def lettering(image):
    """The title and PRESS START; returns their boxes."""
    return [compose.title(image, 34, 25, SIZE, lines=("FERKOVIAN",), align="left"),
            compose.title(image, 283, 177, SIZE, lines=("BRAINWORMS",), align="right"),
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
                        print(f"layout_brackets.py: lettering outside the safe area: {box}")
                compose.safe_area(image)
                images.append(image)
            undrawn, inside = edges.worst(name, **FRAMING.get(name, {}))
            print(f"{name:8} {str(FRAMING.get(name, {})):44} "
                  + ("fits its set" if not undrawn else f"runs off its set: {undrawn} pixels, {inside} inside the safe area"))
        compose.sheet(images, columns=3, scale=1).save(out)
    print(f"layout_brackets.py: wrote {out}")


if __name__ == "__main__":
    main()
