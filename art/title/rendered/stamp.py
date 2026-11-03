"""The title screen, finished: a rendered room (argument 1), with the logo
and PRESS START stamped over it, as the cart draws them (their own layers,
over the scene), then cut to the N64's 16-bit colour with ordered
dithering. Writes argument 2 (320x240) and a 3x copy beside it."""

import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ART = Path(__file__).resolve().parents[2]
FONT = ART / "fonts" / "Bungee-Regular.ttf"
BUILD = ART / "build" / "rendered"
BUILD.mkdir(parents=True, exist_ok=True)
SRC, OUT = BUILD / sys.argv[1], BUILD / sys.argv[2]
BAYER = [[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]]
GLYPHS = {
    "P": ["XXXX.", "X...X", "X...X", "XXXX.", "X....", "X....", "X...."],
    "R": ["XXXX.", "X...X", "X...X", "XXXX.", "X.X..", "X..X.", "X...X"],
    "E": ["XXXXX", "X....", "X....", "XXXX.", "X....", "X....", "XXXXX"],
    "S": [".XXXX", "X....", "X....", ".XXX.", "....X", "....X", "XXXX."],
    "T": ["XXXXX", "..X..", "..X..", "..X..", "..X..", "..X..", "..X.."],
    "A": [".XXX.", "X...X", "X...X", "XXXXX", "X...X", "X...X", "X...X"],
    " ": ["....."] * 7,
}

img = Image.open(SRC).convert("RGB")
W, H = img.size
d = ImageDraw.Draw(img)
d.fontmode = "1"
font = ImageFont.truetype(str(FONT), 31)

FACE, HI, EX1, EX2, LINE = (255, 201, 77), (255, 238, 160), (196, 48, 26), (122, 27, 12), (36, 8, 4)


def logo(text, top):
    w = d.textlength(text, font=font)
    x = int((W - w) / 2)
    for k in range(6, 0, -1):            # the extrusion: stepped, down and right
        d.text((x + k, top + k), text, font=font, fill=EX2 if k > 3 else EX1, stroke_width=1, stroke_fill=LINE)
    d.text((x, top), text, font=font, fill=FACE, stroke_width=1, stroke_fill=LINE)
    d.text((x, top - 1), text, font=font, fill=HI)       # a lit top edge
    d.text((x, top), text, font=font, fill=FACE)


logo("HOME", 10)
logo("INVADERS", 40)

px = img.load()
text, cy = "PRESS START", 206
x0 = (W - (len(text) * 6 - 1)) // 2
for n, ch in enumerate(text):
    for j, row in enumerate(GLYPHS[ch]):
        for i, c in enumerate(row):
            if c == "X":
                px[x0 + n * 6 + i + 1, cy + j + 1] = (40, 16, 10)
                px[x0 + n * 6 + i, cy + j] = (255, 250, 236)

for y in range(H):                        # the N64's 16 bits: 5 a channel, dithered
    for x in range(W):
        t = (BAYER[y % 4][x % 4] + 0.5) / 16
        px[x, y] = tuple(min(31, int(v * 31 / 255 + t)) * 255 // 31 for v in px[x, y])

img.save(OUT)
img.resize((W * 3, H * 3), Image.NEAREST).save(OUT.with_name(OUT.stem + "-3x.png"))
print("wrote", OUT)
