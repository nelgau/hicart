#!/usr/bin/env python3
"""Alex's house on Fogo Island, in summer: a scene for the N64 title screen.

    house.py STILL.png [OUT.glb]

STILL.png is the frame of his Vine of 2015-06-06 (eMDXFIFjgHx, at 3.0 s, 480
by 480). The camera stands where he stood, and the meadow, the far shore and
the sky's clouds are painted from that frame, cleaned up and cut to the N64's
texture tiles; everything else (the house, the shed, the pole, the boulder,
the washing, the sea) is modelled and painted here.

Needs numpy, scipy and Pillow. Look at it with glb2c.py --preview OUT.glb.

How it's laid out. Everything is placed by where it lands on the title's
screen: at(col, row, depth) is the point in the world that shows at that
column and row (of 320 by 240) that many metres in front of the camera. The
house's own proportions, and where the camera stood, were worked out from
corners measured in three stills (2015-06-06, 2015-11-25, 2017-01-16). The
world's origin is the foot of the house's near corner; -Z is the way the
camera looks, +Y up, metres. The set goes on past the frame on every side, so
the scene can be framed again: GROUND_COLS, GROUND_BOTTOM, SET_COLS and
SKY_ROWS say how far.
"""

import json
import math
import struct
import sys
import zlib

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage
from scipy.interpolate import RBFInterpolator
from scipy.spatial import Delaunay

RNG = np.random.default_rng(20150606)

# ---------------------------------------------------------------------------
# The cameras: the title's, and the still's (from fitting the three stills)

FOCAL = 501.0                                   # the title's, in its pixels
PHOTO_POS = np.array([13.074, 3.883, 17.808])   # in the house's frame
PHOTO_YAW, PHOTO_PITCH, PHOTO_ROLL, PHOTO_F = 0.81556, 0.026809, 0.012898, 1.58298
YAW = PHOTO_YAW - 18 / 760                      # the title looks a touch to the
PITCH = PHOTO_PITCH + 11 / 760                  # right of the still, and down


def Rx(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])


def Ry(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, 0, -s], [0, 1, 0], [s, 0, c]])


def Rz(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])


CAMERA = Ry(YAW) @ PHOTO_POS
VIEW = Rx(PITCH)


def at(col, row, depth):
    """The point `depth` metres ahead that shows at (col, row)."""
    eye = np.array([(col - 160) / FOCAL, (120 - row) / FOCAL, -1.0]) * depth
    return CAMERA + VIEW.T @ eye


def screen(p):
    """Where a point shows: column, row, depth."""
    x, y, z = VIEW @ (np.asarray(p, float) - CAMERA)
    return 160 - FOCAL * x / z, 120 + FOCAL * y / z, -z


def on_level(col, row, height):
    """The point at that height that shows at (col, row)."""
    ray = at(col, row, 1.0) - CAMERA
    return CAMERA + ray * (height - CAMERA[1]) / ray[1]


def house(x, y, z):
    """From the house's own frame: the long wall along -X, the gable along -Z."""
    return Ry(YAW) @ np.array([x, y, z], float)


PHOTO_TURN = Rz(PHOTO_ROLL) @ Rx(PHOTO_PITCH) @ Ry(PHOTO_YAW) @ (VIEW @ Ry(YAW)).T


def to_photo(col, row):
    """Where the still shows what the title shows at (col, row)."""
    col, row = np.asarray(col, float), np.asarray(row, float)
    d = np.stack([(col - 160) / FOCAL, (120 - row) / FOCAL, -np.ones_like(col)])
    v = np.tensordot(PHOTO_TURN, d, 1)
    return 480 * (0.5 + PHOTO_F * v[0] / -v[2]), 480 * (0.5 - PHOTO_F * v[1] / -v[2])


def from_photo(x, y):
    v = np.array([(x / 480 - 0.5) / PHOTO_F, (0.5 - y / 480) / PHOTO_F, -1.0])
    d = PHOTO_TURN.T @ v
    return 160 + FOCAL * d[0] / -d[2], 120 - FOCAL * d[1] / -d[2]


# ---------------------------------------------------------------------------
# Colour, light

SUN = np.array([-0.42, 0.80, 0.43])             # high, over his left shoulder
SUN = SUN / np.linalg.norm(SUN)


def srgb_to_linear(v):
    v = np.asarray(v, float) / 255
    return np.where(v <= 0.04045, v / 12.92, ((v + 0.055) / 1.055) ** 2.4)


def grey(v):
    return (v, v, v)


def mix(a, b, t):
    return tuple(np.asarray(a, float) * (1 - t) + np.asarray(b, float) * t)


def normal_of(a, b, c):
    n = np.cross(np.subtract(b, a), np.subtract(c, a))
    n = n / np.linalg.norm(n)
    return n if n @ (CAMERA - np.asarray(a)) > 0 else -n


def lit(rgb, n, ambient=0.46, sun=0.62):
    """A colour in the scene's light: sky from above, sun, a little bounce."""
    sky = ambient * (0.8 + 0.2 * n[1])
    k = sky * np.array([0.93, 0.98, 1.10]) + sun * max(0.0, float(n @ SUN)) * np.array([1.05, 1.0, 0.92])
    return tuple(np.clip(np.asarray(rgb, float) * k, 0, 255))


# ---------------------------------------------------------------------------
# Textures: painted as arrays of sRGB floats, quantized to 16-colour palettes


def smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def noise(w, h, scale, seed, wrap=False):
    """Smooth noise, about -1 to 1, its lumps `scale` pixels (x, y) wide."""
    rng = np.random.default_rng(seed)
    n = ndimage.gaussian_filter(rng.normal(size=(h, w)), (scale[1], scale[0]), mode="wrap" if wrap else "reflect")
    return np.clip(n / (n.std() * 2.2), -1, 1)


def five_bits(rgb):
    """To the nearest colour the cart can keep."""
    return np.round(np.clip(rgb, 0, 255) * 31 / 255) * 255 / 31


def palettize(rgb, colours=16, alpha=None, dither=0.6, seed=1, weights=None):
    """An image to a palette the cart keeps exactly, by k-means, with a
    little error diffusion. Returns (indices, palette, transparent index)."""
    h, w = rgb.shape[:2]
    keep = np.ones((h, w), bool) if alpha is None else alpha
    k = colours if alpha is None else colours - 1
    pixels = rgb[keep].reshape(-1, 3)
    rng = np.random.default_rng(seed)
    scale = np.array([0.9, 1.2, 0.8])           # the eye's, roughly
    data = pixels * scale
    centres = data[rng.integers(len(data))][None]
    while len(centres) < k:                     # k-means++, seeded
        d2 = ((data[:, None] - centres[None]) ** 2).sum(-1).min(1)
        if d2.sum() < 1e-6:
            break
        centres = np.vstack([centres, data[rng.choice(len(data), p=d2 / d2.sum())]])
    for _ in range(25):
        near = ((data[:, None] - centres[None]) ** 2).sum(-1).argmin(1)
        for j in range(len(centres)):
            if (near == j).any():
                centres[j] = data[near == j].mean(0)
    palette = np.unique(five_bits(centres / scale), axis=0)
    work = rgb.astype(float).copy()
    out = np.zeros((h, w), int)
    for y in range(h):
        for x in range(w):
            if not keep[y, x]:
                continue
            want = work[y, x]
            j = int((((palette - want) * scale) ** 2).sum(1).argmin())
            out[y, x] = j
            err = (want - palette[j]) * dither
            for dx, dy, f in ((1, 0, 7 / 16), (-1, 1, 3 / 16), (0, 1, 5 / 16), (1, 1, 1 / 16)):
                if 0 <= x + dx < w and y + dy < h:
                    work[y + dy, x + dx] += err * f
    clear = None
    if alpha is not None:
        # The clear texels take the colour of the leaves' own dark, so the
        # filter's blend at a cut edge isn't towards black.
        clear = len(palette)
        palette = np.vstack([palette, five_bits(pixels.mean(0) * 0.8)])
        out[~keep] = clear
    return out, palette, clear


def png(indices, palette=None, clear=None):
    """A PNG: with a palette, or grey, or RGB."""
    h, w = indices.shape[:2]

    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
    raw = b"".join(b"\0" + bytes(int(v) for v in np.ravel(row)) for row in indices)
    kind = 3 if palette is not None else 0 if indices.ndim == 2 else 2
    out = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, kind, 0, 0, 0))
    if palette is not None:
        out += chunk(b"PLTE", bytes(int(round(v)) for c in palette for v in c))
        if clear is not None:
            out += chunk(b"tRNS", bytes(0 if j == clear else 255 for j in range(len(palette))))
    return out + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b"")


class Texture:
    def __init__(self, name, png_bytes, size, repeat=(False, False)):
        self.name, self.png, self.size, self.repeat = name, png_bytes, size, repeat


TEXTURES = []


def texture(name, rgb, repeat=(False, False), **how):
    indices, palette, clear = palettize(rgb, **how)
    t = Texture(name, png(indices, palette, clear), (rgb.shape[1], rgb.shape[0]), repeat)
    TEXTURES.append(t)
    return t


def texture16(name, rgb, repeat=(False, False)):
    """In 16-bit colour, for what a palette would band: nudged between the
    cart's 32 levels a channel by a fine ordered dither, half strength."""
    h, w = rgb.shape[:2]
    bayer = (np.array([[0, 2], [3, 1]]) + 0.5) / 4 - 0.5
    nudge = np.tile(bayer, (h // 2, w // 2))[..., None] * 255 / 31 * 0.5
    t = Texture(name, png(five_bits(rgb + nudge).round().astype(int)), (w, h), repeat)
    TEXTURES.append(t)
    return t


def bake(paint, box, size, over=6):
    """Paints paint(X, Y) -> rgb over a box (x0, x1, y0, y1; y0 at the top)
    into a w by h tile, `over` by `over` samples a texel. The box's edges
    are the outer texels' centres, so neighbouring tiles meet on the same
    texels."""
    x0, x1, y0, y1 = box
    w, h = size
    u = (np.arange(w * over) + 0.5) / over - 0.5
    v = (np.arange(h * over) + 0.5) / over - 0.5
    X, Y = np.meshgrid(x0 + (x1 - x0) * u / (w - 1), y0 + (y1 - y0) * v / (h - 1))
    rgb = paint(X, Y)
    return rgb.reshape(h, over, w, over, -1).mean((1, 3))


class Tile:
    """A texture over a box, and the texture coordinates in it."""

    def __init__(self, tex, box, cell=None):
        self.tex, self.box = tex, box
        self.cell = cell or (0, 0) + tex.size       # its place in an atlas

    def uv(self, x, y):
        x0, x1, y0, y1 = self.box
        cx, cy, cw, ch = self.cell
        w, h = self.tex.size
        return ((cx + 0.5 + (x - x0) / (x1 - x0) * (cw - 1)) / w,
                (cy + 0.5 + (y - y0) / (y1 - y0) * (ch - 1)) / h)


# ---------------------------------------------------------------------------
# Meshes


class Mesh:
    def __init__(self, name, tex=None):
        self.name, self.tex = name, tex
        self.vertices, self.index, self.triangles = [], {}, []

    def vertex(self, p, colour, uv):
        key = tuple(np.round(p, 6)) + tuple(np.round(colour, 2)) + tuple(np.round(uv or (0, 0), 6))
        if key not in self.index:
            self.index[key] = len(self.vertices)
            self.vertices.append((tuple(p), tuple(colour), tuple(uv) if uv else (0, 0)))
        return self.index[key]

    def tri(self, a, b, c):
        """Three corners, each (position, colour, uv or None)."""
        k = [self.vertex(*v) for v in (a, b, c)]
        if len(set(k)) == 3:
            self.triangles.append(k)

    def quad(self, a, b, c, d):
        self.tri(a, b, c)
        self.tri(a, c, d)


class Node:
    """A node: its meshes, and where it turns. What moves, or could, has
    its origin there (its meshes are in its own axes)."""

    def __init__(self, name, meshes, origin=(0, 0, 0), axes=None, extras=None):
        self.name, self.meshes, self.origin = name, meshes, np.asarray(origin, float)
        self.axes = np.eye(3) if axes is None else axes     # columns: its X, Y, Z
        self.extras = extras or {}


def triangulate(points, segments, stretch=2.2):
    """A constrained Delaunay triangulation of (col, row) points in which
    every segment is an edge. Rows are stretched first, so triangles come
    out wide and flat: on the cart a triangle costs its height."""
    pts = np.asarray(points, float) * (1.0, stretch)
    tris = [list(t) for t in Delaunay(pts).simplices]

    def side(a, b, c):
        return ((pts[b] - pts[a])[0] * (pts[c] - pts[a])[1] - (pts[b] - pts[a])[1] * (pts[c] - pts[a])[0])

    def crosses(a, b, c, d):
        if len({a, b, c, d}) < 4:
            return False
        return side(a, b, c) * side(a, b, d) < -1e-9 and side(c, d, a) * side(c, d, b) < -1e-9

    for a, b in segments:
        for _ in range(400):
            edges = {}
            for n, t in enumerate(tris):
                for k in range(3):
                    edges.setdefault(frozenset((t[k], t[(k + 1) % 3])), []).append(n)
            if frozenset((a, b)) in edges:
                break
            crossing = [e for e in edges if crosses(a, b, *e) and len(edges[e]) == 2]
            RNG.shuffle(crossing)
            for e in crossing:                  # flip the first that can be
                n, m = edges[e]
                c, d = tuple(e)
                p = next(v for v in tris[n] if v not in e)
                q = next(v for v in tris[m] if v not in e)
                if crosses(p, q, c, d):
                    tris[n], tris[m] = [p, q, c], [p, q, d]
                    break
            else:
                raise RuntimeError(f"can't make {points[a]} to {points[b]} an edge")
        else:
            raise RuntimeError(f"too many flips from {points[a]} to {points[b]}")
    return [t for t in tris if abs(side(*t)) > 1e-7]


def inside(polygon, x, y):
    out = False
    for (x0, y0), (x1, y1) in zip(polygon, polygon[1:] + polygon[:1]):
        if (y0 > y) != (y1 > y) and x < (x1 - x0) * (y - y0) / (y1 - y0) + x0:
            out = not out
    return out


# ---------------------------------------------------------------------------
# The still, cleaned up: what the meadow, the far shore and the sky are
# painted from


def load_still(path):
    image = Image.open(path).convert("RGB")
    if image.size != (480, 480):
        sys.exit(f"house: {path} is {image.size}, not the 480 by 480 still")
    return np.asarray(image).astype(float)


PAD = 200       # the set reaches well past the still's edges


def pad(still):
    return np.pad(still, ((PAD, PAD), (PAD, PAD), (0, 0)), mode="reflect")


def polygon_mask(shape, polygons, feather):
    mask = Image.new("L", (shape[1], shape[0]))
    pen = ImageDraw.Draw(mask)
    for polygon in polygons:
        pen.polygon([(x + PAD, y + PAD) for x, y in polygon], fill=255)
    return ndimage.gaussian_filter(np.asarray(mask).astype(float) / 255, feather)


def sample_still(padded, col, row):
    x, y = to_photo(col, row)
    return np.stack([ndimage.map_coordinates(padded[..., k], [y + PAD, x + PAD], order=1, mode="nearest")
                     for k in range(3)], -1)


def meadow_painting(still):
    """The ground of the still, without what stands on it."""
    p = pad(still)
    h, w = p.shape[:2]

    def clone(polygons, dx, dy, feather=2.5, gain=1.0):
        """Paint over the polygons with what's (dx, dy) away."""
        m = np.clip(polygon_mask((h, w), polygons, feather) * 1.6 - 0.1, 0, 1)[..., None]
        source = np.roll(p, (-dy, -dx), (0, 1)) * gain
        p[:] = p * (1 - m) + source * m

    # The house and what's by it, bottom first, from the open meadow.
    clone([[(228, 300), (243, 332), (300, 343), (345, 349), (345, 300)]], -20, 34)
    clone([[(338, 300), (338, 366), (352, 386), (372, 384), (392, 380), (392, 300)]], -78, 6)
    clone([[(385, 300), (385, 382), (420, 377), (470, 384), (482, 392), (570, 392), (570, 334), (478, 330), (462, 300)]],
          -150, 4, gain=1.02)
    clone([[(104, 262), (104, 322), (222, 325), (223, 262)]], -8, 58)
    clone([[(-70, 262), (-70, 290), (130, 290), (130, 262)]], 0, 26, feather=1.0)
    clone([[(456, 262), (456, 318), (570, 318), (570, 262)]], 0, 58, feather=1.0)
    clone([[(322, 372), (322, 680), (570, 680), (570, 372)]], -225, 0)      # the flat rock: it's a mesh of its own
    # Past the still's edges it's mirrored so far, and mirrors show: open
    # meadow instead, from places with nothing in them to see twice.
    clone([[(322, 432), (322, 680), (440, 680), (440, 432)]], -186, 0, feather=5)
    clone([[(432, 432), (432, 680), (570, 680), (570, 432)]], -296, 0, feather=5)
    clone([[(556, 250), (556, 680), (680, 680), (680, 250)]], -418, 4, feather=5)
    clone([[(518, 344), (518, 392), (562, 392), (562, 344)]], -286, 0, feather=4)
    clone([[(484, 300), (484, 348), (680, 348), (680, 300)]], -345, 6, feather=3)
    clone([[(-200, 250), (-200, 338), (-4, 338), (-4, 250)]], 112, 0, feather=4)
    clone([[(-200, 334), (-200, 680), (-4, 680), (-4, 334)]], 236, 0, feather=4)
    clone([[(-200, 482), (-200, 680), (680, 680), (680, 482)]], 26, -96, feather=6)
    return p


def grade(rgb, gain, gamma, saturation, tint=(1, 1, 1), only_colour=False):
    """Brighter, and more saturated, and tinted: all of it, or (only_colour)
    only what has some colour, so grass turns greener and rock stays rock."""
    v = 255 * (np.clip(rgb, 0, 255) / 255) ** gamma * gain
    lum = (v @ np.array([0.30, 0.59, 0.11]))[..., None]
    k = 1.0
    if only_colour:
        k = smoothstep(0.16, 0.36, (v.max(-1) - v.min(-1)) / np.maximum(v.max(-1), 1))[..., None]
    return np.clip((lum + (v - lum) * (1 + (saturation - 1) * k)) * (1 + (np.asarray(tint) - 1) * k), 0, 255)


# ---------------------------------------------------------------------------
# The ground: a relief of the still's own meadow. Each vertex is a place on
# the screen and a depth.

SEA_LEVEL = -2.0
SHORE_DEPTH = 124.0

# The house, in metres (fitted): length, width, height to the eaves and ridge.
L, W, EAVES, RIDGE = 5.69, 4.21, 3.07, 4.64
PITCHED = (RIDGE - EAVES) / (W / 2)
POST = 0.24                                     # it stands on posts: the far corner's, as wide as this

# (where in the still, how high the ground is there): the lie of the land.
LIE = [
    ((-40, 455), 0.75), ((120, 455), 0.60), ((240, 455), 0.60), ((360, 455), 0.75), ((520, 455), 0.95),
    ((-40, 400), 0.85), ((120, 400), 0.75), ((240, 400), 0.75), ((420, 395), 1.05), ((530, 395), 1.00),
    ((-40, 340), 0.75), ((110, 345), 0.50), ((240, 356), 0.40), ((382, 364), 0.80), ((520, 360), 0.45),
    ((-40, 296), 0.35), ((45, 296), 0.30), ((95, 300), 0.10), ((232, 314), -1.00), ((262, 318), -0.70),
    ((442, 324), -0.90), ((480, 319), -0.95), ((560, 319), -0.95), ((500, 340), -0.35), ((560, 345), -0.10),
    # Past the frame.
    ((-125, 296), 0.35), ((-125, 345), 0.75), ((-125, 400), 0.85), ((-125, 455), 0.80), ((640, 319), -0.95),
    ((640, 345), -0.15), ((640, 395), 0.90), ((640, 455), 0.95), ((-125, 535), 0.75), ((120, 535), 0.65),
    ((360, 535), 0.70), ((640, 535), 0.90),
]

# The set reaches past the frame on every side, so it can be framed again
# without being made again: 24 pixels any way and 10% further back, with the
# drift on top (REQUIREMENTS.md), and all of those at once. What's near
# needs more than what's far.
GROUND_BOTTOM = 330.0
GROUND_COLS = [-106.0, -30.0, 37.0, None, None, None, 348.0, 434.0] # its tiles' edges (the Nones: at the walls' corners)
AT_SHED, AT_MIDDLE, AT_GABLE = 3, 4, 5
GROUND_ROWS = [(142.0, 206.0), (190.0, 253.0), (247.0, 332.0)]      # three rows of them, overlapping
GROUND_SEAMS = (197.0, 250.0)                                       # where one gives way to the next


def shed_corners():
    """The shed's corners at its floor: far left, near, right (from the still)."""
    near = at(*from_photo(175, 317), 41.0)
    left = on_level(from_photo(116, 300)[0], from_photo(116, 308.5)[1], near[1])
    right = on_level(from_photo(221, 300)[0], from_photo(221, 313.5)[1], near[1])
    return left, near, right


# ---------------------------------------------------------------------------
# All of it


def build(still):
    """The scene's nodes, what's nearest first (a pixel hidden behind what's
    already drawn costs the cart less)."""
    photo = meadow_painting(still)

    # ----- What stands on the ground: where each touches it ----------------
    O, A, M, B = house(0, -0.10, 0), house(-L, -0.12, 0), house(-L / 2, -0.10, 0), house(0, -0.50, -W)
    G = house(0, -0.24, -W / 2)
    P = house(0, -0.46, -W + POST)

    s_left, s_near, s_right = shed_corners()
    drop = np.array([0, -0.42, 0])
    shed_foot = [s_left + drop * 0.7, s_near + drop, s_right + drop * 1.3]

    POLE_D = 16.6
    pole_foot = [at(237.2, 193.0, POLE_D), at(240.0, 194.4, POLE_D - 0.14), at(244.8, 193.4, POLE_D - 0.02)]
    brace_l_foot = [at(220.4, 203.6, 14.9), at(222.6, 205.2, 14.8), at(225.0, 204.0, 14.9)]
    brace_r_foot = [at(296.0, 208.6, 14.6), at(299.0, 209.4, 14.5), at(300.2, 207.0, 14.7)]

    GROUND_COLS[AT_SHED:AT_GABLE + 1] = [screen(shed_foot[1])[0], screen(M)[0], screen(G)[0]]
    gable_col = GROUND_COLS[AT_GABLE]
    # The boulder's foot, left to right in front, and its hidden back.
    boulder_front = [(247.5, 193.5, 17.3), (256.0, 198.5, 16.9), (gable_col, 201.4, 16.65), (284.0, 203.5, 16.4),
                     (298.0, 200.5, 16.6), (304.0, 195.5, 17.0)]
    boulder_front = [at(*v) for v in boulder_front]
    boulder_back = [at(292.0, 191.5, 18.0), at(gable_col, 190.5, 18.2)]

    slab_ring, slab_top = slab_corners(gable_col)

    # ----- The ground's lie ------------------------------------------------
    known = []
    for (x, y), height in LIE:
        c, r = from_photo(x, y)
        known.append((c, r, screen(on_level(c, r, height))[2]))
    fixed = [O, A, M, B, G, P] + shed_foot + pole_foot + brace_l_foot + brace_r_foot + boulder_front + boulder_back + slab_ring
    known += [screen(p) for p in fixed]
    known = np.array(known)
    # One over the depth: over flat ground, that's flat on the screen too.
    lie = RBFInterpolator(known[:, :2] / 100, 1 / known[:, 2], kernel="linear", smoothing=0)

    def ground_at(c, r):
        return at(c, r, 1 / float(lie([[c / 100, r / 100]])[0]))

    # ----- The ground's mesh, on the screen --------------------------------
    points, position = [], []

    def point(p=None, cr=None):
        """A ground vertex: a fixed 3D point, or a place on the screen."""
        if p is not None:
            c, r, _ = screen(p)
        else:
            c, r = cr
            p = ground_at(c, r)
        for k, q in enumerate(points):
            if abs(q[0] - c) < 1e-4 and abs(q[1] - r) < 1e-4:
                return k
        points.append((c, r))
        position.append(np.asarray(p, float))
        return len(points) - 1

    segments = []

    def chain(ks, closed=False):
        segments.extend(zip(ks, ks[1:] + ks[:1] if closed else ks[1:]))
        return ks

    def still_points(pts):
        return [point(cr=from_photo(*p)) for p in pts]

    c0, c1 = GROUND_COLS[0], GROUND_COLS[-1]
    # The skyline of the land, left to right. The rock ledge, down to the
    # shed; the shore between it and the house; the shore to the right.
    rim = lambda c, y: [point(cr=(c, from_photo(c * 1.513 + 15.4, y)[1]))]      # at a column, a still's row
    left_rim = rim(c0, 296) + still_points([(-104, 293), (-72, 295.5)]) + rim(GROUND_COLS[1], 294) + still_points([(12, 293.5), (38, 296.5), (56, 294)])
    left_rim += rim(GROUND_COLS[2], 293.6) + still_points([(100, 296), (112, 302)])
    shed_ks = [point(p=p) for p in shed_foot]
    between = still_points([(226, 316), (235, 312.5), (252, 314)])
    behind_a = point(cr=(168, 163))
    ks_a, ks_m, ks_o, ks_g, ks_p, ks_b = (point(p=p) for p in (A, M, O, G, P, B))
    behind_b = point(cr=(279, 168))
    right_rim = still_points([(446, 319), (463, 317.5), (480, 320), (497, 318)]) + rim(GROUND_COLS[6], 321) + still_points([(570, 318.5), (600, 320.5)]) + rim(c1, 319)
    outline = left_rim + shed_ks + between + [behind_a, ks_a, ks_m, ks_o, ks_g, ks_p, ks_b, behind_b] + right_rim
    outline += [point(cr=(c, GROUND_BOTTOM)) for c in reversed(GROUND_COLS)]
    bottom = outline[:-len(GROUND_COLS) - 1:-1]                 # left to right
    chain(outline, closed=True)
    # The seams between the rows of tiles: a vertex at each tile's edge (but
    # for the upper one at the gable's, which runs under the boulder).
    upper = [point(cr=(c, GROUND_SEAMS[0])) if n != AT_GABLE else None for n, c in enumerate(GROUND_COLS)]
    lower = [point(cr=(c, GROUND_SEAMS[1])) for c in GROUND_COLS]

    # What stands on the ground stands in a hole in it, its foot the hole's edge.
    holes = []
    pole_ks = [point(p=p) for p in pole_foot]
    chain(pole_ks, True)
    holes.append(pole_ks)
    for foot in (brace_l_foot, brace_r_foot):
        ks = [point(p=p) for p in foot]
        chain(ks, True)
        holes.append(ks)
    boulder_ks = [point(p=p) for p in boulder_front + boulder_back]
    chain(boulder_ks, True)
    holes.append(boulder_ks)

    slab_ks = [point(p=p) for p in slab_ring]
    chain(slab_ks, True)
    holes.append(slab_ks)

    # Where tufts of grass grow: an edge each, for the tuft to stand on.
    TUFTS = [((-24, 232), (10, 235), 19), ((14, 214), (40, 215.5), 13), ((62, 190), (82, 191), 9),
             ((118, 184.5), (136, 185), 8), ((204, 193), (219, 194), 9), ((203, 217), (217, 213.5), 9),
             ((305, 204), (324, 202.5), 10), ((330, 246), (347, 242), 17), ((196, 238), (214, 241.5), 11), ((58, 239), (88, 241), 15),
             ((158, 177.6), (172, 179.4), 5), ((178, 181.5), (196, 184.0), 5),
             # Past the frame.
             ((-70, 206), (-44, 208), 13), ((-88, 236), (-56, 238), 18), ((360, 206), (384, 204.5), 12), ((372, 238), (402, 235), 18),
             ((-20, 272), (14, 275), 20), ((96, 266), (128, 268), 17), ((214, 272), (246, 270), 18), ((296, 278), (330, 275), 20)]
    tuft_ks = []
    for a, b, tall in TUFTS:
        ks = [point(cr=a), point(cr=b)]
        chain(ks)
        tuft_ks.append((ks, tall))

    # Down each tile's edge, round what stands on it.
    for n in (1, 2, AT_SHED, AT_MIDDLE, 6):
        c = GROUND_COLS[n]
        top_k = next(k for k in outline if abs(points[k][0] - c) < 1e-3 and points[k][1] < GROUND_SEAMS[0] - 1)
        rows = [r for r in (166.0, 180.0) if r > points[top_k][1] + 6]
        chain([top_k] + [point(cr=(c, r)) for r in rows] + [upper[n], point(cr=(c, 222.0)), lower[n], bottom[n]])
    chain([ks_g, boulder_ks[-1]])
    chain([boulder_ks[2], slab_ks[2]])
    chain([slab_ks[8], lower[AT_GABLE], bottom[AT_GABLE]])
    # Across: the upper seam runs along the pole's foot and the boulder's.
    seams = [upper[:AT_GABLE] + pole_ks[1:] + boulder_ks[:6] + upper[AT_GABLE + 1:], lower]
    for seam in seams:
        chain(seam)

    # And the rest, few: the painting carries the detail.
    for c, r in [(8, 164), (8, 180), (28, 172), (84, 163), (84, 178), (100, 200), (140, 172), (160, 190), (176, 205),
                 (150, 222), (84, 220), (0, 205), (314, 190), (330, 178), (338, 208), (206, 186.5),
                 (-64, 172), (380, 180), (-64, 222), (380, 222), (c0, 175), (c0, 222), (c1, 180), (c1, 222),
                 (4, 264), (70, 290), (160, 290), (270, 298), (380, 266), (-64, 290), (380, 296)]:
        point(cr=(c, r))
    # Those on the sides belong to the outline: put them in its chain.
    for c in (c0, c1):
        on_side = sorted((points[k][1], k) for k in range(len(points)) if abs(points[k][0] - c) < 1e-6)
        ks = [k for _, k in on_side]
        segments[:] = [s for s in segments if not (s[0] in ks and s[1] in ks)]
        chain(ks)

    # The relief is of what the camera sees, so every triangle faces it, and
    # none runs off: a slip in LIE shows here.
    depths = [screen(p)[2] for p in position]
    if not 6 < min(depths) < max(depths) < 60:
        raise RuntimeError(f"the ground runs from {min(depths):.1f} to {max(depths):.1f} m away")
    tris = triangulate(points, segments)
    outline_xy = [points[k] for k in outline]
    hole_xy = [[points[k] for k in h] for h in holes]

    def middle(t):
        return tuple(sum(points[k][i] for k in t) / 3 for i in (0, 1))
    tris = [t for t in tris if inside(outline_xy, *middle(t)) and not any(inside(h, *middle(t)) for h in hole_xy)]
    # What's covered must be the outline less the holes, or there's a gap.
    area = lambda ps: abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(ps, ps[1:] + ps[:1]))) / 2
    gap = area(outline_xy) - sum(map(area, hole_xy)) - sum(area([points[k] for k in t]) for t in tris)
    if abs(gap) > 0.01:
        raise RuntimeError(f"the ground has a gap of {gap:.2f} square pixels: do two edges cross?")

    # ----- The meadow's painting, in tiles ----------------------------------
    shade = shadow_painting()

    def meadow(C, R):
        rgb = sample_still(photo, C, R)
        rgb = grade(rgb, 1.34, 0.90, 1.16, (0.98, 1.03, 0.88), only_colour=True)
        # The further right the still goes, the greener: carry some left.
        green = smoothstep(150, 215, C) * (1 - smoothstep(228, 262, C)) * smoothstep(172, 186, R)
        rgb = rgb * (1 + green[..., None] * np.array([-0.05, 0.06, -0.04]))
        # Calm where PRESS START goes.
        calm = (smoothstep(86, 112, C) * (1 - smoothstep(208, 234, C)) * smoothstep(198, 208, R) * (1 - smoothstep(226, 236, R)))
        soft = np.array([88.0, 88.0, 42.0])
        rgb = rgb * (1 - 0.62 * calm[..., None]) + soft * 0.62 * calm[..., None]
        s = ndimage.map_coordinates(shade, [(R + 20) * 4, (C + 40) * 4], order=1, mode="nearest")
        return rgb * s[..., None]

    tiles = {}
    ground_meshes = {}
    for j in range(len(GROUND_ROWS)):
        for i in range(len(GROUND_COLS) - 1):
            box = (GROUND_COLS[i], GROUND_COLS[i + 1]) + GROUND_ROWS[j]
            tex = texture(f"meadow_{j}{i}", bake(meadow, box, (64, 64), 3), dither=0.75)
            tiles[i, j] = Tile(tex, box)
            ground_meshes[i, j] = Mesh(f"meadow_{j}{i}", tex)

    seams_xy = [[points[k] for k in seam] for seam in seams]
    for t in tris:
        c, r = middle(t)
        i = int(np.searchsorted(GROUND_COLS, c)) - 1
        j = sum(r > np.interp(c, *zip(*seam)) for seam in seams_xy)
        ground_meshes[i, j].tri(*[(position[k], grey(255), tiles[i, j].uv(*points[k])) for k in t])

    # ----- Grass that stands up --------------------------------------------
    tuft_tex, tuft_cells = tuft_texture()
    tufts = Mesh("tufts", tuft_tex)
    for n, (ks, tall) in enumerate(tuft_ks):
        a, b = (position[k] for k in ks)
        cell = tuft_cells[n % 2]
        up = tall / FOCAL * screen((a + b) / 2)[2]
        lean = np.array([0.10 * up, up, 0.0])
        lo, hi = grey(205), grey(255)
        flip = n % 3 == 1
        u0, u1 = (cell[1], cell[0]) if flip else (cell[0], cell[1])
        tufts.quad((a, lo, (u0, cell[3])), (b, lo, (u1, cell[3])), (b + lean, hi, (u1, cell[2])), (a + lean, hi, (u0, cell[2])))

    # And short grass along the land's edge, and at the foot of the house.
    def fringe(p, q, tall, k0):
        a, b = position[p], position[q]
        cell = tuft_cells[2 + k0 % 2]
        ca, cb = screen(a), screen(b)
        width = abs(cb[0] - ca[0]) / 62.0       # the strip's texels, one to a pixel
        start = (0.37 * k0) % max(1e-6, 1 - min(width, 1))
        u0 = cell[0] + (cell[1] - cell[0]) * start
        u1 = cell[0] + (cell[1] - cell[0]) * min(1, start + width)
        rise = lambda p, c: p + np.array([0.0, tall / FOCAL * c[2], 0.16])
        tufts.quad((a, grey(196), (u0, cell[3])), (b, grey(196), (u1, cell[3])), (rise(b, cb), grey(248), (u1, cell[2])), (rise(a, ca), grey(248), (u0, cell[2])))
    edge = left_rim[left_rim.index(still_points([(56, 294)])[0]) + 1:] + shed_ks
    for n, (p, q) in enumerate(zip(edge, edge[1:])):
        fringe(p, q, 4.5 if n < 3 else 3.8, n)
    for n, (p, q) in enumerate(((ks_a, ks_m), (ks_m, ks_o))):
        fringe(p, q, 5.0, n + 5)
    foot = slab_ks[6:] + slab_ks[:1]            # the flat rock's near side
    for n, (p, q) in enumerate(zip(foot, foot[1:])):
        fringe(p, q, 7.0, n)
    for n, (p, q) in enumerate(zip(right_rim, right_rim[1:])):
        fringe(p, q, 3.5, n + 7)

    # ----- The house --------------------------------------------------------
    house_meshes = build_house(A, M, O, G, P, B)
    # ----- The shed ----------------------------------------------------------
    shed = build_shed(s_left, s_near, s_right, shed_foot)
    # ----- The pole, its braces, the boulder ----------------------------------
    pole, pulley = build_pole(pole_foot, brace_l_foot, brace_r_foot)
    boulder = build_boulder(boulder_front)
    slab = build_slab(pad(still), slab_ring, slab_top)
    # ----- The washing ----------------------------------------------------------
    line, washing = build_washing(POLE_D)
    # ----- What's far away -------------------------------------------------------
    sea = build_sea()
    backdrop = build_backdrop(still)

    static = [pole, line, tufts, slab, boulder] + house_meshes + [ground_meshes[k] for k in sorted(ground_meshes, key=lambda k: (-k[1], k[0]))]
    static += [shed]
    nodes = [Node(m.name, [m]) for m in static if m.triangles]
    nodes += [pulley] + washing + [sea] + backdrop
    return nodes


def shadow_painting():
    """The shadows on the meadow, over the screen (four samples a pixel):
    1 where there's none."""
    im = Image.new("L", ((348 + 80) * 4, (251 + 40) * 4), 255)
    pen = ImageDraw.Draw(im)

    def poly(pts, v):
        pen.polygon([((c + 40) * 4, (r + 20) * 4) for c, r in pts], fill=v)
    poly([(150, 172), (150, 177.5), (196, 184), (240, 191), (262, 189), (292, 181), (292, 172)], 120)     # the house's foot
    poly([(78, 158), (76, 163), (108, 167), (138, 165), (142, 158)], 120)                                 # the shed's
    poly([(244, 193), (262, 201), (284, 206), (302, 203), (322, 196), (316, 190), (300, 188)], 105)       # the boulder's
    poly([(238, 192.5), (241, 196), (262, 190), (262, 187)], 110)                                         # the pole's
    poly([(221, 203), (223, 207), (240, 200.5), (240, 197)], 135)
    return ndimage.gaussian_filter(np.asarray(im).astype(float) / 255, 6)


# ---------------------------------------------------------------------------
# The house

RED = np.array([111.0, 38.0, 35.0])
WHITE = np.array([232.0, 228.0, 222.0])
BOARD = 4 * EAVES / 63                          # a clapboard: four texels


def clapboard(X, Y, seed):
    """Red clapboard: each board lighter towards its lower edge, a dark line
    of shadow under it, and no two boards quite the same."""
    n = np.floor(Y / BOARD).astype(int)
    t = Y / BOARD - n                           # 0 at a board's foot
    rng = np.random.default_rng(seed)
    tone = 1 + rng.uniform(-0.07, 0.07, 64)[np.clip(n + 4, 0, 63)]
    shade = 1.06 - 0.10 * t
    shade = np.where(t > 0.80, 0.60, shade)     # the shadow of the board above
    rgb = RED * (tone * shade)[..., None]
    worn = noise(X.shape[1], X.shape[0], (22, 5), seed + 5)
    return rgb * (1 + 0.05 * worn)[..., None]


def rect(X, Y, x0, x1, y0, y1):
    return (X >= x0) & (X <= x1) & (Y >= y0) & (Y <= y1)


def window(rgb, X, Y, x0, x1, y0, y1, frame, bar, across=2, down=2):
    """A white-framed window, its panes reflecting a little sky."""
    out = rect(X, Y, x0, x1, y0, y1)
    rgb[out] = WHITE
    gx0, gx1, gy0, gy1 = x0 + frame, x1 - frame, y0 + frame * 1.1, y1 - frame * 1.1
    glass = rect(X, Y, gx0, gx1, gy0, gy1)
    t = np.clip((Y - gy0) / (gy1 - gy0), 0, 1)
    pane = np.array([26.0, 30.0, 42.0]) * (1 - t)[..., None] + np.array([64.0, 82.0, 108.0]) * t[..., None]
    rgb[glass] = pane[glass]
    for k in range(1, across):
        x = gx0 + (gx1 - gx0) * k / across
        rgb[glass & (abs(X - x) < bar / 2)] = WHITE * 0.95
    for k in range(1, down):
        y = gy0 + (gy1 - gy0) * k / down
        rgb[glass & (abs(Y - y) < bar / 2)] = WHITE * 0.95
    under = rect(X, Y, x0 - 0.02, x1 + 0.02, y0 - 0.09, y0)
    rgb[under] *= 0.62
    return rgb


def long_wall(X, Y):
    """The long wall, X from -L to 0, Y from the sill up."""
    rgb = clapboard(X, Y, 11)
    window(rgb, X, Y, -3.38, -2.42, 0.90, 2.03, 0.17, 0.085)
    for x0, x1 in ((-L, -L + 0.17), (-0.19, 0.0)):
        rgb[rect(X, Y, x0, x1, -1, 9)] = WHITE
    rgb[Y < 0.12] = WHITE * 0.80                # the sill board
    eave = smoothstep(EAVES - 0.42, EAVES - 0.10, Y)
    return rgb * (1 - 0.42 * eave)[..., None]


def gable_wall(X, Y):
    """The gable, X from 0 at the near corner to W, Y from the sill up."""
    rgb = clapboard(X, Y, 23)
    window(rgb, X, Y, 1.60, 2.60, 2.76, 3.86, 0.19, 0.10)
    # The double doors: white round them and between, a white disc on each.
    d0, d1, top = 1.24, 2.74, 2.05
    doors = rect(X, Y, d0, d1, 0.10, top)
    boards = RED * 0.90
    rgb[doors] = boards
    mid = (d0 + d1) / 2
    edge = doors & ((X < d0 + 0.13) | (X > d1 - 0.13) | (Y > top - 0.13) | (abs(X - mid) < 0.075))
    rgb[edge] = WHITE
    for x in (mid - 0.33, mid + 0.33):
        rgb[((X - x) / 0.155) ** 2 + ((Y - 1.28) / 0.15) ** 2 < 1] = WHITE
    for x0, x1 in ((0.0, 0.20), (W - 0.18, W)):
        rgb[rect(X, Y, x0, x1, -1, EAVES + 0.1)] = WHITE
    rgb[Y < 0.13] = WHITE * 0.92
    # The bargeboards' shadow, down both slopes.
    under = EAVES + PITCHED * np.minimum(X, W - X) - Y
    return rgb * (1 - 0.38 * (1 - smoothstep(0.05, 0.30, under)))[..., None]


def shingles(X, Y):
    """The roof, X along it, Y up the slope from the eaves, in metres: old
    shingles gone nearly white in the sun."""
    course = 0.262
    n = np.floor(Y / course).astype(int)
    t = Y / course - n
    rng = np.random.default_rng(5)
    offset = rng.uniform(0, 1, 64)[np.clip(n + 2, 0, 63)]
    k = np.floor(X / 0.34 + offset).astype(int)
    tone = rng.uniform(-1, 1, (64, 97))[np.clip(n + 2, 0, 63), np.mod(k, 97)]
    base = np.array([238.0, 231.0, 222.0])
    shade = 1 + 0.045 * tone - np.where(t < 0.24, 0.13, 0.0)
    weather = noise(X.shape[1], X.shape[0], (30, 14), 8)
    rgb = base * (shade + 0.035 * weather)[..., None]
    # The stovepipe's shadow, up the roof and to the right.
    dx, dy = X - PIPE[0], Y - PIPE_UP
    along = (dx * 0.80 + dy * 0.60)
    off = abs(-dx * 0.60 + dy * 0.80)
    shadow = (off < 0.11) & (along > 0) & (along < 1.0)
    rgb[shadow] *= 0.70
    return rgb


PIPE = (-4.16, -0.94)                           # the stovepipe, on the roof (x, z)
PIPE_UP = (0.15 + 0.94) * math.hypot(1, PITCHED)
OVER_EAVE, OVER_GABLE, ROOF_THICK = 0.17, 0.13, 0.115


def build_house(A, M, O, G, P, B):
    wall_at = lambda x, y: house(x, y, 0)
    end_at = lambda z, y: house(0, y, -z)
    meshes = []

    # The long wall: two tiles, each its half.
    side_light = lambda y: mix((214, 206, 206), (255, 250, 244), min(1, y / 1.4))
    halves = []
    for n, (x0, x1) in enumerate(((-L, -L / 2), (-L / 2, 0.0))):
        box = (x0, x1, EAVES, 0.0)
        tex = texture(f"long_wall_{n}", bake(long_wall, box, (64, 64)), dither=0.25)
        tile = Tile(tex, box)
        mesh = Mesh(f"long_wall_{n}", tex)
        v = lambda x, y: (wall_at(x, y), side_light(y), tile.uv(x, y))
        mesh.quad(v(x0, 0), v(x1, 0), v(x1, EAVES), v(x0, EAVES))
        halves.append(mesh)
    meshes += halves

    # The gable, in shade: up to the eaves, and above them.
    end_light = lambda y: mix((158, 150, 164), (196, 186, 198), min(1, y / 2.5))
    box = (0.0, W, EAVES, 0.0)
    tex = texture("gable_low", bake(gable_wall, box, (64, 64)), dither=0.25)
    tile = Tile(tex, box)
    low = Mesh("gable_low", tex)
    v = lambda z, y: (end_at(z, y), end_light(y), tile.uv(z, y))
    low.tri(v(0, 0), v(W / 2, 0), v(0, EAVES))
    low.tri(v(W / 2, 0), v(W, EAVES), v(0, EAVES))
    low.tri(v(W / 2, 0), v(W - POST, 0), v(W, EAVES))
    low.tri(v(W - POST, 0), v(W, 0), v(W, EAVES))
    box = (0.0, W, RIDGE, EAVES)
    tex = texture("gable_high", bake(gable_wall, box, (64, 32)), dither=0.25)
    high_tile = Tile(tex, box)
    high = Mesh("gable_high", tex)
    v = lambda z, y: (end_at(z, y), end_light(y), high_tile.uv(z, y))
    high.tri(v(0, EAVES), v(W, EAVES), v(W / 2, RIDGE))
    meshes += [low, high]

    # What isn't textured: under the sill, the roof's edges, the stovepipe.
    trim = Mesh("house_trim")
    dark = lambda p, k=1.0: (p, tuple(np.array([44.0, 38.0, 34.0]) * k), None)
    trim.quad(dark(A), dark(M), dark(wall_at(-L / 2, 0), .7), dark(wall_at(-L, 0), .7))
    trim.quad(dark(M), dark(O), dark(wall_at(0, 0), .7), dark(wall_at(-L / 2, 0), .7))
    trim.quad(dark(O), dark(G), dark(end_at(W / 2, 0), .6), dark(end_at(0, 0), .6))
    trim.quad(dark(G), dark(P), dark(end_at(W - POST, 0), .6), dark(end_at(W / 2, 0), .6))
    trim.quad(dark(P, 2.4), dark(B, 2.4), dark(end_at(W, 0), 1.7), dark(end_at(W - POST, 0), 1.7))

    # The roof's near slope: its top, lifted by its thickness.
    under = lambda x, z: house(x, EAVES - PITCHED * z if z > -W / 2 else EAVES + PITCHED * (W + z), z)
    up = np.array([0, ROOF_THICK, 0])
    x0, x1, z0 = -L - OVER_GABLE, OVER_GABLE, OVER_EAVE
    slope = math.hypot(1, PITCHED)
    height = (W / 2 + z0) * slope
    roof_xm = -L / 2
    # The stovepipe comes through it: a hole its own shape.
    ring = [(PIPE[0] + 0.115 * math.cos(a), PIPE[1] + 0.115 * math.sin(a)) for a in np.radians([210, 150, 90, 30, 330, 270])]
    outer = [(x0, z0), (roof_xm, z0), (x1, z0), (x1, -W / 2), (roof_xm, -W / 2), (x0, -W / 2)]
    pts = outer + ring
    segs = [(k, (k + 1) % 6) for k in range(6)] + [(1, 4)] + [(6 + k, 6 + (k + 1) % 6) for k in range(6)]
    roof_tris = triangulate([(x, -z) for x, z in pts], segs, 1.0)
    for n, (a, b) in enumerate(((x0, roof_xm), (roof_xm, x1))):
        box = (a, b, height, 0.0)
        tex = texture(f"roof_{n}", bake(shingles, box, (64, 32)), dither=0.6)
        tile = Tile(tex, box)
        mesh = Mesh(f"roof_{n}", tex)
        for t in roof_tris:
            cx = sum(pts[k][0] for k in t) / 3
            cz = sum(pts[k][1] for k in t) / 3
            if not a < cx < b or inside(ring, cx, cz):
                continue
            mesh.tri(*[(under(*pts[k]) + up, mix((255, 252, 246), (246, 246, 250), -pts[k][1] / (W / 2)),
                        tile.uv(pts[k][0], (z0 - pts[k][1]) * slope)) for k in t])
        meshes.append(mesh)

    # Its edges: white along the eaves and up the near side of the gable;
    # past the ridge, the edge in shade and the dark underside.
    eave = lambda x, top: (under(x, z0) + (up if top else 0), (226, 224, 224) if top else (176, 174, 180), None)
    trim.quad(eave(x0, 0), eave(roof_xm, 0), eave(roof_xm, 1), eave(x0, 1))
    trim.quad(eave(roof_xm, 0), eave(x1, 0), eave(x1, 1), eave(roof_xm, 1))
    barge = lambda z, top, c: (under(x1, z) + (up if top else 0), c, None)
    near_c, far_c = (212, 208, 212), (164, 160, 170)
    trim.quad(barge(z0, 0, near_c), barge(-W / 2, 0, near_c), barge(-W / 2, 1, near_c), barge(z0, 1, near_c))
    far_z = -W - OVER_EAVE
    trim.quad(barge(-W / 2, 0, far_c), barge(far_z, 0, far_c), barge(far_z, 1, far_c), barge(-W / 2, 1, far_c))
    soffit = (38, 26, 30)
    trim.quad((under(x1, -W / 2), soffit, None), (under(0, -W / 2), soffit, None),
              (under(0, -W), soffit, None), (under(x1, far_z), soffit, None))

    # The stovepipe.
    tall = 1.42
    faces = [((226, 226, 228), ring[2], ring[3]), ((178, 180, 188), ring[3], ring[4]), ((96, 98, 110), ring[4], ring[5]),
             ((236, 236, 236), ring[1], ring[2])]
    base = lambda p: under(*p) + up
    y_top = base(PIPE)[1] + tall
    for colour, p, r in faces:
        a, b = base(p), base(r)
        n = np.cross(b - a, [0, 1, 0])
        if n @ (CAMERA - a) <= 0:
            continue
        lift = lambda q, y: np.array([q[0], y, q[2]])
        cap = tuple(np.array(colour) * 0.42)
        yc = y_top - 0.20
        trim.quad((a, tuple(np.array(colour) * 0.8), None), (b, tuple(np.array(colour) * 0.8), None), (lift(b, yc), colour, None), (lift(a, yc), colour, None))
        trim.quad((lift(a, yc), cap, None), (lift(b, yc), cap, None), (lift(b, y_top), cap, None), (lift(a, y_top), cap, None))
    meshes.append(trim)
    return meshes


# ---------------------------------------------------------------------------
# The shed by the water


def build_shed(left, near, right, foot):
    up = lambda p, h: p + np.array([0, h, 0])
    tall = near[1] and (screen(near)[1] - from_photo(175, 286)[1]) / FOCAL * screen(near)[2]
    long_m, wide_m = np.linalg.norm(near - left), np.linalg.norm(right - near)
    gable = tall * 0.42                         # how far the ridge is above the eaves
    BROWN = np.array([104.0, 66.0, 64.0])

    def side(X, Y):
        t = (Y / (tall / 7)) % 1
        rgb = BROWN * np.where(t > 0.78, 0.72, 1.0 + 0.05 * noise(X.shape[1], X.shape[0], (20, 4), 3))[..., None]
        rgb[X > long_m * 0.965] = (158, 148, 144)
        rgb[rect(X, Y, long_m * .16, long_m * .28, tall * .5, tall * .8)] = (58, 42, 44)
        return rgb * (1 - 0.35 * smoothstep(tall * .84, tall * .95, Y))[..., None]

    def end(X, Y):
        rgb = np.broadcast_to(BROWN * 0.92, X.shape + (3,)).copy()
        t = (Y / (tall / 7)) % 1
        rgb *= np.where(t > 0.78, 0.76, 1.0)[..., None]
        d0, d1 = wide_m * .26, wide_m * .54
        door = rect(X, Y, d0, d1, 0, tall * 1.0)
        rgb[door] = BROWN * 0.78
        rgb[door & ((X < d0 + wide_m * .05) | (X > d1 - wide_m * .05) | (Y > tall * .93))] = (150, 138, 136)
        rgb[rect(X, Y, wide_m * .36, wide_m * .45, tall * .62, tall * .80)] = (216, 212, 208)
        rgb[(X < wide_m * .04) | (X > wide_m * .965)] = (150, 140, 138)
        return rgb

    def roof(X, Y):                             # X along, Y up the slope, 0 to 1
        rgb = np.broadcast_to(np.array([156.0, 146.0, 142.0]), X.shape + (3,)).copy()
        rgb *= (1 + 0.05 * noise(X.shape[1], X.shape[0], (24, 8), 9))[..., None]
        rgb[Y < 0.10] = (196, 188, 184)
        for x0, x1, y0, y1 in ((0.02, 0.42, 0.18, 0.40), (0.04, 0.30, 0.80, 1.1)):     # the pale patches
            rgb[rect(X, Y, x0, x1, y0, y1)] = (244, 240, 234)
        return rgb

    def under(X, Y):                            # the dark, and its posts
        rgb = np.broadcast_to(np.array([34.0, 28.0, 28.0]), X.shape + (3,)).copy()
        rgb[(X * 5) % 1 < 0.26] = (112, 98, 88)
        return rgb

    atlas = np.zeros((64, 64, 3))
    cells = {"side": (0, 0, 36, 32), "end": (36, 0, 28, 44), "roof": (0, 44, 64, 20), "under": (0, 34, 36, 9)}
    boxes = {"side": (0, long_m, tall, 0), "end": (0, wide_m, tall + gable, 0), "roof": (0, 1, 1, 0), "under": (0, 1, 1, 0)}
    for name, paint in (("side", side), ("end", end), ("roof", roof), ("under", under)):
        x, y, w, h = cells[name]
        atlas[y:y + h, x:x + w] = bake(paint, boxes[name], (w, h))
    atlas[32:34, :36], atlas[43, :36] = atlas[31, :36], atlas[42, :36]
    tex = texture("shed", atlas, dither=0.3)
    tile = {k: Tile(tex, boxes[k], cells[k]) for k in cells}
    m = Mesh("shed", tex)

    apex = up((near + right) / 2, tall + gable)
    back = apex + (left - near)
    s = lambda p, x, y, c: (p, c, tile["side"].uv(x, y))
    c_side, c_end, c_roof = (246, 240, 238), (196, 188, 198), (255, 250, 246)
    m.quad(s(left, 0, 0, c_side), s(near, long_m, 0, c_side), s(up(near, tall), long_m, tall, c_side), s(up(left, tall), 0, tall, c_side))
    e = lambda p, x, y: (p, c_end, tile["end"].uv(x, y))
    m.quad(e(near, 0, 0), e(right, wide_m, 0), e(up(right, tall), wide_m, tall), e(up(near, tall), 0, tall))
    m.tri(e(up(near, tall), 0, tall), e(up(right, tall), wide_m, tall), e(apex, wide_m / 2, tall + gable))
    r = lambda p, x, y: (p, c_roof, tile["roof"].uv(x, y))
    m.quad(r(up(left, tall), 0, 0), r(up(near, tall), 1, 0), r(apex, 1, 1), r(back, 0, 1))
    # The dark under it, where it stands on its posts.
    d = lambda p, x, y: (p, grey(230 - 80 * y), tile["under"].uv(x, y))
    m.quad(d(foot[0], 0, 0), d(foot[1], 1, 0), d(near, 1, 1), d(left, 0, 1))
    m.quad(d(foot[1], 0, 0), d(foot[2], .8, 0), d(right, .8, 1), d(near, 0, 1))
    return m


# ---------------------------------------------------------------------------
# The pole and its braces


def build_pole(foot, brace_l, brace_r):
    m = Mesh("pole")
    top_row = 63.5                              # behind the title's last letters
    height = (screen(foot[1])[1] - top_row) / FOCAL * screen(foot[1])[2]
    left, front, right = foot
    y_top = front[1] + height
    sky = lambda p: np.array([p[0], y_top, p[2]])
    lit_c, dark_c = (58, 68, 88), (20, 25, 38)
    c = lambda p, rgb, k=1.0: (p, tuple(np.array(rgb, float) * k), None)
    m.quad(c(left, lit_c, .55), c(front, lit_c, .55), c(sky(front), lit_c), c(sky(left), lit_c))
    m.quad(c(front, dark_c, .8), c(right, dark_c, .8), c(sky(right), dark_c), c(sky(front), dark_c))

    def brace(foot, top, light, dark):
        for (a, b), (p, q), rgb in (((foot[0], foot[1]), (top[0], top[1]), light), ((foot[1], foot[2]), (top[1], top[2]), dark)):
            m.quad(c(a, rgb, .75), c(b, rgb, .75), c(q, rgb), c(p, rgb))
    # Each comes to the pole's near side, and stops just short of it.
    d = screen(front)[2] - 0.10
    brace(brace_l, [at(235.6, 157.0, d), at(238.0, 156.2, d - .08), at(240.4, 158.6, d)], (120, 112, 100), (44, 42, 46))
    brace(brace_r, [at(242.4, 171.4, d), at(244.6, 167.8, d + .02), at(246.8, 167.0, d + .06)], (38, 38, 46), (104, 98, 92))
    # The pulley the lines run over, on its near side (the camera looks down
    # a little, so the pole's top is nearer than its foot).
    hub = at(237.2, 72.5, d - 0.28)
    k = screen(hub)[2] / FOCAL
    wheel = Mesh("pulley")
    ring = [np.array([math.cos(a) * 3.1 * k, math.sin(a) * 4.3 * k, 0]) for a in np.radians(range(0, 360, 60))]
    rim = [(26, 26, 32), (26, 26, 32), (52, 54, 62), (52, 54, 62), (26, 26, 32), (26, 26, 32)]
    for n in (1, 2, 3, 4):
        wheel.tri(*[c(ring[i], rim[i]) for i in (0, n, n + 1)])
    # It would turn about its X axis, as what moves here does: its axle, straight at us.
    axle = np.array([[0, 0, 1], [0, 1, 0], [-1, 0, 0]], float).T
    wheel.vertices = [(tuple(axle.T @ np.array(p)), rgb, uv) for p, rgb, uv in wheel.vertices]
    return m, Node("pulley", [wheel], hub, axle)


# ---------------------------------------------------------------------------
# The boulder, by the pole


def slab_corners(tile_col):
    """The flat rock at the lower right: its foot, all round (the first six
    behind it, out of sight), and the edge of its top. One corner of the
    foot, front and back, is on the edge between two of the meadow's tiles."""
    ring = [(204.0, 223.0, 12.75), (224.0, 214.0, 13.2), (tile_col, 209.5, 13.6), (290.0, 211.5, 13.5), (315.0, 215.0, 13.2), (334.0, 224.0, 12.3),
            (338.0, 234.0, 11.6), (322.0, 245.0, 10.8), (tile_col, 247.5, 10.5), (226.0, 243.5, 10.8), (207.0, 233.0, 11.7)]
    top = [(212.0, 219.5, 12.55), (230.0, 210.0, 12.8), (251.0, 204.8, 13.0), (272.0, 204.0, 13.1), (296.0, 208.0, 13.0), (318.0, 215.0, 12.6),
           (318.0, 230.0, 11.5), (287.0, 236.5, 11.0), (254.0, 236.0, 11.0), (228.0, 230.0, 11.4)]
    return [at(*v) for v in ring], [at(*v) for v in top]


def build_slab(photo, ring, top):
    """The flat rock, in the still's own rock."""
    box = (203.0, 339.0, 202.0, 249.0)

    def rock(C, R):
        # The still shows it as far as column 306; past that, more of its left.
        x, y = to_photo(C, R - 1.0)

        def there(x, y):
            x = np.maximum(x, 334 + 0.3 * abs(y - 405))
            y = np.clip(y, 381 + 0.0010 * (x - 410) ** 2, 432)
            return np.stack([ndimage.map_coordinates(photo[..., k], [y + PAD, x + PAD], order=1) for k in range(3)], -1)
        t = smoothstep(436, 456, x)[..., None]
        rgb = there(np.minimum(x, 458), y) * (1 - t) + there(x - 88, y + 5) * t
        lum = (rgb @ np.array([0.30, 0.59, 0.11]))[..., None]
        rgb = lum + (rgb - lum) * 0.7
        return np.clip(255 * (rgb / 255) ** 0.95 * 1.50, 0, 255)
    tex = texture("flat_rock", bake(rock, box, (64, 32), 4), dither=0.7)
    tile = Tile(tex, box)
    m = Mesh("flat_rock", tex)

    def corner(p, k):
        c, r, _ = screen(p)
        return (p, tuple(np.array([255.0, 252.0, 248.0]) * k), tile.uv(c, r))
    lit_top = lambda p: corner(p, 1.0)
    face = lambda p: corner(p, 0.90)
    foot = lambda p: corner(p, 0.66)
    middle = at(262.0, 218.0, 11.9)
    n = len(top)
    for k in range(n):
        m.tri(lit_top(top[k]), lit_top(top[(k + 1) % n]), lit_top(middle))
    # Its sides: the near ones in shade, the far ones not there (unseen).
    m.quad(foot(ring[0]), foot(ring[10]), face(top[9]), face(top[0]))
    m.quad(foot(ring[10]), foot(ring[9]), face(top[8]), face(top[9]))
    m.quad(foot(ring[9]), foot(ring[8]), face(top[7]), face(top[8]))
    m.quad(foot(ring[8]), foot(ring[7]), face(top[6]), face(top[7]))
    m.quad(foot(ring[7]), foot(ring[6]), face(top[5]), face(top[6]))
    m.tri(foot(ring[6]), foot(ring[5]), face(top[5]))
    m.tri(foot(ring[0]), face(top[0]), foot(ring[1]))
    m.tri(foot(ring[1]), face(top[0]), face(top[1]))
    return m


def build_boulder(front):
    """A slab of rock on its edge. Its foot is the ground's own vertices."""
    def grain(X, Y):
        w, h = X.shape[1], X.shape[0]
        n = 0.55 * noise(w, h, (14, 12), 61, True) + 0.55 * noise(w, h, (6, 5), 62, True) + 0.30 * noise(w, h, (3, 3), 63, True)
        warm = noise(w, h, (18, 10), 64, True)[..., None]
        return np.clip(206 + 44 * n, 80, 255)[..., None] * (1 + warm * np.array([0.05, 0.0, -0.06]))
    tex = texture("rock", bake(grain, (0, 1, 0, 1), (32, 32), 4), repeat=(True, True), dither=0.6)
    m = Mesh("boulder", tex)
    # Its skyline, left to right, and the edge where its top turns to its face.
    sky = [at(*v) for v in ((247.0, 190.0, 17.6), (250.0, 178.5, 17.7), (256.5, 166.5, 17.8), (264.0, 160.5, 17.9),
                            (272.0, 162.5, 17.9), (285.0, 173.5, 17.8), (298.0, 184.5, 17.6), (304.6, 191.5, 17.3))]
    brow = [at(*v) for v in ((257.0, 181.0, 17.0), (266.5, 170.0, 17.1), (280.0, 178.5, 16.9), (294.0, 189.0, 16.8))]
    BASE = (108, 100, 96)
    centre = at(276, 190, 18.6)

    def corner(p, n):
        c, r, _ = screen(p)
        n = n * 0.75 + 0.25 * (p - centre) / np.linalg.norm(p - centre)
        foot = smoothstep(188, 204, np.array(r))
        return (p, tuple(np.array(lit(BASE, n / np.linalg.norm(n), 0.40, 0.95)) * (1 - 0.35 * float(foot))), ((c - 244) / 40, (r - 156) / 40))

    def face(*ps):
        n = normal_of(*ps[:3])
        for k in range(1, len(ps) - 1):
            m.tri(corner(ps[0], n), corner(ps[k], n), corner(ps[k + 1], n))
    f = front
    face(f[0], brow[0], sky[1], sky[0])
    face(sky[1], brow[0], sky[2])
    face(brow[0], brow[1], sky[2])
    face(sky[2], brow[1], sky[3])
    face(brow[1], sky[4], sky[3])
    face(brow[1], brow[2], sky[4])
    face(brow[2], sky[5], sky[4])
    face(brow[2], brow[3], sky[5])
    face(brow[3], sky[6], sky[5])
    face(brow[3], sky[7], sky[6])
    face(f[0], f[1], brow[0])
    face(f[1], brow[1], brow[0])
    face(f[1], f[2], brow[1])
    face(f[2], brow[2], brow[1])
    face(f[2], f[3], brow[2])
    face(f[3], brow[3], brow[2])
    face(f[3], f[4], brow[3])
    face(f[4], f[5], sky[7], brow[3])
    return m


# ---------------------------------------------------------------------------
# Grass that stands up from the ground


def tuft_texture():
    """Cut out of one tile: two tufts, side by side, and under them two
    strips of short grass, for where the meadow meets something."""
    over = 8
    im = Image.new("RGBA", (64 * over, 64 * over), (0, 0, 0, 0))
    pen = ImageDraw.Draw(im)
    rng = np.random.default_rng(77)
    colours = [(122, 116, 52), (152, 138, 72), (92, 102, 40), (180, 162, 94), (78, 90, 36), (108, 120, 46)]

    def blade(x, foot, tall, lean, wide, box):
        c = colours[rng.integers(len(colours))]
        x0, x1 = box
        tip = (np.clip(x + lean, x0, x1), foot - tall)
        bend = (np.clip(x + lean * 0.35, x0, x1), foot - tall * 0.55)
        pts = ((x - wide, foot), (bend[0] - wide * .7, bend[1]), tip, (bend[0] + wide * .7, bend[1]), (x + wide, foot))
        pen.polygon([(a * over, b * over) for a, b in pts], fill=c + (255,))
    for cell in (0, 32):
        n = 34
        for k in range(n):
            t = ((k + 0.5) / n * 7) % 1         # not in order, so they overlap
            middle = 1 - abs(2 * t - 1) ** 1.6
            blade(cell + 2 + 28 * t, 32, (8 + 21 * middle) * rng.uniform(0.62, 1.0), rng.uniform(-3, 4) + (t - 0.4) * 7,
                  rng.uniform(1.3, 2.1), (cell + 1, cell + 31))
    for top in (32, 48):
        pen.rectangle((0, (top + 13) * over, 64 * over, (top + 16) * over - 1), fill=(96, 98, 42, 255))
        for k in range(60):
            x = ((k + 0.5) * 64 / 60 * 7) % 64
            blade(x, top + 16, 5 + 10 * rng.random() ** 1.5, rng.uniform(-1.5, 3.5), rng.uniform(1.2, 1.9), (0, 64))
    a = np.asarray(im).astype(float).reshape(64, over, 64, over, 4)
    alpha = a[..., 3].mean((1, 3)) / 255
    rgb = (a[..., :3] * a[..., 3:]).sum((1, 3)) / np.maximum(a[..., 3:].sum((1, 3)), 1)
    down = np.concatenate([np.linspace(1.15, 0.74, 32), np.linspace(1.15, 0.82, 16), np.linspace(1.15, 0.82, 16)])
    rgb *= down[:, None, None]                  # darker at the root
    tex = texture("grass", rgb, alpha=alpha > 0.45, dither=0.3)
    h = 0.5 / 64
    cells = [(h, 0.5 - h, h, 0.5 - h), (0.5 + h, 1 - h, h, 0.5 - h), (h, 1 - h, 0.5 + h, 0.75 - h), (h, 1 - h, 0.75 + h, 1 - h)]
    return tex, cells


# ---------------------------------------------------------------------------
# The washing


def cloth(origin, axes, width, drop, shape, across, down):
    """A sheet pegged along its top, full of wind: a grid, `across` by
    `down`. shape(u, v) gives, at u along the line and v down the cloth, the
    angle the cloth runs at there: 0 straight out towards us, 90 straight
    down, more back under itself; and how far it slips along the line as it
    goes. Returns the grid, in the line's own axes, and its normals."""
    fine = 6
    grid_p = np.zeros((down + 1, across + 1, 3))
    for i in range(across + 1):
        u = i / across
        y = z = 0.0
        x = u * width
        grid_p[0, i] = (x, 0, 0)
        for j in range(down):
            for k in range(fine):
                v = (j + (k + 0.5) / fine) / down
                a, slide = shape(u, v)
                step = drop / down / fine
                y -= math.sin(a) * step
                z += math.cos(a) * step
                x += slide * step
            grid_p[j + 1, i] = (x, y, z)
    return grid_p, facing_normals(origin, axes, grid_p)


def surface(origin, axes, place, across, down):
    """The same from a function: place(u, v), in the line's axes."""
    grid_p = np.array([[place(i / across, j / down) for i in range(across + 1)] for j in range(down + 1)])
    return grid_p, facing_normals(origin, axes, grid_p)


def facing_normals(origin, axes, grid_p):
    """A grid's normals in the world, on the side that faces the camera."""
    du = np.gradient(grid_p, axis=1)
    dv = np.gradient(grid_p, axis=0)
    n = np.cross(dv, du)
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    world_n = n @ axes.T
    flip = np.sign(np.einsum("ijk,ijk->ij", world_n, CAMERA - (origin + grid_p @ axes.T)))
    return world_n * np.where(flip == 0, 1, flip)[..., None]


def cloth_light(n, v, thin=0.42):
    """White cloth in sun: lit from outside, glowing a little from behind,
    with the grass's light on what faces down."""
    sun = float(n @ SUN)
    k = np.array([0.56, 0.60, 0.70]) * (0.82 + 0.18 * n[1])
    k = k + np.array([0.12, 0.11, 0.05]) * max(0.0, -n[1])
    return k + (0.58 * max(0.0, sun) ** 0.8 + thin * 0.5 * max(0.0, -sun)) * np.array([1.05, 1.0, 0.92])


def add_cloth(m, grid, normals, colour, uv, thin=0.42):
    h, w = grid.shape[:2]
    def corner(j, i):
        u, v = i / (w - 1), j / (h - 1)
        rgb = np.clip(np.asarray(colour(u, v), float) * cloth_light(normals[j, i], v, thin), 0, 255)
        return (grid[j, i], tuple(rgb), uv(u, v) if uv else None)
    for j in range(h - 1):
        for i in range(w - 1):
            a, b, c, d = corner(j + 1, i), corner(j + 1, i + 1), corner(j, i + 1), corner(j, i)
            if (i + j) % 2:
                m.quad(a, b, c, d)
            else:
                m.quad(b, c, d, a)


LINE_LOW = ((-46.0, 71.0, 14.4), (236.0, 77.0, None))
LINE_HIGH = ((-46.0, 60.8, 14.4), (236.0, 69.0, None))


# The washing waves (REQUIREMENTS.md, "Cloth that waves"): a ripple travels
# along each piece, pushing it along its node's Z. Straight at us, that would
# hardly show; so each node leans back this far about the line, and the
# ripple lifts the cloth as it comes: its hem runs up and down on the screen.
WAVE_LEAN = 52.0


def hang(name, meshes, origin, axes, swing, wave):
    """A piece of washing as a node: on the line, its X along it, leaning
    back for its wave. Its meshes come in the line's own axes."""
    lean = Rx(math.radians(-WAVE_LEAN))         # its columns: the leaning axes, in the line's
    for m in meshes:
        m.vertices = [(tuple(lean.T @ np.array(p)), rgb, uv) for p, rgb, uv in m.vertices]
    degrees, seconds, phase = swing
    metres, wave_seconds, length, shade = wave
    return Node(name, meshes, origin, axes @ lean, {"behaviors": [
        {"kind": "wave", "meters": metres, "seconds": wave_seconds, "length": length, "shade": shade},
        {"kind": "swing", "degrees": degrees, "seconds": seconds, "phase": phase}]})


def build_washing(pole_depth):
    d1 = pole_depth - 0.32
    ends = [np.array([at(*a), at(b[0], b[1], d1)]) for a, b in (LINE_LOW, LINE_HIGH)]

    def along(line, t):
        a, b = ends[line]
        p = a + (b - a) * t
        return p - np.array([0, (0.20 if line == 0 else 0.10) * 4 * t * (1 - t), 0])

    # The lines: flat ribbons facing us, two pixels wide, on past the frame.
    wire = Mesh("lines")
    for line, colour in ((0, (74, 78, 92)), (1, (84, 90, 108))):
        for k in range(-2, 6):
            v = []
            for t in (k / 6, (k + 1) / 6):
                p = along(line, t)
                half = 0.95 / FOCAL * screen(p)[2]
                v.append((p + np.array([0, half, 0]), p - np.array([0, half, 0])))
            wire.quad((v[0][1], colour, None), (v[1][1], colour, None), (v[1][0], colour, None), (v[0][0], colour, None))

    def t_at(col):
        lo, hi = -0.4, 1.0
        for _ in range(50):
            t = (lo + hi) / 2
            lo, hi = (t, hi) if screen(along(0, t))[0] < col else (lo, t)
        return lo

    def frame(col0, col1, u0=0.0, u1=1.0):
        """A place on the line, from u0 to u1 of the way between two columns:
        its own axes, X along it."""
        a, b = along(0, t_at(col0)), along(0, t_at(col1))
        x = (b - a) / np.linalg.norm(b - a)
        z = np.cross(x, [0, 1, 0])
        z /= np.linalg.norm(z)
        if z[2] < 0:
            z = -z
        y = np.cross(z, x)
        width = np.linalg.norm(b - a)
        return a + z * 0.045 + x * width * u0, np.column_stack([x, y, z]), width * (u1 - u0)

    rad = math.radians
    nodes = []

    # 1. The striped towels, purple and white, fringed, at the left; and one
    # more past the frame.
    towel_tex = towel_texture()
    for name, place, phase, swing, wave in (
            ("towel_far", (-94, -44), 1.7, (6.0, 2.5, 0.3), (0.13, 1.30, 0.95, 0.34)),
            ("towel_left", (-38, 56, 0.0, 0.52), 0.4, (6.0, 2.3, 0.0), (0.13, 1.25, 1.00, 0.34)),
            ("towel_right", (-38, 56, 0.58, 1.0), 3.0, (7.0, 2.1, 0.4), (0.14, 1.15, 0.90, 0.34))):
        def shape(u, v, phase=phase):
            a = -4 + 100 * v ** 0.75 + 20 * math.sin(2 * math.pi * (0.62 * u + 0.5 * v) + phase) * (0.4 + 0.6 * v)
            return rad(a), 0.10 + 0.34 * v
        origin, axes, width = frame(*place)
        grid, normals = cloth(origin, axes, width, 1.30, shape, 10, 6)
        m = Mesh(name, towel_tex)
        add_cloth(m, grid, normals, lambda u, v: grey(255), lambda u, v: ((0.5 + 63 * u) / 64, (0.5 + 31 * v) / 32), 0.6)
        nodes.append(hang(name, [m], origin, axes, swing, wave))

    # 2. The small pale yellow cloth, and the dark one by it: they hang
    # straighter than the rest, so neither blows into its neighbour.
    for name, part, drop, shape, across, colours, thin, swing, wave in (
            ("cloth_yellow", (0.0, 0.58), 0.60, lambda u, v: (rad(-14 + 112 * v + 24 * math.sin(2 * math.pi * u + 0.8)), 0.20), 6,
             ((255, 238, 196), (240, 210, 146)), 0.7, (10.0, 1.7, 0.0), (0.10, 0.85, 0.52, 0.28)),
            ("cloth_dark", (0.66, 0.97), 0.60, lambda u, v: (rad(10 + 120 * v + 30 * math.sin(2 * math.pi * u + 2.2)), 0.08), 5,
             ((120, 134, 160), (78, 90, 116)), 0.3, (12.0, 1.5, 0.35), (0.10, 0.75, 0.50, 0.30))):
        origin, axes, width = frame(60, 88, *part)
        grid, normals = cloth(origin, axes, width, drop, shape, across, 4)
        m = Mesh(name)
        add_cloth(m, grid, normals, lambda u, v: mix(*colours, v), None, thin)
        nodes.append(hang(name, [m], origin, axes, swing, wave))

    # 3. The big white sheet, bellied out, its loose corner flying.
    sheet = Mesh("sheet", sheet_texture())
    origin, axes, width = frame(89, 163)

    # Drawn by its hem and its belly rather than by its fall: it streams
    # along the line, humped where the wind is under it.
    def place(u, v):
        hem = 1.06 + 0.17 * math.sin(2 * math.pi * (0.95 * u + 0.02)) - 0.34 * u + 0.07 * math.sin(2 * math.pi * 2.3 * u + 2.0)
        pegs = -0.05 * abs(math.sin(3 * math.pi * u)) * (1 - v) ** 2        # it sags a little between its pegs
        crest = 0.16 * math.sin(math.pi * min(1, 1.1 * u))
        y = crest * math.sin(math.pi * v) * (1 - v) * 2 - hem * v ** 1.25 + pegs
        belly = 0.33 + 0.42 * math.sin(math.pi * (0.10 + 0.78 * u))
        folds = 0.13 * math.sin(2 * math.pi * (2.05 * u - 0.55 * v) + 0.5) * v ** 0.8
        z = belly * math.sin(math.pi * 0.80 * v) + folds
        x = u * width + (0.12 + 0.26 * u) * v ** 1.1
        return x, y, z
    grid, normals = surface(origin, axes, place, 16, 8)
    add_cloth(sheet, grid, normals, lambda u, v: (255, 253, 250), lambda u, v: (2 * u, 2 * v), 0.5)
    nodes.append(hang("sheet", [sheet], origin, axes, (5.0, 3.1, 0.0), (0.17, 1.60, 1.25, 0.26)))
    return wire, nodes


def towel_texture():
    """A Turkish towel: purple, white at the top where the sun's on it, thin
    white stripes near the foot, and a fringe, cut out."""
    over = 4
    X, Y = np.meshgrid((np.arange(64 * over) + .5) / over, (np.arange(32 * over) + .5) / over)
    rgb = np.broadcast_to(np.array([82.0, 64.0, 108.0]), X.shape + (3,)).copy()
    rgb[Y < 9.0] = (242, 234, 242)
    rgb[(Y > 6.6) & (Y < 7.8)] = (124, 104, 150)
    for y, t in ((16.0, 1.5), (19.4, 1.5), (22.8, 1.3)):
        rgb[abs(Y - y) < t / 2] = (226, 214, 230)
    fringe = Y > 27.4
    rgb[fringe] = (204, 190, 212)
    small = rgb.reshape(32, over, 64, over, 3).mean((1, 3))
    alpha = np.ones((32, 64), bool)
    rng = np.random.default_rng(4)
    for x in range(0, 64, 4):                   # strands two or three texels wide
        n = rng.integers(2, 5)
        gap = 4 - rng.integers(2, 4)
        alpha[32 - n:, x:x + gap] = False
        alpha[31, x:x + 4] = alpha[31, x:x + 4] & (rng.random() > 0.35)
    return texture("towels", small, alpha=alpha, dither=0.2)


def sheet_texture():
    """The sheet's weave: soft bands along it, that show how it bellies."""
    X, Y = np.meshgrid(np.arange(32) + .5, np.arange(32) + .5)
    band = np.sin(2 * math.pi * Y / 8)
    v = 246 + 9 * band
    rgb = np.stack([v, v, np.minimum(255, v + 2)], -1)
    return texture("sheet", np.clip(rgb, 0, 255), repeat=(True, True), colours=8, dither=0)


# ---------------------------------------------------------------------------
# The sea, which slides along by one of its texture's repeats

SEA_REPEAT = 12.0
SEA_CELLS = 8
SET_COLS = (-66.0, 386.0)                       # how far the sea, the far shore and the sky go, by where they show
SHORE_Z = at(160, 120, SHORE_DEPTH)[2]


def build_sea():
    w, h = 64, 32
    base = np.zeros((h, w, 3))
    n1 = noise(w, h, (5.0, 0.7), 31, wrap=True)
    n2 = noise(w, h, (2.2, 0.5), 32, wrap=True)
    t = np.clip(0.5 + 0.34 * n1 + 0.22 * n2, 0, 1)[..., None]
    base = np.array([112.0, 142.0, 172.0]) * (1 - t) + np.array([186.0, 212.0, 230.0]) * t
    rng = np.random.default_rng(12)             # whitecaps: it's blowing
    for _ in range(9):
        x, y, n = rng.integers(w), rng.integers(h), rng.integers(2, 5)
        for k in range(n):
            base[y, (x + k) % w] = (250, 252, 252)
    tex = texture("sea", base, repeat=(True, True), dither=0.4)
    m = Mesh("sea", tex)
    # By where each strip shows: (row, colour). Across, each is cut into
    # cells about as wide on the screen near as far: wide triangles close to
    # the camera would reach past the cart's guard band, where their texture
    # and shading slide.
    strips = [(None, (84, 122, 160)), (127.0, (70, 112, 156)), (134.0, (74, 118, 160)), (146.0, (84, 130, 168)), (176.0, (92, 138, 172))]
    rows_of = []
    for row, colour in strips:
        z = SHORE_Z if row is None else on_level(160, row, SEA_LEVEL)[2]
        r = screen((CAMERA[0], SEA_LEVEL, z))[1] if row is None else row
        depth = CAMERA[2] - z
        # From past the frame's left, and a whole slide further, to past its right.
        x0 = CAMERA[0] + (SET_COLS[0] - 160) / FOCAL * depth - SEA_REPEAT
        x1 = CAMERA[0] + (SET_COLS[1] - 160) / FOCAL * depth
        # v: a texel to a row of the screen, near enough.
        rows_of.append((np.linspace(x0, x1, SEA_CELLS + 1), z, r / 26.0 - 5, colour))
    for (xa, za, va, ca), (xb, zb, vb, cb) in zip(rows_of, rows_of[1:]):
        c = lambda x, z, v, rgb: (np.array([x, 0.0, z]), rgb, (x / SEA_REPEAT, v))
        for k in range(SEA_CELLS):
            m.quad(c(xb[k], zb, vb, cb), c(xb[k + 1], zb, vb, cb), c(xa[k + 1], za, va, ca), c(xa[k], za, va, ca))
    return Node("sea", [m], (0, SEA_LEVEL, 0), None, {"behaviors": [{"kind": "slide", "meters": SEA_REPEAT, "seconds": 22.0}]})


# ---------------------------------------------------------------------------
# The far shore, and the sky

BACK_COLS = np.linspace(*SET_COLS, 5).tolist()
SKY_ROWS = [-46.0, 8.0, 62.0, 118.0]            # down to behind the far shore's skyline


def build_backdrop(still):
    p = pad(still)

    # Both are background: drawn first, the sky and then the shore over it,
    # without the depth buffer.
    # The far shore: the still's own, left of the house; past that, more of
    # the same, mirrored.
    def far_land(C, R):
        x, y = to_photo(C, R)
        x = np.where(x > 226, 452 - x, x)
        x = np.where(x < 4, 8 - x, x)
        rgb = np.stack([ndimage.map_coordinates(p[..., k], [y + PAD, x + PAD], order=1, mode="nearest") for k in range(3)], -1)
        rgb = grade(rgb, 1.42, 0.90, 1.2, (1.0, 1.05, 0.84))
        return rgb
    skyline = [(-84, 235), (-52, 234.2), (-34, 233), (-14, 232.5), (20, 231.6), (60, 230.4), (103, 230.8), (122, 233.4), (159.2, 235), (205, 236.4), (240, 238),
               (300, 237), (354.5, 239), (420, 240), (462, 240.5), (505, 239.0), (549.6, 237), (580, 236), (600, 236.8)]
    tops = []
    for x, y in skyline:
        c, r = from_photo(x, y)
        tops.append((c, r))
    tops[0], tops[-1] = (BACK_COLS[0], tops[0][1]), (BACK_COLS[-1], tops[-1][1])
    for edge in BACK_COLS[1:-1]:                # a vertex at each tile's edge
        k = min(range(len(tops)), key=lambda k: abs(tops[k][0] - edge))
        tops[k] = (edge, tops[k][1])

    def on_plane(c, r, z):
        ray = at(c, r, 1.0) - CAMERA
        return CAMERA + ray * (z - CAMERA[2]) / ray[2]
    # Its foot is a little below the sea's far edge, which is drawn over it.
    foot_row = screen((CAMERA[0], SEA_LEVEL, SHORE_Z))[1] + 2.0
    boxes = [(a, b, foot_row - 22.0, foot_row) for a, b in zip(BACK_COLS, BACK_COLS[1:])]
    tex = texture("far_shore", np.vstack([bake(far_land, box, (64, 16), 4) for box in boxes]), dither=0.5)
    shore = Mesh("far_shore", tex)
    for n, box in enumerate(boxes):
        tile = Tile(tex, box, (0, 16 * n, 64, 16))
        v = lambda c, r: (on_plane(c, r, SHORE_Z), (255, 255, 255), tile.uv(c, r))
        here = [t for t in tops if box[0] - 1e-6 <= t[0] <= box[1] + 1e-6]
        for (ca, ra), (cb, rb) in zip(here, here[1:]):
            shore.quad(v(ca, foot_row), v(cb, foot_row), v(cb, rb), v(ca, ra))

    # The sky: the still's gradient and its high thin cloud, without what was
    # in front of it.
    ys, xs = np.mgrid[0:480, 0:480]
    clear = (ys < 140) & ~((xs > 366) & (xs < 402) & (ys > 112))
    for x0, x1, y0, y1 in ((125, 215, 212, 228), (225, 366, 140, 160), (402, 480, 140, 178), (60, 110, 222, 229)):
        clear |= (xs >= x0) & (xs < x1) & (ys >= y0) & (ys < y1)

    def terms(x, y):
        x, y = x / 480, y / 240
        return np.stack([np.ones_like(x), x, y, x * y, y * y], -1)
    basis = terms(xs[clear].astype(float), ys[clear].astype(float))
    fit = np.linalg.lstsq(basis, still[clear], rcond=None)[0]
    smooth = terms(xs.astype(float), ys.astype(float)) @ fit
    detail = still - smooth
    detail[:, 366:402] = detail[:, 330:366][:, ::-1]        # the pole
    fade = 1 - smoothstep(118, 146, ys.astype(float))
    detail = ndimage.gaussian_filter(detail * fade[..., None], (1.6, 2.4, 0))
    detail = np.pad(detail, ((PAD, PAD), (PAD, PAD), (0, 0)), mode="reflect")
    streak = noise(900, 500, (52, 3.0), 41) + 0.6 * noise(900, 500, (22, 1.6), 42)

    def sky_paint(C, R):
        x, y = to_photo(C, R)
        g = terms(np.clip(x, -20, 500), np.clip(y, 40, 236)) @ fit
        d = np.stack([ndimage.map_coordinates(detail[..., k], [y + PAD, x + PAD], order=1, mode="nearest") for k in range(3)], -1)
        d = d * (1 - smoothstep(425, 480, x))[..., None]        # past the still's edge, painted cloud only
        # Cirrus, slanting up to the right as his does.
        slant = ndimage.map_coordinates(streak, [y + 0.20 * x + 100, x + 200], order=1, mode="nearest")
        s = smoothstep(0.15, 1.2, slant) * (0.35 + 0.65 * smoothstep(60, 200, y)) * (1 - 0.6 * smoothstep(210, 236, y))
        rgb = grade(g + d * 0.9, 1.04, 1.0, 1.18)
        rgb[..., 2] = np.minimum(rgb[..., 2], 238)              # paler low down, but never warm
        rgb[..., 1] = np.minimum(rgb[..., 1], rgb[..., 2] - 9)
        rgb[..., 0] = np.minimum(rgb[..., 0], rgb[..., 1] - 9)
        return rgb * (1 - 0.34 * s[..., None]) + np.array([236.0, 240.0, 246.0]) * 0.34 * s[..., None]
    sky = []
    z = at(160, 120, SHORE_DEPTH + 8)[2]
    for r0, r1 in zip(SKY_ROWS, SKY_ROWS[1:]):
        for c0, c1 in zip(BACK_COLS, BACK_COLS[1:]):
            tex = texture16(f"sky_{len(sky)}", bake(sky_paint, (c0, c1, r0, r1), (64, 32), 4))
            tile = Tile(tex, (c0, c1, r0, r1))
            m = Mesh(f"sky_{len(sky)}", tex)
            v = lambda c, r: (on_plane(c, r, z), (255, 255, 255), tile.uv(c, r))
            m.quad(v(c0, r1), v(c1, r1), v(c1, r0), v(c0, r0))
            sky.append(m)
    return [Node("sky", sky, extras={"background": True}), Node("far_shore", [shore], extras={"background": True})]


# ---------------------------------------------------------------------------
# Writing the .glb


def quaternion(m):
    """From a rotation matrix, (x, y, z, w)."""
    w = math.sqrt(max(0, 1 + m[0][0] + m[1][1] + m[2][2])) / 2
    x = math.copysign(math.sqrt(max(0, 1 + m[0][0] - m[1][1] - m[2][2])) / 2, m[2][1] - m[1][2])
    y = math.copysign(math.sqrt(max(0, 1 - m[0][0] + m[1][1] - m[2][2])) / 2, m[0][2] - m[2][0])
    z = math.copysign(math.sqrt(max(0, 1 - m[0][0] - m[1][1] + m[2][2])) / 2, m[1][0] - m[0][1])
    return [x, y, z, w]


def write_glb(nodes, focus, path):
    binary = bytearray()
    views, accessors, meshes, materials, out_nodes = [], [], [], [], []

    def view(data, target=None):
        while len(binary) % 4:
            binary.append(0)
        views.append({"buffer": 0, "byteOffset": len(binary), "byteLength": len(data)} | ({"target": target} if target else {}))
        binary.extend(data)
        return len(views) - 1

    def accessor(values, kind, component, form, target, bounds=False):
        data = np.asarray(values, form)
        a = {"bufferView": view(data.tobytes(), target), "componentType": component, "count": len(data), "type": kind}
        if bounds:
            a["min"], a["max"] = data.min(0).tolist(), data.max(0).tolist()
        accessors.append(a)
        return len(accessors) - 1

    images, textures, samplers, sampler_of = [], [], [], {}
    for t in TEXTURES:
        images.append({"name": t.name, "mimeType": "image/png", "bufferView": view(t.png)})
        if t.repeat not in sampler_of:
            sampler_of[t.repeat] = len(samplers)
            samplers.append({"magFilter": 9729, "minFilter": 9729,
                             "wrapS": 10497 if t.repeat[0] else 33071, "wrapT": 10497 if t.repeat[1] else 33071})
        textures.append({"source": len(images) - 1, "sampler": sampler_of[t.repeat], "name": t.name})

    material_of = {}

    def material(tex):
        if tex not in material_of:
            pbr = {"baseColorFactor": [1, 1, 1, 1], "metallicFactor": 0, "roughnessFactor": 1}
            if tex is not None:
                pbr["baseColorTexture"] = {"index": TEXTURES.index(tex)}
            m = {"name": tex.name if tex else "plain", "pbrMetallicRoughness": pbr, "doubleSided": True,
                 "extensions": {"KHR_materials_unlit": {}}}
            if tex and b"tRNS" in tex.png:
                m |= {"alphaMode": "MASK", "alphaCutoff": 0.5}
            material_of[tex] = len(materials)
            materials.append(m)
        return material_of[tex]

    for node in nodes:
        primitives = []
        for m in node.meshes:
            p, c, uv = zip(*m.vertices)
            attributes = {
                "POSITION": accessor(p, "VEC3", 5126, "<f4", 34962, True),
                "COLOR_0": accessor(srgb_to_linear(np.clip(c, 0, 255)), "VEC3", 5126, "<f4", 34962),
            }
            if m.tex:
                attributes["TEXCOORD_0"] = accessor(uv, "VEC2", 5126, "<f4", 34962)
            primitives.append({"attributes": attributes, "mode": 4, "material": material(m.tex),
                               "indices": accessor(np.ravel(m.triangles), "SCALAR", 5123, "<u2", 34963)})
        meshes.append({"name": node.name, "primitives": primitives})
        n = {"name": node.name, "mesh": len(meshes) - 1}
        if node.extras:
            n["extras"] = node.extras
        if node.origin.any() or not np.array_equal(node.axes, np.eye(3)):
            n["translation"] = node.origin.tolist()
            n["rotation"] = quaternion(node.axes)
        out_nodes.append(n)

    out_nodes.append({"name": "camera", "camera": 0, "translation": CAMERA.tolist(), "rotation": quaternion(VIEW.T)})
    out_nodes.append({"name": "focus", "translation": np.asarray(focus, float).tolist()})
    gltf = {
        "asset": {"version": "2.0", "generator": "house.py"},
        "extensionsUsed": ["KHR_materials_unlit"],
        "scene": 0,
        "scenes": [{"name": "house", "nodes": list(range(len(out_nodes))), "extras": {"background": "#4a4a3c"}}],
        "nodes": out_nodes, "meshes": meshes, "materials": materials,
        "cameras": [{"name": "camera", "type": "perspective", "perspective": {
            "yfov": 2 * math.atan(120 / FOCAL), "aspectRatio": 4 / 3, "znear": 4.0, "zfar": 160.0}}],
        "textures": textures, "images": images, "samplers": samplers,
        "accessors": accessors, "bufferViews": views, "buffers": [{"byteLength": 0}],
    }
    while len(binary) % 4:
        binary.append(0)
    gltf["buffers"][0]["byteLength"] = len(binary)
    text = json.dumps(gltf, separators=(",", ":")).encode()
    text += b" " * (-len(text) % 4)
    with open(path, "wb") as f:
        f.write(struct.pack("<III", 0x46546C67, 2, 12 + 8 + len(text) + 8 + len(binary)))
        f.write(struct.pack("<II", len(text), 0x4E4F534A) + text)
        f.write(struct.pack("<II", len(binary), 0x004E4942) + binary)


def main():
    if len(sys.argv) not in (2, 3):
        sys.exit(__doc__.split("\n\n")[1])
    out = sys.argv[2] if len(sys.argv) == 3 else "house.glb"
    nodes = build(load_still(sys.argv[1]))
    # The camera drifts round a point between the pole and the house, so
    # neither goes far on the screen.
    write_glb(nodes, at(205, 150, 19.5), out)
    triangles = sum(len(m.triangles) for n in nodes for m in n.meshes)
    print(f"house: {out}: {triangles} triangles, {len(TEXTURES)} textures")


if __name__ == "__main__":
    main()
