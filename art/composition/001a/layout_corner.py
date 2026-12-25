#!/usr/bin/env python3
"""layout_corner.py: the title as a block in the lower left corner.

FERKOVIAN small, over BRAIN and WORMS large, all three cut to one width, with
PRESS START on the same left edge. The subject goes up and to the right.

    python3 layout_corner.py OUT.png             the sheet: all seven scenes, then the lettering alone in the safe area
    python3 layout_corner.py OUT.png --moments   every scene at 0, 3500 and 10500 ms, the safe area outlined

Put it beside compose.py. Every framing here keeps the scenery's edges off
the screen for the whole of the camera's drift.
"""

import sys

from PIL import Image

from compose import H, MOMENTS_MS, W, press_start, safe_area, scene, sheet, title

# Each scene's framing, as scene() takes it.
FRAMING = {
    "chair": dict(pan=28, tilt=-28, dolly=0.8),
    "gallery": dict(pan=12, tilt=-4, dolly=0.99),
    "horse": dict(pan=18, tilt=-24, dolly=0.85),
    "house": dict(tilt=-38, dolly=0.85),
    "jacket": dict(pan=34, tilt=-6, dolly=1.0),
    "mask": dict(pan=44, tilt=-28, dolly=0.85),
    "type": dict(pan=38, tilt=-30, dolly=0.75),
}


def lettering(image):
    title(image, 33, 125, 17, ("FERKOVIAN",), "left")       # each 107 pixels wide
    title(image, 33, 143, 30, ("BRAIN",), "left")
    title(image, 33, 172, 28, ("WORMS",), "left")
    press_start(image, 34, 206, "left")


def main():
    if len(sys.argv) not in (2, 3) or (len(sys.argv) == 3 and sys.argv[2] != "--moments"):
        sys.exit(__doc__)
    moments = len(sys.argv) == 3
    images = []
    for name, framing in FRAMING.items():
        for ms in MOMENTS_MS if moments else (0,):
            image = scene(name, ms, **framing)
            lettering(image)
            if moments:
                safe_area(image)
            images.append(image)
    if not moments:
        alone = Image.new("RGB", (W, H), (52, 52, 58))
        lettering(alone)
        safe_area(alone)
        images.append(alone)
    sheet(images, columns=3 if moments else 4).save(sys.argv[1])
    print(f"layout_corner.py: wrote {sys.argv[1]}")


if __name__ == "__main__":
    main()
