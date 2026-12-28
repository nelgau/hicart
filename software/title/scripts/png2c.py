#!/usr/bin/env python3
"""png2c.py: the title screen's lettering (assets/, from lettering.py) as C
for the cart.

    python3 scripts/png2c.py OUT.c NAME=PICTURE.png ...

Each picture is the screen's size, transparent where there's nothing; it
goes onto the cart cut down to what's drawn, in 16 bits a texel (RGBA16,
one bit of alpha: the lettering's pixels are there or not), with where it
sits, as a lettering_t named NAME (lettering.h). Python's standard library
only, with glb2scene.py's PNG reading, so building needs no Pillow."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import glb2scene                                        # noqa: E402


def convert(name, path):
    with open(path, "rb") as f:
        width, height, pixels, _, _ = glb2scene.decode_png(f.read())
    drawn = [(i % width, i // width) for i, p in enumerate(pixels) if p[3] >= 128]
    if not drawn:
        raise SystemExit(f"png2c.py: {path}: nothing drawn")
    x0, y0 = min(x for x, _ in drawn), min(y for _, y in drawn)
    x1, y1 = max(x for x, _ in drawn) + 1, max(y for _, y in drawn) + 1
    # Its width a multiple of 4 texels, as the RDP wants a row of 16-bit
    # texels to be 8 bytes; the rest transparent.
    w = (x1 - x0 + 3) & ~3
    values = []
    for y in range(y0, y1):
        for x in range(x0, x0 + w):
            if x < width and x < x1:
                hi, lo = glb2scene.rgba16(*pixels[y * width + x])
                values.append((hi << 8) | lo)
            else:
                values.append(0)
    lines = [f"static const uint16_t texels_{name}[] __attribute__((aligned(8))) = {{"]
    for k in range(0, len(values), 12):
        lines.append("    " + ", ".join(f"0x{v:04x}" for v in values[k:k + 12]) + ",")
    lines.append("};")
    lines.append(f"const lettering_t {name} = {{ .x = {x0}, .y = {y0}, .width = {w}, .height = {y1 - y0},"
                 f" .texels = texels_{name} }};")
    return "\n".join(lines)


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__.split("\n\n")[1])
    out = ["// Written by scripts/png2c.py from the pictures in assets/: don't edit.",
           '#include "title/lettering.h"', ""]
    for arg in sys.argv[2:]:
        name, path = arg.split("=", 1)
        out.append(convert(name, path))
        out.append("")
    os.makedirs(os.path.dirname(os.path.abspath(sys.argv[1])), exist_ok=True)
    with open(sys.argv[1], "w") as f:
        f.write("\n".join(out))


if __name__ == "__main__":
    main()
