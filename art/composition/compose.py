#!/usr/bin/env python3
"""compose.py: for trying layouts of the title screen, over its scenes.

The title screen draws one of several 3D scenes, each crossfading into the
next, with the title over them: the words FERKOVIAN BRAINWORMS, and PRESS
START, blinking. This draws a scene as the cart does (320x240, 16 bits a
pixel, dithered), framed as you like, and the title on it, where you like,
at the size you like: so every mockup, yours and ours, has the same
lettering, and differs only in where things are.

    python3 compose.py stills OUT_DIR     every scene, at three moments, untitled
    python3 compose.py example OUT.png    a worked example, the functions below

Needs Python 3, numpy and Pillow, and beside this file: glb2scene.py (which
draws the scenes), scenes/<name>/scene.glb, and Bungee-Regular.ttf.

The functions:

    scene(name, ms=0, pan=0, tilt=0, dolly=1.0)
        The scene as the cart draws it, a 320x240 Pillow image, at `ms`
        milliseconds (the camera drifts, and some things move). Framing:
        `pan` moves the whole scene that many pixels right (negative, left),
        `tilt` that many down (negative, up), by turning the camera; `dolly`
        moves the camera that many times as far from the middle of the scene
        (1.3 is further away, so it's smaller; 0.8 closer).
    title(image, x, y, size, lines=("FERKOVIAN", "BRAINWORMS"), align="centre", gap=2)
        The title, in its lettering, `size` pixels (the font's size), each
        entry of `lines` on a line of its own ("FERKOVIAN BRAINWORMS" as one
        entry is one line). `align`: "left" (x is the left edge), "centre"
        (x is the middle), or "right" (x is the right edge); `y` is the top
        of the first line, `gap` pixels between lines. Returns its box,
        (x0, y0, x1, y1).
    press_start(image, x, y, align="centre")
        PRESS START, in the cart's small pixel letters (5 by 7, fixed size),
        x as for title(), y its top.
    safe_area(image)
        Outlines the title-safe area, to check a mockup against.
    sheet(images, columns=3, scale=2)
        Images side by side, each `scale` times as big, pixels kept sharp.

What a layout has to live with:

- The screen is 320x240, on a TV, over composite. What matters stays inside
  the title-safe area, (32, 24) to (287, 215): a TV may hide the edges.
- One layout for every scene. The title doesn't move while the scenes
  crossfade under it, so it has to sit well on each of them. Each scene's
  framing (pan, tilt, dolly) can be its own.
- The camera drifts: it swings slowly from side to side, 2.5 degrees each
  way every 14 s, and up and down 0.8 degrees every 9 s. So a scene moves
  a little under the title: check a layout at several moments (the
  stills: 0, 3500 and 10500 ms, the middle and both ends of the swing).
- Some scenes have a spinning umbrella in them; some things in the scenes
  move (a horse rocks, washing swings).
- The lettering is a stand-in: judge where it sits and how big it is, not
  how it's drawn. A thought on the lettering itself is welcome in a note.
"""

import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import numpy as np                                      # noqa: E402
import glb2scene                                        # noqa: E402
from PIL import Image, ImageDraw, ImageFont             # noqa: E402

glb2scene.np = np
FONT = os.path.join(HERE, "Bungee-Regular.ttf")
SCENES_DIR = os.path.join(HERE, "scenes")
W, H = 320, 240
SAFE = (32, 24, 287, 215)
MOMENTS_MS = (0, 3500, 10500)

# The lettering: the project's, as its pixel-art title screen draws it.
GOLD = (255, 201, 77)
EDGE = (196, 48, 26)            # its extruded edge, near
EDGE_FAR = (122, 27, 12)        # and far
LINE = (42, 8, 3)               # the outline
WHITE = (255, 250, 236)
SHADOW = (40, 16, 10)


def scenes():
    """The scenes' names, as scene() takes them."""
    return sorted(d for d in os.listdir(SCENES_DIR) if os.path.exists(os.path.join(SCENES_DIR, d, "scene.glb")))


def scene(name, ms=0, pan=0, tilt=0, dolly=1.0):
    sc = glb2scene.read_scene(os.path.join(SCENES_DIR, name, "scene.glb"))
    cam = dict(sc["camera"])
    view = np.array(cam["view"], float)
    f = (H / 2) / math.tan(cam["yfov"] / 2)            # pixels, at the screen's distance
    if dolly != 1.0:
        middle = np.array(sc["umbrella"], float)[:3, 3]   # what the camera drifts round
        ahead = -(view @ np.r_[middle, 1])[2]
        back = np.eye(4)
        back[2, 3] = -ahead * (dolly - 1)
        view = back @ view
        cam["zfar"] = cam["zfar"] + max(0.0, ahead * (dolly - 1))
    if pan:
        a = math.atan(pan / f)
        c, s = math.cos(a), math.sin(a)
        view = np.array([[c, 0, -s, 0], [0, 1, 0, 0], [s, 0, c, 0], [0, 0, 0, 1]]) @ view
    if tilt:
        a = math.atan(tilt / f)
        c, s = math.cos(a), math.sin(a)
        view = np.array([[1, 0, 0, 0], [0, c, s, 0], [0, -s, c, 0], [0, 0, 0, 1]]) @ view
    cam["view"] = view.tolist()
    sc = dict(sc, camera=cam)
    frame = glb2scene.draw_frame(sc, [glb2scene.texture_rgba(t) for t in sc["textures"]], ms)
    bayer = (np.array(glb2scene.BAYER, np.float32) + 0.5) / 16
    five = np.clip(np.floor(frame.colour * 31 / 255 + np.tile(bayer, (H // 4, W // 4))[:, :, None]), 0, 31)
    five = five.astype(np.uint8)
    return Image.fromarray(((five << 3) | (five >> 2)).astype(np.uint8), "RGB")


def title(image, x, y, size, lines=("FERKOVIAN", "BRAINWORMS"), align="centre", gap=2):
    pen = ImageDraw.Draw(image)
    pen.fontmode = "1"                                  # sharp pixels, as the cart would draw it
    font = ImageFont.truetype(FONT, size)
    depth = max(2, round(size / 6))                     # the extruded edge, in pixels
    box = [W, H, 0, 0]
    top = y
    for text in lines:
        l, t, r, b = font.getbbox(text)
        left = {"left": x, "centre": x - (r - l) / 2, "right": x - (r - l)}[align] - l
        for k in range(depth, 0, -1):
            pen.text((left + k, top - t + k), text, font=font, fill=EDGE_FAR if k > depth / 2 else EDGE,
                     stroke_width=1, stroke_fill=LINE)
        pen.text((left, top - t), text, font=font, fill=GOLD, stroke_width=1, stroke_fill=LINE)
        box = [min(box[0], left + l - 1), min(box[1], top - 1),
               max(box[2], left + r + depth + 1), max(box[3], top + (b - t) + depth + 1)]
        top += (b - t) + depth + gap
    return tuple(int(round(v)) for v in box)


GLYPHS = {
    "P": ["XXXX.", "X...X", "X...X", "XXXX.", "X....", "X....", "X...."],
    "R": ["XXXX.", "X...X", "X...X", "XXXX.", "X.X..", "X..X.", "X...X"],
    "E": ["XXXXX", "X....", "X....", "XXXX.", "X....", "X....", "XXXXX"],
    "S": [".XXXX", "X....", "X....", ".XXX.", "....X", "....X", "XXXX."],
    "T": ["XXXXX", "..X..", "..X..", "..X..", "..X..", "..X..", "..X.."],
    "A": [".XXX.", "X...X", "X...X", "XXXXX", "X...X", "X...X", "X...X"],
    " ": ["....."] * 7,
}


def press_start(image, x, y, align="centre"):
    text = "PRESS START"
    w = len(text) * 6 - 1
    x0 = {"left": x, "centre": x - w // 2, "right": x - w}[align]
    px = image.load()
    for n, ch in enumerate(text):
        for j, row in enumerate(GLYPHS[ch]):
            for i, c in enumerate(row):
                if c == "X":
                    for dx, dy, colour in ((1, 1, SHADOW), (0, 0, WHITE)):
                        u, v = x0 + n * 6 + i + dx, y + j + dy
                        if 0 <= u < W and 0 <= v < H:
                            px[u, v] = colour
    return (x0, y, x0 + w + 1, y + 8)


def safe_area(image):
    ImageDraw.Draw(image).rectangle(SAFE, outline=(255, 0, 255))


def sheet(images, columns=3, scale=2):
    columns = min(columns, len(images))
    rows = (len(images) + columns - 1) // columns
    out = Image.new("RGB", (columns * (W * scale + 4), rows * (H * scale + 4)), (24, 24, 24))
    for k, im in enumerate(images):
        out.paste(im.resize((W * scale, H * scale), Image.NEAREST),
                  ((k % columns) * (W * scale + 4), (k // columns) * (H * scale + 4)))
    return out


def main():
    if len(sys.argv) != 3 or sys.argv[1] not in ("stills", "example"):
        sys.exit(__doc__.split("\n\n")[1])
    what, out = sys.argv[1], sys.argv[2]
    if what == "stills":
        os.makedirs(out, exist_ok=True)
        for name in scenes():
            for ms in MOMENTS_MS:
                im = scene(name, ms)
                im.save(os.path.join(out, f"{name}-{ms}.png"))
                im.resize((W * 2, H * 2), Image.NEAREST).save(os.path.join(out, f"{name}-{ms}-2x.png"))
            print(f"compose.py: {name}")
    else:
        # A worked example: two lines, centred at the top; the first scene
        # framed a little further away, and checked at each moment.
        name = scenes()[0]
        images = []
        for ms in MOMENTS_MS:
            im = scene(name, ms, dolly=1.1)
            title(im, W // 2, 30, 26)
            press_start(im, W // 2, 200)
            safe_area(im)
            images.append(im)
        sheet(images).save(out)
        print(f"compose.py: wrote {out}")


if __name__ == "__main__":
    main()
