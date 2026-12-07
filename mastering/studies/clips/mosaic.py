#!/usr/bin/env python3
"""Strips into numbered sheets for looking at: <per> clips a sheet, in two
columns, each strip labelled with its number in the clip list."""
import os, sys
from PIL import Image, ImageDraw, ImageFont
strips, out = sys.argv[1:3]
per = int(sys.argv[3]) if len(sys.argv) > 3 else 24
os.makedirs(out, exist_ok=True)
names = sorted(f for f in os.listdir(strips) if f.endswith(".jpg"))
font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 14)
with open(os.path.join(out, "index.txt"), "w") as idx:
    for k, n in enumerate(names):
        idx.write(f"{k + 1}\t{n[:-4]}\n")
for s in range(0, len(names), per):
    group = names[s:s + per]
    im0 = Image.open(os.path.join(strips, group[0]))
    w, h = im0.size
    rows = (len(group) + 1) // 2
    sheet = Image.new("RGB", (2 * (w + 40), rows * (h + 6)), "white")
    d = ImageDraw.Draw(sheet)
    for i, n in enumerate(group):
        x = (i % 2) * (w + 40)
        y = (i // 2) * (h + 6)
        d.text((x + 2, y + h // 2 - 8), str(s + i + 1), fill="black", font=font)
        sheet.paste(Image.open(os.path.join(strips, n)), (x + 38, y))
    sheet.save(os.path.join(out, f"sheet-{s // per + 1:02d}.jpg"), quality=85)
print(len(names), "clips", (len(names) + per - 1) // per, "sheets")
