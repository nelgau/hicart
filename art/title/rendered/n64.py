"""render.py's room (board 9), as the cart shows it: PRESS START on it (the cart's own
sprite, in our 5x7 font), then every pixel cut to the N64's 16-bit colour
(5 bits a channel), with ordered dithering as the hardware did. Writes
title-n64.png (320x240) and title-n64-3x.png."""

from pathlib import Path

from PIL import Image

ART = Path(__file__).resolve().parents[2]
FONT = ART / "fonts" / "Bungee-Regular.ttf"
BUILD = ART / "build" / "rendered"
BUILD.mkdir(parents=True, exist_ok=True)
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

img = Image.open(BUILD / "render-raw.png").convert("RGB")
px = img.load()
W, H = img.size

text, cy = "PRESS START", 198
x0 = (W - (len(text) * 6 - 1)) // 2
for n, ch in enumerate(text):
    for j, row in enumerate(GLYPHS[ch]):
        for i, c in enumerate(row):
            if c == "X":
                px[x0 + n * 6 + i + 1, cy + j + 1] = (40, 16, 10)
                px[x0 + n * 6 + i, cy + j] = (255, 250, 236)

for y in range(H):
    for x in range(W):
        t = (BAYER[y % 4][x % 4] + 0.5) / 16          # where between two of the 32 levels it rounds up
        px[x, y] = tuple(min(31, int(v * 31 / 255 + t)) * 255 // 31 for v in px[x, y])

img.save(BUILD / "render-n64.png")
img.resize((W * 3, H * 3), Image.NEAREST).save(BUILD / "render-n64-3x.png")
print("wrote title-n64.png")
