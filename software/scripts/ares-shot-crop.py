"""The N64's picture, cut out of ares's view (ares-shot.sh): at 1x, ares
centers it with black around. Given a size (WxH), that's cut from the
middle. Otherwise the N64's usual sizes are tried from the smallest up,
and the picture is the first with nothing but black outside it: a guess,
which a dark edge can fool, and which an all-black view can't make, so
that's said instead.

    python3 ares-shot-crop.py VIEW.png OUT.png [WxH]    prints the size, or "black"
"""

import sys

from PIL import Image

# The VI's usual outputs: low and high resolution, NTSC and PAL.
SIZES = [(320, 240), (320, 288), (640, 480), (640, 576)]


def black_outside(image, left, top, width, height):
    pixels = image.load()
    view_w, view_h = image.size
    for y in range(view_h):
        for x in range(view_w):
            inside = left <= x < left + width and top <= y < top + height
            if not inside and pixels[x, y] != (0, 0, 0):
                return False
    return True


def cut(view, width, height, out):
    view_w, view_h = view.size
    left = (view_w - width) // 2
    top = (view_h - height) // 2
    view.crop((left, top, left + width, top + height)).save(out)


def main():
    view = Image.open(sys.argv[1]).convert("RGB")
    view_w, view_h = view.size

    if len(sys.argv) > 3:
        width, height = (int(n) for n in sys.argv[3].split("x"))
        cut(view, width, height, sys.argv[2])
        print(f"{width}x{height}")
        return

    if view.getbbox() is None:
        view.save(sys.argv[2])
        print("black")
        return

    for width, height in SIZES:
        if width > view_w or height > view_h:
            continue
        left = (view_w - width) // 2
        top = (view_h - height) // 2
        if black_outside(view, left, top, width, height):
            cut(view, width, height, sys.argv[2])
            print(f"{width}x{height}")
            return

    sys.exit(1)


main()
