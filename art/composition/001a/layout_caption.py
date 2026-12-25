#!/usr/bin/env python3
"""layout_caption.py: the title on one line, low, the width of the safe area.

The scene has the screen, and the title runs under it like a caption, with
PRESS START on the same left edge.

    python3 layout_caption.py OUT.png             the sheet: all seven scenes, then the lettering alone in the safe area
    python3 layout_caption.py OUT.png --moments   every scene at 0, 3500 and 10500 ms, the safe area outlined

Put it beside compose.py. Every framing here keeps the scenery's edges off
the screen for the whole of the camera's drift.
"""

import sys

from PIL import Image

from compose import H, MOMENTS_MS, W, press_start, safe_area, scene, sheet, title

# Each scene's framing, as scene() takes it.
FRAMING = {
    "chair": dict(tilt=-28, dolly=0.8),
    "gallery": dict(tilt=-9),
    "horse": dict(tilt=-20, dolly=0.85),
    "house": dict(pan=-12, tilt=-30, dolly=0.8),
    "jacket": dict(tilt=-6),
    "mask": dict(pan=-6, tilt=-26, dolly=0.85),
    "type": dict(tilt=-28, dolly=0.8),
}


def lettering(image):
    title(image, 33, 183, 18, ("FERKOVIAN BRAINWORMS",), "left")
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
    print(f"layout_caption.py: wrote {sys.argv[1]}")


if __name__ == "__main__":
    main()
