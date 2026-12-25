#!/usr/bin/env python3
"""layout_bookends.py: centred, one word at the top and the other at the bottom.

Both words are cut to about one width, with the subject between them,
reaching into both.

    python3 layout_bookends.py OUT.png             the sheet: all seven scenes, then the lettering alone in the safe area
    python3 layout_bookends.py OUT.png --moments   every scene at 0, 3500 and 10500 ms, the safe area outlined

Put it beside compose.py. Every framing here keeps the scenery's edges off
the screen for the whole of the camera's drift.
"""

import sys

from PIL import Image

from compose import H, MOMENTS_MS, W, press_start, safe_area, scene, sheet, title

# Each scene's framing, as scene() takes it.
FRAMING = {
    "chair": dict(tilt=-12, dolly=0.95),
    "gallery": dict(tilt=-9),
    "horse": dict(tilt=-7, dolly=0.95),
    "house": dict(tilt=-12, dolly=0.94),
    "jacket": dict(tilt=2, dolly=1.15),
    "mask": dict(pan=2, tilt=-12, dolly=1.05),
    "type": dict(tilt=-3),
}


def lettering(image):
    title(image, W // 2 - 3, 25, 34, ("FERKOVIAN",))        # 215 and 214 pixels wide
    title(image, W // 2 - 3, 176, 29, ("BRAINWORMS",))
    press_start(image, W // 2, 206)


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
    print(f"layout_bookends.py: wrote {sys.argv[1]}")


if __name__ == "__main__":
    main()
