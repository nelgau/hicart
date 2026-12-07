"""The rendered rooms' TV screen: their own game, rows of them and a ship,
a 64x48 texture. Run first; writes build/rendered/screen.png."""

from pathlib import Path

from PIL import Image

BUILD = Path(__file__).resolve().parents[2] / "build" / "rendered"
INVADER = [".....X.....", "....XXX....", "..XXXXXXX..", ".XXXXXXXXX.",
           "XX.XX.XX.XX", "XXXXXXXXXXX", ".XXXXXXXXX.", ".X.X...X.X."]

img = Image.new("RGB", (64, 48), (27, 61, 122))
px = img.load()
for row, colour in ((0, (86, 227, 159)), (1, (90, 169, 255))):
    for k in range(4):
        x0, y0 = 4 + k * 15, 5 + row * 11
        for j, line in enumerate(INVADER):
            for i, c in enumerate(line):
                if c == "X":
                    px[x0 + i, y0 + j] = colour
for i in range(7):
    px[28 + i, 42] = (232, 51, 138)
for i in range(3):
    px[30 + i, 41] = (232, 51, 138)
BUILD.mkdir(parents=True, exist_ok=True)
img.save(BUILD / "screen.png")
print("wrote build/rendered/screen.png")
