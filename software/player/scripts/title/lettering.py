#!/usr/bin/env python3
"""lettering.py: the title screen's lettering, drawn once, as two pictures
the size of the screen, transparent where there's nothing.

    python3 scripts/lettering.py      (Pillow) writes assets/title.png and
                                      assets/press-start.png

The layout is Crown (art/composition, NOTES "the title's layout: Crown"):
the title centered at the top, two lines; PRESS START centered below. The
lettering is the first title's, Home Invaders' (docs/keepsakes/): Bungee, gold, its
edge extruded in red, drawn without smoothing so every pixel is there or
not; PRESS START in 5x7 pixel letters of our own, outlined in dark so it
reads on a pale floor (both Claudes asked, composition 001a and 001b).

Both pictures are the screen's size so where each thing sits is part of
the picture: the cart's build (scripts/png2c.py) cuts each down to what's
drawn and keeps where; the preview (glb2scene.py) lays them over its frames
whole. So the two can't disagree. They're committed, so building needs no
Pillow; run this again to change them."""

import os

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(HERE, "..", "..", "assets", "title")
FONT = os.path.join(HERE, "..", "..", "..", "art", "fonts", "Bungee-Regular.ttf")
W, H = 320, 240

# Crown: the title from row 27 (its box (63, 27) to (261, 77)), PRESS START
# at row 203: each 3 pixels inside the title-safe area, (32, 24) to
# (287, 215), for a TV that crops more than most.
WORDS = ("FERKOVIAN", "BRAINWORMS")
TITLE_SIZE = 26
TITLE_TOP = 28
PRESS_START_TOP = 203

GOLD = (255, 201, 77)
EDGE = (196, 48, 26)            # the extruded edge, near
EDGE_FAR = (122, 27, 12)        # and far
LINE = (42, 8, 3)               # the outline
WHITE = (255, 250, 236)
SHADOW = (40, 16, 10)


def title(image, x, y, size, lines=WORDS, gap=2):
    """Centered on x, the first line's top at y."""
    pen = ImageDraw.Draw(image)
    pen.fontmode = "1"
    font = ImageFont.truetype(FONT, size)
    depth = max(2, round(size / 6))
    top = y
    for text in lines:
        l, t, r, b = font.getbbox(text)
        left = x - (r - l) / 2 - l
        for k in range(depth, 0, -1):
            pen.text((left + k, top - t + k), text, font=font, fill=EDGE_FAR if k > depth / 2 else EDGE,
                     stroke_width=1, stroke_fill=LINE)
        pen.text((left, top - t), text, font=font, fill=GOLD, stroke_width=1, stroke_fill=LINE)
        top += (b - t) + depth + gap


GLYPHS = {
    "P": ["XXXX.", "X...X", "X...X", "XXXX.", "X....", "X....", "X...."],
    "R": ["XXXX.", "X...X", "X...X", "XXXX.", "X.X..", "X..X.", "X...X"],
    "E": ["XXXXX", "X....", "X....", "XXXX.", "X....", "X....", "XXXXX"],
    "S": [".XXXX", "X....", "X....", ".XXX.", "....X", "....X", "XXXX."],
    "T": ["XXXXX", "..X..", "..X..", "..X..", "..X..", "..X..", "..X.."],
    "A": [".XXX.", "X...X", "X...X", "XXXXX", "X...X", "X...X", "X...X"],
    " ": ["....."] * 7,
}


def press_start(image, y, text="PRESS START"):
    """Centered, its letters' top at y: white, a dark outline all round, and
    a shadow below and right."""
    w = len(text) * 6 - 1
    x0 = (W - w) // 2
    lit = set()
    for n, ch in enumerate(text):
        for j, row in enumerate(GLYPHS[ch]):
            for i, c in enumerate(row):
                if c == "X":
                    lit.add((x0 + n * 6 + i, y + j))
    outline = {(x + dx, y_ + dy) for x, y_ in lit for dx in (-1, 0, 1) for dy in (-1, 0, 1)} - lit
    shadow = {(x + 1, y_ + 1) for x, y_ in lit | outline} - lit - outline
    px = image.load()
    for points, color in ((shadow, SHADOW), (outline, LINE), (lit, WHITE)):
        for u, v in points:
            if 0 <= u < W and 0 <= v < H:
                px[u, v] = color


# Drawn onto this, a color none of the lettering uses, which is then cut
# out: drawn straight onto a transparent picture, Pillow blends the edges'
# alpha, smoothing off or not, and the cart's letters are there or not.
KEY = (255, 0, 255)


# And each pixel snapped to the nearest of the lettering's own colors: its
# edges come out blended between them all the same.
COLORS = (GOLD, EDGE, EDGE_FAR, LINE, WHITE, SHADOW, KEY)


def keyed(draw):
    image = Image.new("RGB", (W, H), KEY)
    draw(image)
    out = Image.new("RGBA", (W, H))
    nearest = {}
    pixels, put = image.load(), out.load()
    for y in range(H):
        for x in range(W):
            p = pixels[x, y]
            if p not in nearest:
                nearest[p] = min(COLORS, key=lambda c: sum((a - b) ** 2 for a, b in zip(c, p)))
            c = nearest[p]
            put[x, y] = (0, 0, 0, 0) if c == KEY else c + (255,)
    return out


def main():
    os.makedirs(ASSETS, exist_ok=True)
    keyed(lambda image: title(image, W // 2, TITLE_TOP, TITLE_SIZE)).save(os.path.join(ASSETS, "title.png"))
    keyed(lambda image: press_start(image, PRESS_START_TOP)).save(os.path.join(ASSETS, "press-start.png"))
    print("lettering.py: assets/title.png, assets/press-start.png")


if __name__ == "__main__":
    main()
