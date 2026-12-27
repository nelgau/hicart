#!/usr/bin/env python3
"""The hobby horse: writes hobby-horse.glb, a scene for the N64 title screen.

    python3 hobby_horse.py [OUT.glb] [--quick]

A child's painted rocking horse with a rubber horse mask over its head and
plastic flowers in its mouth, by a window. Everything is made here, from
numbers: the textures are painted, the horse is built of closed solids joined
into one (so its parts meet along shared edges and nothing passes through
anything), the light is ray-cast from the window and kept in the vertex
colours, and what the camera can never see is thrown away.

The carpet, the wall and the clock are background (drawn first, without
depth); the window is not, so that the garden can sway behind it. The set
runs on past the frame, for framing.json to move the picture later: REACH
says how far.

Needs: pip install numpy pillow shapely triangle manifold3d embreex
Same numbers in, same file out (the random numbers are seeded)."""

import io
import json
import math
import struct
import sys

import numpy as np
import manifold3d as mf
import triangle as tri_lib
from PIL import Image, ImageDraw, ImageFilter
from shapely.geometry import MultiPolygon, Point, Polygon, box as sbox
from shapely.ops import unary_union
from embreex import rtcore_scene
from embreex.mesh_construction import TriangleMesh

QUICK = "--quick" in sys.argv         # a rougher look for hidden triangles, sooner
OUT = next((a for a in sys.argv[1:] if not a.startswith("--")), "hobby-horse.glb")

# ---------------------------------------------------------------------------
# The numbers most worth changing

CAM_TARGET = np.array([0.045, 0.400, 0.0])
CAM_YAW, CAM_PITCH, CAM_DIST, CAM_YFOV = 20.5, 17.5, 1.955, 40.0
FOCUS = (0.05, 0.30, 0.02)          # what the camera drifts round

HORSE_YAW = 27.5                    # degrees the horse turns from the wall towards us
HORSE_AT = np.array([0.0, 0.0, 0.03])
ROCKER_R = 0.95                     # the rockers' circle; the horse rolls on it
SWING_DEGREES, SWING_SECONDS = 4.0, 2.8

WALL_Z = -0.47
SUN_TO = np.array([-0.16, 1.0, -0.60])      # towards the sun, out of the window


def norm(v):
    v = np.asarray(v, float)
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)


def srgb(*c):
    """sRGB 0-255 (or hex) to linear 0-1."""
    if len(c) == 1 and isinstance(c[0], str):
        h = c[0].lstrip("#")
        c = [int(h[i:i + 2], 16) for i in (0, 2, 4)]
    c = np.asarray(c, float) / 255
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def mix(a, b, t):
    return np.asarray(a, float) * (1 - t) + np.asarray(b, float) * t


def smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


# ---------------------------------------------------------------------------
# Textures. Painted large, brought down to size, kept as palettes of at most
# 16 colours (or as greys, which the vertex colours tint).

SS = 16     # painted this many times larger


def canvas(w, h, colour):
    im = Image.new("RGB", (w * SS, h * SS), colour)
    return im, ImageDraw.Draw(im)


def shrink(im, w, h):
    return im.resize((w, h), Image.BOX)


def paletted(im, colours=16):
    return im.quantize(colours, method=Image.MEDIANCUT, kmeans=3, dither=Image.NONE)


def ellipse(d, cx, cy, rx, ry, angle, fill):
    a = np.linspace(0, 2 * np.pi, 40)
    c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
    x, y = rx * np.cos(a), ry * np.sin(a)
    d.polygon([((cx + u * c - v * s) * SS, (cy + u * s + v * c) * SS) for u, v in zip(x, y)], fill=fill)


def leaf(d, x, y, length, width, angle, fill, edge=None):
    """A brushed leaf from (x, y), pointing along angle (0 is up the board)."""
    t = np.linspace(0, 1, 20)
    half = width * np.sin(np.pi * t ** 0.75) / 2
    a = math.radians(angle)
    ux, uy = math.sin(a), -math.cos(a)
    left = [(x + ux * length * k - uy * h, y + uy * length * k + ux * h) for k, h in zip(t, half)]
    right = [(x + ux * length * k + uy * h, y + uy * length * k - ux * h) for k, h in zip(t, half)]
    d.polygon([(u * SS, v * SS) for u, v in left + right[::-1]], fill=fill)
    if edge:
        side = left if ux >= 0 else right
        d.line([(u * SS, v * SS) for u, v in side[2:-2]], fill=edge, width=int(1.5 * SS))


def value_noise(w, h, cells_x, cells_y, seed):
    """Smooth noise that repeats, 0 to 1."""
    r = np.random.default_rng(seed)
    g = r.random((cells_y, cells_x))
    x, y = np.arange(w) * cells_x / w, np.arange(h) * cells_y / h
    x0, y0 = x.astype(int), y.astype(int)
    fx, fy = (x - x0), (y - y0)
    fx, fy = fx * fx * (3 - 2 * fx), (fy * fy * (3 - 2 * fy))[:, None]
    a = g[y0][:, x0] * (1 - fx) + g[y0][:, (x0 + 1) % cells_x] * fx
    b = g[(y0 + 1) % cells_y][:, x0] * (1 - fx) + g[(y0 + 1) % cells_y][:, (x0 + 1) % cells_x] * fx
    return a * (1 - fy) + b * fy


def grey(a):
    return Image.fromarray(np.clip(np.round(a), 0, 255).astype(np.uint8), "L")


def tex_seat():
    """The seat back: a folk flower on red, in a yellow scalloped border."""
    im, d = canvas(64, 64, (178, 44, 40))
    yellow = (246, 190, 52)
    # The border: scallops on its inner edge.
    d.rectangle([0, 0, 64 * SS, 5 * SS], fill=yellow)
    d.rectangle([0, 0, 5 * SS, 64 * SS], fill=yellow)
    d.rectangle([59 * SS, 0, 64 * SS, 64 * SS], fill=yellow)
    for k in range(7):
        c = 5 + 9 * k
        ellipse(d, c, 4.5, 4.6, 3.6, 0, yellow)
        ellipse(d, 4.5, c + 4, 3.6, 4.6, 0, yellow)
        ellipse(d, 59.5, c + 4, 3.6, 4.6, 0, yellow)
    green, dark, light = (92, 122, 58), (62, 92, 46), (232, 178, 54)
    # Leaves above, beside and below the flower.
    for x, y, l, w, a in ((32, 24, 15, 7, 2), (31, 24, 12, 6, -34), (34, 24, 12, 6, 34),
                          (24, 32, 12, 7, -62), (41, 31, 12, 7, 58),
                          (31, 53, 21, 9, -48), (34, 53, 21, 9, 46),
                          (31, 56, 14, 6, -82), (34, 56, 14, 6, 80)):
        leaf(d, x, y, l, w, a, green if abs(a) < 60 else dark, light)
    d.polygon([(k * SS, v * SS) for k, v in ((30.5, 40), (34.5, 40), (36.5, 59), (28.5, 59))], fill=(214, 138, 40))
    # The flower: white-tipped pink petals round a dark red heart.
    cx, cy = 32.5, 31.5
    for k in range(10):
        a = 2 * math.pi * k / 10
        ellipse(d, cx + 9.2 * math.cos(a), cy + 9.2 * math.sin(a), 4.1, 3.5, math.degrees(a), (250, 240, 240))
    for k in range(10):
        a = 2 * math.pi * k / 10
        ellipse(d, cx + 7.2 * math.cos(a), cy + 7.2 * math.sin(a), 3.4, 2.5, math.degrees(a), (236, 138, 170))
    ellipse(d, cx, cy, 5.0, 5.0, 0, (142, 26, 44))
    ellipse(d, cx - 1, cy - 1, 1.7, 1.7, 0, (196, 70, 84))
    return paletted(shrink(im, 64, 64)), "clamp", "clamp"


def tex_swag():
    """One swag of the rockers' painted edge, repeating along them."""
    im, d = canvas(16, 16, (104, 36, 36))
    yellow = (240, 176, 48)
    # A crescent hanging between two points, and a drop where swags meet.
    a = np.linspace(0, np.pi, 30)
    lower = [((8 - 7.0 * np.cos(k)) * SS, (2.6 + 10.4 * np.sin(k)) * SS) for k in a]
    upper = [((8 - 7.0 * np.cos(k)) * SS, (2.6 + 4.6 * np.sin(k)) * SS) for k in a]
    d.polygon(lower + upper[::-1], fill=yellow)
    for x in (0, 16):
        d.polygon([((x - 1.2) * SS, 5.5 * SS), ((x + 1.2) * SS, 5.5 * SS), (x * SS, 13 * SS)], fill=yellow)
    return paletted(shrink(im, 16, 16)), "repeat", "clamp"


def tex_eye():
    """The mask's eye: white all round a black iris, a dark lid round that."""
    im, d = canvas(32, 32, (44, 30, 24))
    ellipse(d, 16, 16, 14.0, 13.4, 0, (30, 20, 18))
    ellipse(d, 16, 16.2, 12.2, 11.6, 0, (238, 238, 232))
    ellipse(d, 16.2, 16.0, 8.8, 8.8, 0, (78, 78, 82))
    ellipse(d, 16.2, 16.0, 7.8, 7.8, 0, (26, 24, 28))
    ellipse(d, 13.2, 12.6, 2.5, 2.3, 0, (250, 250, 250))
    return paletted(shrink(im, 32, 32)), "clamp", "clamp"


def tex_hide():
    """The mask's rubber, moulded as short hair: grey, tinted by the vertices."""
    n = 0.55 * value_noise(32, 32, 16, 11, 1) + 0.45 * value_noise(32, 32, 7, 6, 2)
    return grey(218 + 52 * (n - 0.5)), "repeat", "repeat"


def tex_mane():
    """Strands, running down the texture."""
    n = 0.6 * value_noise(32, 32, 14, 2, 5) + 0.4 * value_noise(32, 32, 7, 2, 6)
    n = (n - n.min()) / (n.max() - n.min())
    return grey(118 + 137 * n), "repeat", "repeat"


def tex_carpet():
    n = 0.6 * value_noise(64, 64, 32, 32, 7) + 0.4 * value_noise(64, 64, 11, 11, 8)
    return grey(232 + 52 * (n - 0.5)), "repeat", "repeat"


def tex_wood():
    """Mahogany, grain along it."""
    n = 0.5 * value_noise(64, 32, 3, 14, 10) + 0.3 * value_noise(64, 32, 5, 7, 11) + 0.2 * value_noise(64, 32, 2, 4, 12)
    n = (n - n.min()) / (n.max() - n.min())
    a = np.array([168, 96, 56])[None, None] * (1 - n[..., None]) + np.array([214, 136, 84])[None, None] * n[..., None]
    return paletted(Image.fromarray(a.astype(np.uint8), "RGB")), "repeat", "repeat"


def tex_garden():
    """What's outside: leaves, out of focus, with light through them."""
    r = np.random.default_rng(21)
    im, d = canvas(64, 32, (150, 186, 96))
    for layer, (count, size, colours) in enumerate((
            (60, (5, 9), [(96, 134, 62), (120, 158, 74), (82, 116, 60)]),
            (90, (3, 6), [(158, 196, 92), (182, 214, 112), (134, 176, 80)]),
            (60, (2, 4), [(214, 234, 150), (236, 246, 204), (196, 224, 126)]))):
        for _ in range(count):
            x, y = r.random() * 64, r.random() * 32
            rx = r.uniform(*size)
            c = colours[r.integers(len(colours))]
            for ox in (-64, 0, 64):
                ellipse(d, x + ox, y, rx, rx * 0.7, r.random() * 180 if ox == -64 else 0, c)
    im = im.filter(ImageFilter.GaussianBlur(1.0 * SS))
    return paletted(shrink(im, 64, 32)), "mirror", "mirror"


def tex_clock():
    """The little clock on the sill, a texel to a pixel: 9:29."""
    im = Image.new("RGB", (16, 16), (204, 206, 208))
    d = ImageDraw.Draw(im)
    d.rectangle([1, 3, 14, 12], fill=(112, 118, 112))
    d.rectangle([1, 4, 14, 11], fill=(176, 188, 168))
    glyphs = {"9": ("###", "#.#", "###", "..#", "###"), "2": ("###", "..#", "###", "#..", "###"), ":": (".", "#", ".", "#", ".")}
    x = 2
    for ch in "9:29":
        for j, row in enumerate(glyphs[ch]):
            for i, on in enumerate(row):
                if on == "#":
                    im.putpixel((x + i, 5 + j), (30, 34, 32))
        x += len(glyphs[ch][0]) + 1
    return paletted(im, 8), "clamp", "clamp"


PLAIN = 0
MATERIALS = ["plain", "seat", "swag", "eye", "hide", "mane", "carpet", "wood", "garden", "clock"]
SEAT, SWAG, EYE, HIDE, MANE, CARPET, WOOD, GARDEN, CLOCK = range(1, 10)
TEXTURES = {SEAT: tex_seat, SWAG: tex_swag, EYE: tex_eye, HIDE: tex_hide, MANE: tex_mane,
            CARPET: tex_carpet, WOOD: tex_wood, GARDEN: tex_garden, CLOCK: tex_clock}

# ---------------------------------------------------------------------------
# Solids. A Part is a closed surface: triangles whose corners each carry a
# normal, texture coordinates and a colour (linear, what light it gives back).


class Part:
    def __init__(self):
        self.rows = []      # three corners each: x y z nx ny nz u v r g b material

    def tri(self, p, n, uv, c, mat):
        p = np.asarray(p, float)
        if np.linalg.norm(np.cross(p[1] - p[0], p[2] - p[0])) < 1e-10:
            return
        flat = norm(np.cross(p[1] - p[0], p[2] - p[0]))
        n = [flat] * 3 if n is None else n
        uv = [(0, 0)] * 3 if uv is None else uv
        c = [c] * 3 if np.ndim(c) == 1 else c
        self.rows.append([[*p[k], *n[k], *uv[k], *c[k], mat] for k in range(3)])

    def quad(self, p, n=None, uv=None, c=(1, 1, 1), mat=PLAIN):
        """Corners in order round it, counter-clockwise from outside."""
        c = [c] * 4 if np.ndim(c) == 1 else c
        for a, b, d in ((0, 1, 2), (0, 2, 3)):
            self.tri([p[a], p[b], p[d]], None if n is None else [n[a], n[b], n[d]],
                     None if uv is None else [uv[a], uv[b], uv[d]], [c[a], c[b], c[d]], mat)

    def array(self):
        return np.array(self.rows, float)

    def moved(self, matrix):
        out = Part()
        a = self.array()
        a[..., :3] = a[..., :3] @ matrix[:3, :3].T + matrix[:3, 3]
        a[..., 3:6] = norm(a[..., 3:6] @ np.linalg.inv(matrix[:3, :3]))
        if np.linalg.det(matrix[:3, :3]) < 0:
            a = a[:, ::-1]
        out.rows = a.tolist()
        return out

    def solid(self):
        a = self.array()
        # Outside out: a closed surface's signed volume is positive.
        volume = np.einsum("ij,ij->i", a[:, 0, :3], np.cross(a[:, 1, :3], a[:, 2, :3])).sum()
        if volume < 0:
            a = a[:, ::-1].copy()
        corners = np.ascontiguousarray(a.reshape(-1, 12), np.float32)
        # Corners at one place are one vertex, whatever their looks.
        _, first, which = np.unique(np.round(corners[:, :3], 5), axis=0, return_index=True, return_inverse=True)
        to = first[which.ravel()].astype(np.uint32)
        corners[:, :3] = corners[to, :3]
        own = np.arange(len(corners), dtype=np.uint32)
        mesh = mf.Mesh(corners, own.reshape(-1, 3), merge_from_vert=own[to != own], merge_to_vert=to[to != own])
        m = mf.Manifold(mesh)
        if m.status() != mf.Error.NoError or m.is_empty():
            raise RuntimeError(f"a part isn't closed: {m.status()}")
        return m


def block(lo, hi, c, mat=PLAIN, faces=None):
    """A box, faces flat."""
    part = Part()
    x0, y0, z0 = lo
    x1, y1, z1 = hi
    v = lambda i, j, k: (x1 if i else x0, y1 if j else y0, z1 if k else z0)
    for name, q in {"-x": [(0, 0, 0), (0, 0, 1), (0, 1, 1), (0, 1, 0)], "+x": [(1, 0, 1), (1, 0, 0), (1, 1, 0), (1, 1, 1)],
                    "-y": [(0, 0, 0), (1, 0, 0), (1, 0, 1), (0, 0, 1)], "+y": [(0, 1, 1), (1, 1, 1), (1, 1, 0), (0, 1, 0)],
                    "-z": [(1, 0, 0), (0, 0, 0), (0, 1, 0), (1, 1, 0)], "+z": [(0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)]}.items():
        part.quad([v(*k) for k in q], c=(faces or {}).get(name, c), mat=mat)
    return part


def ring_normals(rings):
    """Smooth normals for a tube of rings (stations, around, 3)."""
    r = np.asarray(rings, float)
    along = np.empty_like(r)
    along[1:-1] = r[2:] - r[:-2]
    along[0], along[-1] = r[1] - r[0], r[-1] - r[-2]
    around = np.roll(r, -1, 1) - np.roll(r, 1, 1)
    n = norm(np.cross(around, along))
    centre = r.mean(1, keepdims=True)
    flip = np.sign(np.einsum("ijk,ijk->ij", n, r - centre).mean(1))[:, None, None]
    return n * flip


def loft(rings, colours, mat=PLAIN, uvs=None, normals=None, caps=(True, True), cap_colours=None, tip=None):
    """A tube through rings, closed at its ends (or drawn to a tip)."""
    part = Part()
    r = np.asarray(rings, float)
    n = ring_normals(r) if normals is None else normals
    ns, na = r.shape[:2]
    c = np.asarray(colours, float)
    if c.ndim == 1:
        c = np.broadcast_to(c, r.shape)
    elif c.ndim == 2:
        c = np.broadcast_to(c[:, None], r.shape)
    for i in range(ns - 1):
        for j in range(na):
            k = (j + 1) % na
            uv = None
            if uvs is not None:
                uv = [uvs(i, j), uvs(i, j + 1), uvs(i + 1, j + 1), uvs(i + 1, j)]
            part.quad([r[i, j], r[i, k], r[i + 1, k], r[i + 1, j]], [n[i, j], n[i, k], n[i + 1, k], n[i + 1, j]],
                      uv, [c[i, j], c[i, k], c[i + 1, k], c[i + 1, j]], mat)
    for end, (want, i) in enumerate(((caps[0], 0), (caps[1], ns - 1))):
        if end == 1 and tip is not None:
            point, tip_colour = tip
            tn = norm(np.asarray(point) - r[i].mean(0))
            for j in range(na):
                k = (j + 1) % na
                uv = None if uvs is None else [uvs(i, j), uvs(i, j + 1), uvs(i + 1, j + 0.5)]
                part.tri([r[i, j], r[i, k], point], [n[i, j], n[i, k], norm(n[i, j] + n[i, k] + tn)], uv,
                         [c[i, j], c[i, k], tip_colour], mat)
            continue
        middle = r[i].mean(0)
        cn = norm(r[i].mean(0) - r[1 if i == 0 else ns - 2].mean(0))
        cc = c[i].mean(0) if cap_colours is None else cap_colours[end]
        for j in range(na):
            k = (j + 1) % na
            q = [r[i, k], r[i, j], middle] if i == 0 else [r[i, j], r[i, k], middle]
            part.tri(q, [cn] * 3, None, [cc] * 3, PLAIN)
    return part


def extrude(outline, frame, depth, front, back, side):
    """A board: an outline (u, v), counter-clockwise seen from the front, in a
    frame (origin, u axis, v axis, front axis), `depth` thick behind its
    front. front/back/side: functions of the part adding faces' looks."""
    o, eu, ev, ew = [np.asarray(f, float) for f in frame]
    f = [o + u * eu + v * ev for u, v in outline]
    b = [p - depth * ew for p in f]
    part = Part()
    for a, bb, cc in fan(outline):
        front(part, [f[a], f[bb], f[cc]], [outline[a], outline[bb], outline[cc]], ew)
        back(part, [b[cc], b[bb], b[a]], [outline[cc], outline[bb], outline[a]], -ew)
    n = len(outline)
    for i in range(n):
        j = (i + 1) % n
        side(part, [f[j], f[i], b[i], b[j]], i)
    return part


def fan(outline):
    """Triangles filling an outline."""
    n = len(outline)
    t = tri_lib.triangulate({"vertices": np.array(outline, float),
                             "segments": np.array([(i, (i + 1) % n) for i in range(n)])}, "pYY")
    out = []
    for a, b, c in t["triangles"]:
        p = [np.array(outline[k]) for k in (a, b, c)]
        area = (p[1][0] - p[0][0]) * (p[2][1] - p[0][1]) - (p[1][1] - p[0][1]) * (p[2][0] - p[0][0])
        out.append((a, b, c) if area > 0 else (a, c, b))
    return out


# ---------------------------------------------------------------------------
# The horse, in its own frame: it faces +Z, +Y is up, the floor is y = 0, and
# -X is the side we see.

MAROON, MAROON_TOP = srgb(98, 36, 36), srgb(128, 56, 52)
RED, RED_DARK = srgb(178, 44, 40), srgb(120, 34, 32)
BLACK, BLACK_EDGE = srgb(46, 48, 54), srgb(72, 74, 80)
HOOF = srgb(206, 52, 44)
YELLOW = srgb(246, 190, 52)
GAUGE = 0.165                       # rockers' centres, either side
BOARD = 0.030                       # their thickness
DEEP = 0.070                        # and depth
ROCKER_FROM, ROCKER_TO = -28.5, 31.0


def rocker_top(z):
    r = ROCKER_R - DEEP
    return ROCKER_R - math.sqrt(r * r - z * z)


def rocker(side):
    part = Part()
    angles = np.radians(np.linspace(ROCKER_FROM, ROCKER_TO, 13))
    xo, xi = side * (GAUGE + BOARD / 2), side * (GAUGE - BOARD / 2)
    swag = 0.074                    # metres of rocker to a swag
    for a, b in zip(angles[:-1], angles[1:]):
        def at(x, t, r):
            return (x, ROCKER_R - r * math.cos(t), r * math.sin(t))
        ro, ri = ROCKER_R - 0.0015, ROCKER_R - DEEP
        out = [at(xo, a, ro), at(xo, b, ro), at(xo, b, ri), at(xo, a, ri)]
        uv = [(a * ROCKER_R / swag, 1.08), (b * ROCKER_R / swag, 1.08), (b * ROCKER_R / swag, -0.12), (a * ROCKER_R / swag, -0.12)]
        inn = [at(xi, b, ro), at(xi, a, ro), at(xi, a, ri), at(xi, b, ri)]
        if side > 0:
            out, uv, inn = out[::-1], uv[::-1], inn[::-1]
        part.quad(out, uv=uv, c=(1, 1, 1), mat=SWAG)
        part.quad(inn, c=MAROON)
        top = [at(xo, a, ri), at(xo, b, ri), at(xi, b, ri), at(xi, a, ri)]
        ntop = [(0, math.cos(t), -math.sin(t)) for t in (a, b, b, a)]
        bottom = [at(xo, b, ro), at(xo, a, ro), at(xi, a, ro), at(xi, b, ro)]
        if side > 0:
            top, ntop, bottom = top[::-1], ntop[::-1], bottom[::-1]
        part.quad(top, ntop, c=MAROON_TOP)
        part.quad(bottom, c=MAROON)
    for t, order in ((angles[0], 1), (angles[-1], -1)):
        q = [at(xo, t, ro), at(xo, t, ri), at(xi, t, ri), at(xi, t, ro)][::order * int(np.sign(-side))]
        part.quad(q, c=MAROON_TOP)
    return part


def crossbar(z, width=0.050, thick=0.026):
    y = rocker_top(z) - 0.006
    t = math.asin(z / (ROCKER_R - DEEP))
    part = block((-GAUGE, -thick, -width / 2), (GAUGE, 0, width / 2), MAROON, faces={"+y": MAROON_TOP})
    m = np.eye(4)
    c, s = math.cos(t), math.sin(t)
    m[:3, :3] = [[1, 0, 0], [0, c, s], [0, -s, c]]
    m[:3, 3] = (0, y, z)
    return part.moved(m)


def leg(foot, knee, top, widths, depths):
    """A black leg with a red hoof, from a crossbar up into the body."""
    pts = [np.array(foot, float), mix(foot, knee, 0.33), np.array(knee, float), np.array(top, float)]
    w = [widths[0], mix(widths[0], widths[1], 0.33), widths[1], widths[2]]
    dd = [depths[0], mix(depths[0], depths[1], 0.33), depths[1], depths[2]]
    part = Part()

    def ring(i):
        x, z = float(w[i]) / 2, float(dd[i]) / 2
        return [pts[i] + (-x, 0, -z), pts[i] + (-x, 0, z), pts[i] + (x, 0, z), pts[i] + (x, 0, -z)]
    for i in range(3):
        a, b = ring(i), ring(i + 1)
        c = HOOF if i == 0 else BLACK
        for j in range(4):
            k = (j + 1) % 4
            part.quad([a[j], a[k], b[k], b[j]], c=c)
    part.quad(ring(0)[::-1], c=HOOF)
    part.quad(ring(3), c=BLACK)
    return part


SEAT_Y, SEAT_Z0, SEAT_Z1, SEAT_W = 0.342, -0.300, 0.030, 0.290


def seat():
    """The seat's board, and its painted back leaning behind it."""
    pan = Part()
    hw, th = SEAT_W / 2, 0.026
    y1, y0 = SEAT_Y, SEAT_Y - th
    # The top is cut where the sun leaves a glare on it.
    m = 0.014
    xs, zs = (-hw, -hw + m, hw - m, hw), (SEAT_Z0, SEAT_Z0 + 0.036, SEAT_Z1 - 0.10, SEAT_Z1)
    glare, edge = srgb(255, 238, 230) * 2.6, srgb(196, 84, 76)
    for i in range(3):
        for k in range(3):
            q = [(xs[i], y1, zs[k + 1]), (xs[i + 1], y1, zs[k + 1]), (xs[i + 1], y1, zs[k]), (xs[i], y1, zs[k])]
            c = [glare if (abs(p[0]) < hw - m / 2 and zs[1] <= p[2] <= zs[2]) else edge for p in q]
            pan.quad(q, c=c)
    for i in range(3):
        pan.quad([(xs[i], y0, SEAT_Z1), (xs[i + 1], y0, SEAT_Z1), (xs[i + 1], y1, SEAT_Z1), (xs[i], y1, SEAT_Z1)], c=srgb(128, 44, 42))
        pan.quad([(xs[i + 1], y0, SEAT_Z0), (xs[i], y0, SEAT_Z0), (xs[i], y1, SEAT_Z0), (xs[i + 1], y1, SEAT_Z0)], c=RED_DARK)
        pan.quad([(-hw, y0, zs[i]), (-hw, y0, zs[i + 1]), (-hw, y1, zs[i + 1]), (-hw, y1, zs[i])], c=srgb(142, 50, 46))
        pan.quad([(hw, y0, zs[i + 1]), (hw, y0, zs[i]), (hw, y1, zs[i]), (hw, y1, zs[i + 1])], c=RED)
    for i in range(3):
        for k in range(3):
            pan.quad([(xs[i], y0, zs[k]), (xs[i + 1], y0, zs[k]), (xs[i + 1], y0, zs[k + 1]), (xs[i], y0, zs[k + 1])], c=RED_DARK)
    # The back: wider at its top, corners rounded, leaning away.
    w0, w1, h = 0.134, 0.146, 0.262
    outline = [(-w0, -0.012), (w0, -0.012), (w1, h - 0.030), (w1 - 0.009, h - 0.009), (w1 - 0.030, h),
               (-w1 + 0.030, h), (-w1 + 0.009, h - 0.009), (-w1, h - 0.030)]
    lean = math.radians(13)
    up = np.array([0, math.cos(lean), -math.sin(lean)])
    fwd = np.array([0, math.sin(lean), math.cos(lean)])
    # Seen from the front (+Z), left to right is -X... to +X seen from +Z.
    frame = (np.array([0, SEAT_Y, SEAT_Z0 + 0.028]), np.array([1.0, 0, 0]), up, fwd)

    def front(part, p, uv, n):
        part.tri(p, None, [((u + w1) / (2 * w1), 1 - (v + 0.004) / (h + 0.004)) for u, v in uv], (1, 1, 1), SEAT)

    def back(part, p, uv, n):
        part.tri(p, None, None, RED_DARK, PLAIN)

    def side(part, q, i):
        part.quad(q, c=YELLOW)
    board = extrude(outline, frame, 0.022, front, back, side)
    return [pan, board]


def torso():
    """The toy's own body, under the seat: black, plain."""
    rings = []
    for z, y0, y1, w in ((-0.24, 0.25, 0.322, 0.09), (-0.12, 0.232, 0.322, 0.13), (0.08, 0.232, 0.322, 0.13), (0.20, 0.25, 0.322, 0.10)):
        rings.append([(-w / 2, y0, z), (w / 2, y0, z), (w / 2, y1, z), (-w / 2, y1, z)])
    return loft(rings, BLACK)


# The mask: a tube of rings from the hem, up the neck, over the skull and out
# along the muzzle. Each station: its back/top point and its throat/chin
# point (z, y), and half-widths at five places between, top to bottom.
T = np.array([0.0, 0.07, 0.25, 0.48, 0.72, 0.92, 1.0])
MASK = [
    # back/top        throat/chin      half-widths
    ((-0.010, 0.222), (0.296, 0.212), (0.068, 0.114, 0.132, 0.122, 0.080)),
    ((-0.002, 0.306), (0.288, 0.268), (0.058, 0.101, 0.119, 0.111, 0.070)),
    ((0.008, 0.410), (0.284, 0.312), (0.049, 0.086, 0.100, 0.096, 0.058)),
    ((0.028, 0.530), (0.306, 0.346), (0.050, 0.087, 0.104, 0.118, 0.070)),
    ((0.076, 0.614), (0.334, 0.350), (0.056, 0.090, 0.101, 0.124, 0.076)),
    ((0.148, 0.662), (0.356, 0.352), (0.066, 0.100, 0.097, 0.108, 0.066)),
    ((0.228, 0.672), (0.378, 0.358), (0.064, 0.096, 0.088, 0.088, 0.054)),
    ((0.290, 0.654), (0.386, 0.366), (0.054, 0.080, 0.078, 0.078, 0.048)),
    ((0.342, 0.632), (0.396, 0.396), (0.048, 0.069, 0.071, 0.068, 0.044)),
    ((0.390, 0.612), (0.408, 0.452), (0.049, 0.068, 0.072, 0.068, 0.046)),
    ((0.440, 0.596), (0.454, 0.432), (0.055, 0.077, 0.082, 0.076, 0.050)),
    ((0.480, 0.564), (0.488, 0.440), (0.046, 0.066, 0.071, 0.064, 0.042)),
]
BROWN, BROWN_LOW, BROWN_DARK = srgb(146, 100, 66), srgb(152, 120, 88), srgb(84, 56, 42)
SLATE, COAL = srgb(92, 95, 104), srgb(38, 37, 43)


def mask_rings():
    rings = []
    for top, low, widths in MASK:
        top, low = np.array(top), np.array(low)
        half = np.array([0, *widths, 0])
        ring = []
        for j in list(range(0, 7)) + list(range(5, 0, -1)):
            side = -1 if len(ring) <= 6 else 1
            z, y = top + (low - top) * T[j]
            ring.append((side * half[j], y, z))
        rings.append(ring)
    r = np.array(rings)
    # The hem hangs a little uneven.
    r[0, :, 1] += 0.010 * np.sin(np.arange(12) * 2.1 + 0.4)
    # And the rubber drapes in folds, deepest at the hem.
    for i, deep in ((0, 0.075), (1, 0.050), (2, 0.020)):
        middle = r[i].mean(0)
        r[i] = middle + (r[i] - middle) * (1 + deep * np.cos(np.arange(12) * 2.6 + 0.9))[:, None]
    return r


def mask_colour(i, j):
    """The mask's paint: brown hide, slate down the forehead, black muzzle."""
    t = T[j if j <= 6 else 12 - j]
    c = mix(BROWN, BROWN_LOW, smooth(4, 0, i))
    c = mix(c, BROWN_DARK, 0.45 * smooth(0.6, 1.0, t) * smooth(2, 4, i))
    c = mix(c, SLATE, smooth(4.2, 6.2, i) * smooth(0.40, 0.05, t))
    c = mix(c, COAL, smooth(7.0, 9.2, i))
    # The fold where the cheek hangs over the neck.
    c = c * (1 - 0.45 * (i == 2) * smooth(0.1, 0.4, t))
    c = mix(c, BROWN_LOW * 1.12, 0.6 * (i in (3, 4)) * smooth(0.5, 0.72, t) * smooth(1.0, 0.8, t))
    if i >= 9 and t < 0.1:
        c = mix(c, SLATE, 0.45)
    return c


def mask_at(rings, s, j):
    """A point on the mask's surface and its normal, at station s, place j
    (both may be fractions)."""
    n = ring_normals(rings)
    i, k = int(s), int(j)
    fs, fj = s - i, j - k

    def bil(a):
        return (a[i, k] * (1 - fs) * (1 - fj) + a[i + 1, k] * fs * (1 - fj)
                + a[i, k + 1] * (1 - fs) * fj + a[i + 1, k + 1] * fs * fj)
    return bil(rings), norm(bil(n))


def mask():
    rings = mask_rings()
    colours = np.array([[mask_colour(i, j) for j in range(12)] for i in range(len(rings))])
    around = np.cumsum([0] + [0.075] * 12)
    along = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(rings.mean(1), axis=0), axis=1))])

    def uv(i, j):
        i = min(i, len(along) - 1)
        return (float(np.interp(j, range(13), around)) / 0.17, along[i] / 0.24)
    body = loft(rings, colours, HIDE, uv, tip=None, cap_colours=(srgb(20, 14, 12), COAL))
    # The nose is closed by a blunt face, not a flat cut.
    end = rings[-1]
    nose = end.mean(0) + (0, -0.002, 0.014)
    body.rows = body.rows[:-12]
    n = ring_normals(rings)[-1]
    for j in range(12):
        k = (j + 1) % 12
        body.tri([end[j], end[k], nose], [n[j], n[k], (0, 0, 1)], [uv(11, j), uv(11, j + 1), (uv(11, j + 0.5)[0], along[-1] / 0.24 + 0.2)],
                 [colours[-1][j], colours[-1][k], COAL], HIDE)
    parts = [body]

    # The lower jaw, dropped open round the flowers.
    jaw = []
    for z, top, low, w in ((0.330, 0.440, 0.356, 0.056), (0.390, 0.412, 0.342, 0.056), (0.428, 0.398, 0.338, 0.050), (0.448, 0.386, 0.346, 0.032)):
        m = (top + low) / 2
        jaw.append([(0, top, z), (-w, top - 0.004, z), (-w, m, z), (-w * 0.6, low, z), (w * 0.6, low, z), (w, m, z), (w, top - 0.004, z)])
    parts.append(loft(jaw, COAL))
    return parts, rings


def nostril(rings, side):
    p, n = mask_at(rings, 10.90, 1.75)
    n = norm(n + (0, 0.05, 0.75))
    if side > 0:
        p, n = p * (-1, 1, 1), n * (-1, 1, 1)
    u = norm(np.cross(n, (0.3 * side, 1, 0)))
    v = np.cross(u, n)
    ang = 2 * np.pi * np.arange(6) / 6

    def ring(r, h):
        return [p + n * h + r * (math.cos(a) * u + 1.45 * math.sin(a) * v) for a in ang]
    return loft([ring(0.015, -0.03), ring(0.015, 0.002), ring(0.010, 0.003)], np.array([COAL, COAL * 0.7, srgb(16, 14, 16)]),
                cap_colours=(COAL, srgb(10, 8, 10)))


EYE_R = 0.047


def eye(rings, side):
    """The eye: a dome standing out of the hide, its look painted on."""
    p, n = mask_at(rings, 5.15, 2.12)
    if side > 0:
        p, n = p * (-1, 1, 1), n * (-1, 1, 1)
    n = norm(n + (0, 0.05, 0.10))
    up = norm(np.array([0, 1.0, 0]) - n[1] * n)
    right = np.cross(up, n)
    part = Part()
    na = 10
    ang = 2 * np.pi * (np.arange(na) + 0.5) / na

    def ring(r, h):
        return [p + n * h + r * (math.cos(a) * right + math.sin(a) * up * 0.96) for a in ang]
    levels = [(EYE_R * 1.02, -0.045), (EYE_R, 0.006), (EYE_R * 0.66, 0.021)]
    rr = [ring(*l) for l in levels]
    uv = lambda r, a: (0.5 + 0.5 * r / EYE_R * math.cos(a), 0.5 - 0.5 * r / EYE_R * math.sin(a))
    centre = p + n * 0.026
    lid = srgb(44, 30, 24)
    for j in range(na):
        k = (j + 1) % na
        part.quad([rr[0][j], rr[0][k], rr[1][k], rr[1][j]], c=BROWN_DARK)
        nn = [norm(n * 0.6 + (q - centre) / EYE_R * 0.8) for q in (rr[1][j], rr[1][k], rr[2][k], rr[2][j])]
        part.quad([rr[1][j], rr[1][k], rr[2][k], rr[2][j]], nn,
                  [uv(EYE_R, ang[j]), uv(EYE_R, ang[k]), uv(levels[2][0], ang[k]), uv(levels[2][0], ang[j])], (1, 1, 1), EYE)
        part.tri([rr[2][j], rr[2][k], centre], [nn[3], nn[2], n], [uv(levels[2][0], ang[j]), uv(levels[2][0], ang[k]), (0.5, 0.5)], (1, 1, 1), EYE)
        part.tri([rr[0][k], rr[0][j], p - n * 0.045], None, None, lid, PLAIN)
    return part


def ear(rings, side):
    """An ear, laid back: a leaf of rubber, darker in its cup."""
    p, n = mask_at(rings, 3.75, 1.55)
    axis = norm((-0.62, 0.34, -0.70))
    cup = norm(np.cross(axis, (0, 1, 0)) * -1 + (0, 0.55, 0))
    if side > 0:
        p, axis, cup = p * (-1, 1, 1), axis * (-1, 1, 1), cup * (-1, 1, 1)
    across = norm(np.cross(axis, cup))
    cup = np.cross(across, axis)
    rows, cols = [], []
    for d, w, h in ((-0.03, 0.026, 0.020), (0.030, 0.043, 0.022), (0.082, 0.036, 0.016)):
        c = p + axis * d
        rows.append([c + across * w, c - cup * h * 0.4, c - across * w, c + cup * h])
        cols.append([BROWN * 0.62, BROWN_DARK * 0.5, BROWN * 0.62, BROWN * 0.72])
    r = np.array(rows)
    return loft(r, np.array(cols), PLAIN, tip=(p + axis * 0.150 + np.array([0, 0.012, 0]), BROWN_DARK * 0.6))


def lock(p, d, length, width, thick, fall, c0, c1, out, seed_uv):
    """One lock of the mane: three-sided, bending as it falls, to a point."""
    d, out = norm(d), norm(out)
    rings, q = [], np.array(p, float)
    steps = 2
    for s in range(steps + 1):
        f = s / (steps + 1)
        across = norm(np.cross(d, out))
        o = np.cross(across, d)
        w = width * (1.0 - 0.45 * f) * (0.85 if s == 0 else 1)
        rings.append([q - across * w / 2 - o * thick * 0.35, q + across * w / 2 - o * thick * 0.35, q + o * thick * (0.8 - 0.3 * f)])
        q = q + d * length / (steps + 1)
        d = norm(d + np.array(fall, float) * 0.55)
    cols = np.array([mix(c0, c1, s / (steps + 1)) for s in range(steps + 1)])
    return loft(rings, cols, MANE, lambda i, j: (seed_uv + j * 0.36, i * 0.30), tip=(q, np.asarray(c1, float)))


MANE_TOP, MANE_LOW, MANE_BRIGHT = srgb(240, 160, 86), srgb(190, 110, 62), srgb(255, 206, 140)


def mane(rings):
    """The mane: a crest of fur over the poll, falling down the neck."""
    parts = []
    top = rings[:, 0]                                       # the back/top line
    stations = np.array([0.35, 1.2, 2.1, 3.0, 3.8, 4.6, 5.3, 5.85])
    size = np.array([[0.034, 0.030], [0.048, 0.036], [0.054, 0.040], [0.056, 0.044], [0.058, 0.050], [0.056, 0.050], [0.046, 0.036], [0.022, 0.016]])
    crest = []
    for s, (w, h) in zip(stations, size):
        i = int(s)
        c = mix(top[i], top[i + 1], s - i)
        a = top[min(i + 1, 11)] - top[i]
        n = norm(np.array([0, a[2], -a[1]]))
        crest.append([c + (-w, 0, 0) - n * 0.03, c + (-w * 0.92, 0, 0) + n * h * 0.45, c + n * h, c + (w * 0.92, 0, 0) + n * h * 0.45, c + (w, 0, 0) - n * 0.03])
    cols = np.array([mix(MANE_LOW, MANE_TOP, smooth(1.5, 4.5, s)) for s in stations])
    parts.append(loft(crest, cols, MANE, lambda i, j: (j * 0.40, i * 0.42)))
    r = np.random.default_rng(5)
    # Up on the poll it's swept up and back; down the neck it hangs, some
    # over the side we see and some off the back.
    for s in (4.35, 4.75, 5.15, 5.5):
        i = int(s)
        c = mix(top[i], top[i + 1], s - i)
        a = norm(top[i + 1] - top[i])
        back = norm(np.array([0, a[2], -a[1]]))
        for x in (-0.036, 0.004, 0.036):
            d = np.array([x * 9, 0.35, -0.75]) + back * 0.75 + r.normal(0, 0.14, 3)
            parts.append(lock(c + (x, 0, 0) + back * 0.020, d, 0.082 * r.uniform(0.85, 1.2), 0.046, 0.024, (0, -0.25, -0.2),
                              MANE_TOP, MANE_BRIGHT, back + (x * 6, 0, 0), r.random()))
    hang = [(4.30, 0.90, 0.20), (3.95, 1.40, 0.23), (3.70, 0.35, 0.21), (3.30, 1.05, 0.25), (3.05, 1.60, 0.22),
            (2.75, 0.10, 0.22), (2.45, 0.75, 0.24), (2.10, 1.35, 0.20), (1.75, 0.20, 0.21), (1.45, 0.90, 0.19), (0.95, 0.35, 0.16)]
    for s, j, l in hang:
        shade = r.uniform(0.80, 1.12)
        c0 = mix(MANE_LOW, MANE_TOP, smooth(1.0, 4.4, s)) * shade
        c1 = mix(c0, MANE_BRIGHT * shade, 0.55)
        p, n = mask_at(rings, s, j)
        d = np.array([-0.10, -1.0, -0.24 - 0.40 * (j < 0.5)]) + n * 0.34 + r.normal(0, 0.05, 3)
        parts.append(lock(p + n * 0.014, d, l, 0.056 * r.uniform(0.85, 1.15), 0.024, -0.22 * n + (0, -0.35, 0), c0, c1, n, r.random()))
    # The forelock, tumbling forward.
    for x, z, l in ((-0.035, 5.5, 0.075), (0.0, 5.8, 0.080), (0.035, 5.5, 0.070)):
        i = int(z)
        c = mix(top[i], top[i + 1], z - i)
        parts.append(lock(c + (x, 0.004, 0), (x * 6, 0.35, 1.0), l, 0.044, 0.022, (0, -0.45, 0), MANE_TOP, MANE_BRIGHT, (0, 1, 0.1), r.random()))
    return parts


# The flowers: three plastic heads of narrow petals, and a stick of stem
# through the mouth. Petals are single sheets, each folded down its middle.
LIME = (srgb(112, 150, 26), srgb(196, 226, 60))
WHITE = (srgb(206, 220, 150), srgb(252, 252, 250))
GOLD = (srgb(204, 118, 26), srgb(250, 190, 62))


def flower(centre, facing, radius, colours, seed, spin=0.0):
    """Sheets: (triangles as in Part, all two-sided)."""
    r = np.random.default_rng(seed)
    centre, n = np.asarray(centre, float), norm(facing)
    a0 = norm(np.cross(n, (0.13, 1, 0.21)))
    b0 = np.cross(n, a0)
    deep, bright = colours
    part = Part()
    # Rings of petals: how many, where they start and end, how high.
    rings = ((17, 0.16, 1.00, 0.00, -0.02), (13, 0.14, 0.80, 0.10, 0.20), (9, 0.10, 0.56, 0.20, 0.42), (5, 0.03, 0.30, 0.32, 0.58))
    # A cone behind the upper rings, so nothing shows between them.
    for k in range(8):
        a, b = 2 * np.pi * k / 8, 2 * np.pi * (k + 1) / 8
        out = [centre + radius * (0.44 * (math.cos(t) * a0 + math.sin(t) * b0) + 0.075 * n) for t in (a, b)]
        part.tri([centre + radius * 0.05 * n, *out], [n] * 3, None, deep * 0.55, PLAIN)
    for level, (count, r0, r1, h0, h1) in enumerate(rings):
        for k in range(count):
            a = 2 * np.pi * (k + 0.5 * (level % 2) + spin) / count
            stretch = r.uniform(0.88, 1.08)
            half = np.pi / count * 0.92
            wide = 0.85

            def at(rad, ang, h):
                return centre + radius * (rad * (math.cos(ang) * a0 + math.sin(ang) * b0) + h * n)
            tip_r = r1 * stretch
            mid_r = r0 + (tip_r - r0) * wide
            lift = r.normal(0, 0.025)
            hm = mix(h0, h1, 0.62) + 0.05
            base = at(r0, a, h0)
            tip = at(tip_r, a + r.normal(0, 0.05), h1 + lift)
            left, right = at(mid_r, a - half * 0.93, hm - 0.02), at(mid_r, a + half * 0.93, hm - 0.02)
            shade = r.uniform(0.86, 1.06)
            cb, ct = deep * shade, np.minimum(bright * shade, 1.0)
            cm = mix(cb, ct, 0.72)
            fold = 0.45
            for tri, cs, sgn in (([base, left, tip], [cb, cm * 0.92, ct], 1), ([base, tip, right], [cb, ct, cm], -1)):
                nn = norm(np.cross(tri[1] - tri[0], tri[2] - tri[0]))
                nn = nn if nn @ n > 0 else -nn
                rad = norm(tri[1 if sgn > 0 else 2] - centre)
                nv = norm(nn + fold * rad)
                part.tri(tri, [norm(nn), nv, nv], None, cs, PLAIN)
    return part


def stem(a, b, r=0.0062, sides=4):
    a, b = np.asarray(a, float), np.asarray(b, float)
    d = norm(b - a)
    u = norm(np.cross(d, (0, 1, 0)))
    v = np.cross(u, d)
    ang = 2 * np.pi * np.arange(sides) / sides + 0.785
    rings = [[q + r * (math.cos(t) * u + math.sin(t) * v) for t in ang] for q in (a, b)]
    return loft(rings, srgb(150, 160, 100))


def heal(tris):
    """Where a corner lies partway along another triangle's edge (the joining
    leaves a few, hairs apart), that triangle is cut there."""
    tris = [t for t in tris]
    for _ in range(6):
        points = np.unique(np.round(np.array(tris)[..., :3].reshape(-1, 3), 6), axis=0)
        out, cuts = [], 0
        for t in tris:
            for k in range(3):
                a, b, c = t[k], t[(k + 1) % 3], t[(k + 2) % 3]
                d = b[:3] - a[:3]
                length = np.linalg.norm(d)
                f = (points - a[:3]) @ d / max(length ** 2, 1e-12)
                off = np.linalg.norm(points - a[:3] - f[:, None] * d, axis=1)
                on = (off < min(0.0012 * length, 0.0006)) & (f * length > 2e-5) & ((1 - f) * length > 2e-5) & (f > 1e-4) & (f < 1 - 1e-4)
                if on.any():
                    i = np.nonzero(on)[0][0]
                    m = a * (1 - f[i]) + b * f[i]
                    m[:3] = points[i]
                    out += [np.array([a, m, c]), np.array([m, b, c])]
                    cuts += 1
                    break
            else:
                out.append(t)
        tris = out
        if not cuts:
            break
    return np.array(tris)


def horse():
    """The joined solid, and the petals: arrays of triangles (n, 3, 12)."""
    parts = [rocker(-1), rocker(1), crossbar(-0.235), crossbar(0.085), crossbar(0.395)]
    parts.append(leg((0, rocker_top(-0.235) - 0.012, -0.235), (0, 0.19, -0.185), (0, 0.29, -0.13), (0.075, 0.075, 0.095), (0.040, 0.062, 0.085)))
    parts.append(leg((0, rocker_top(0.395) - 0.012, 0.398), (0, 0.200, 0.250), (0, 0.30, 0.17), (0.072, 0.074, 0.090), (0.042, 0.056, 0.090)))
    parts += seat()
    parts.append(torso())
    head, rings = mask()
    parts += head
    parts += [eye(rings, -1), eye(rings, 1), nostril(rings, -1), ear(rings, -1), ear(rings, 1)]
    parts += mane(rings)
    parts.append(stem((-0.215, 0.425, 0.265), (0.267, 0.611, 0.497)))
    joined = mf.Manifold.batch_boolean([p.solid() for p in parts], mf.OpType.Add).simplify(0.0008)
    mesh = joined.to_mesh()
    corners = np.asarray(mesh.vert_properties, float)[np.asarray(mesh.tri_verts)]
    corners[..., 3:6] = norm(corners[..., 3:6])
    corners = heal(corners)
    petals = [
        flower((-0.135, 0.530, 0.390), (-0.78, 0.18, 0.60), 0.098, LIME, 3),
        flower((0.018, 0.604, 0.556), (0.02, 0.32, 0.95), 0.102, WHITE, 4, 0.3),
        flower((-0.040, 0.418, 0.528), (-0.34, 0.02, 1.0), 0.094, GOLD, 9, 0.2),
    ]
    return corners, [p.array() for p in petals]


# ---------------------------------------------------------------------------
# Where things stand in the world (metres, +Y up; the wall runs along X, the
# room is on its +Z side).


def rot_y(degrees):
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])


def rot_x(degrees):
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])


HORSE = np.eye(4)
HORSE[:3, :3] = rot_y(90 - HORSE_YAW)
HORSE[:3, 3] = HORSE_AT


def camera_matrix():
    back = np.array([math.sin(math.radians(CAM_YAW)) * math.cos(math.radians(CAM_PITCH)),
                     math.sin(math.radians(CAM_PITCH)),
                     math.cos(math.radians(CAM_YAW)) * math.cos(math.radians(CAM_PITCH))])
    right = norm(np.cross((0, 1, 0), back))
    m = np.eye(4)
    m[:3, 0], m[:3, 1], m[:3, 2] = right, np.cross(back, right), back
    m[:3, 3] = CAM_TARGET + back * CAM_DIST
    return m


CAMERA = camera_matrix()


def framed(pan=0.0, tilt=0.0, dolly=1.0):
    """The view (world to eye) as a framing.json turns it (glb2c.py, reframe)."""
    view = np.linalg.inv(CAMERA)
    focal = 120 / math.tan(math.radians(CAM_YFOV / 2))
    back = np.eye(4)
    back[2, 3] = (view @ np.array([*FOCUS, 1.0]))[2] * (dolly - 1)
    c, s = np.cos(np.arctan(pan / focal)), np.sin(np.arctan(pan / focal))
    across = np.array([[c, 0, -s, 0], [0, 1, 0, 0], [s, 0, c, 0], [0, 0, 0, 1]])
    c, s = np.cos(np.arctan(tilt / focal)), np.sin(np.arctan(tilt / focal))
    down = np.array([[1, 0, 0, 0], [0, c, s, 0], [0, -s, c, 0], [0, 0, 0, 1]])
    return down @ across @ back @ view


def drifted_camera(sway, bob, view=None):
    """The camera's place when the title has swung the scene (title.c)."""
    turn = rot_y(sway) @ rot_x(bob)
    drift = np.eye(4)
    drift[:3, :3] = turn
    drift[:3, 3] = np.array(FOCUS) - turn @ np.array(FOCUS)
    return np.linalg.inv((framed() if view is None else view) @ drift)


# The framings the set is built for (pan, tilt, dolly): any we might choose
# later, each with glb2c's room to reframe round it, 24 pixels every way and
# a tenth further back.
FRAMINGS = [(0, 3, 1.0), (0, -4, 1.0), (0, 24, 1.0), (-10, 3, 1.0), (10, 3, 1.0), (0, 8, 1.2), (0, 20, 1.15), (-10, 14, 1.12), (10, 14, 1.12)]
REACH = [move for p, t, d in FRAMINGS for move in
         ((p, t, d), (p - 24, t, d), (p + 24, t, d), (p, t - 24, d), (p, t + 24, d), (p, t, d * 1.1))]
# How far the horse can be pushed before a missing back shows, in degrees.
PUSHED = 15.0


# ---------------------------------------------------------------------------
# The room: strips along the wall, each edge with its own breaks in x, so
# neighbours share every vertex.

CREAM, CREAM_SHADE = srgb(236, 228, 210), srgb(214, 204, 186)
WALL = srgb(138, 72, 58)
WX0, WX1 = -2.90, 1.65              # as much of the wall as is ever seen
WXS = [WX0, -2.35, -1.55, -0.95, -0.55, -0.2, 0.15, 0.55, 0.95, 1.35, WX1]
WXF = [WX0, -2.35, -1.2, -0.4, 0.3, 0.8, 1.35, WX1]
WXC = [WX0, -2.35, -1.0, 0.1, 1.35, WX1]

SILL_Y = 0.678
RAIL0, RAIL1, GLASS_Y = 0.826, 1.012, 1.028
FRAME_Z = WALL_Z - 0.030            # the sash's face
BASE_Z = WALL_Z - 0.045             # the darker board under it
GLASS_Z = WALL_Z - 0.075
WINDOW_TOP, HEAD_TOP, WALL_TOP = 2.05, 2.20, 2.48
SASH_CUT = 1.42                     # where the bars' first lengths end
STILES = [(-3.00, 0.13), (-1.95, 0.13), (-0.90, 0.13), (0.62, 0.13), (1.67, 0.13)]      # centre, width: the sashes' double stiles
MUNTINS = [(-2.475, 0.032), (-1.425, 0.032), (-0.14, 0.032), (1.145, 0.032)]


LIT_FROM = -2.0                     # the room is lit by the window from here on: near enough, and by the horse


def panes(all_of_them=False):
    """The panes: (x0, x1). Those that light the room, or all of them."""
    bars = sorted([(c - w / 2, c + w / 2) for c, w in STILES + MUNTINS if all_of_them or c > LIT_FROM])
    return [(a[1], b[0]) for a, b in zip(bars[:-1], bars[1:])]


def strip(part, xa, ya, za, xb, yb, zb, c, mat=PLAIN, uv=None, cb=None):
    """A band between two level lines, a below b as seen from the room."""
    xa, xb = sorted(set(np.round(xa, 6))), sorted(set(np.round(xb, 6)))
    A = [np.array((x, ya, za)) for x in xa]
    B = [np.array((x, yb, zb)) for x in xb]
    n = norm(np.cross((1, 0, 0), np.array((0, yb - ya, zb - za))))
    cb = c if cb is None else cb
    i = j = 0
    while i < len(A) - 1 or j < len(B) - 1:
        if j == len(B) - 1 or (i < len(A) - 1 and A[i + 1][0] + A[i][0] <= B[j + 1][0] + B[j][0]):
            t, cs = [A[i], A[i + 1], B[j]], [c, c, cb]
            i += 1
        else:
            t, cs = [A[i], B[j + 1], B[j]], [c, cb, cb]
            j += 1
        part.tri(t, [n] * 3, None if uv is None else [uv(p) for p in t], cs, mat)


def wood_uv(p):
    return (p[0] / 0.75, (p[1] + p[2]) / 0.16)


CLOCK_X = (-1.425, -1.283)


def walls():
    """The wall up to the window: background, so in order, what's lower
    first. The camera is always above it all: each moulding covers what
    it overhangs."""
    part = Part()
    w = WALL_Z
    # The skirting, from the carpet up: (out from the wall, height, colour of
    # the face up to the next, breaks).
    skirting = [(0.024, 0.000, CREAM, WXS), (0.024, 0.098, CREAM_SHADE, WXF), (0.012, 0.110, CREAM, WXF),
                (0.012, 0.150, CREAM_SHADE, WXF), (0.034, 0.178, CREAM, WXF), (0.034, 0.200, CREAM, WXF),
                (0.000, 0.208, None, WXS)]
    for a, b in zip(skirting[:-1], skirting[1:]):
        strip(part, a[3], a[1], w + a[0], b[3], b[1], w + b[0], a[2])
    # The wall, painted a dark red-brown.
    strip(part, WXS, 0.208, w, WXS, 0.42, w, WALL)
    strip(part, WXS, 0.42, w, WXF, 0.540, w, WALL)
    # The sill, and the moulding under it.
    sill = [(0.000, 0.540, CREAM_SHADE, WXF), (0.018, 0.549, CREAM, WXF), (0.018, 0.603, CREAM_SHADE, WXF),
            (0.032, 0.617, CREAM, WXF), (0.050, 0.647, CREAM_SHADE, WXF), (0.062, 0.653, CREAM, WXF), (0.062, SILL_Y, None, WXF)]
    for a, b in zip(sill[:-1], sill[1:]):
        strip(part, a[3], a[1], w + a[0], b[3], b[1], w + b[0], a[2])
    # Its top, cut where the clock stands.
    cx0, cx1 = CLOCK_X
    cut = sorted(set(WXC + [cx0, cx1]))
    zf, z0, z1, zb = w + 0.062, w + 0.022, w - 0.012, BASE_Z
    strip(part, WXF, SILL_Y, zf, cut, SILL_Y, z0, CREAM)
    for a, b in zip(cut[:-1], cut[1:]):
        if (a, b) != (cx0, cx1):
            strip(part, [a, b], SILL_Y, z0, [a, b], SILL_Y, z1, CREAM)
    strip(part, cut, SILL_Y, z1, WXF, SILL_Y, zb, CREAM_SHADE)
    return part


def clock():
    """The clock, leaning back on the sill. Its near side and top first, its
    face last."""
    part = Part()
    cx0, cx1 = CLOCK_X
    z0, z1 = WALL_Z + 0.022, WALL_Z - 0.012
    h, lean = 0.128, 0.017
    f = [np.array(q) for q in ((cx0, SILL_Y, z0), (cx1, SILL_Y, z0), (cx1, SILL_Y + h, z0 - lean), (cx0, SILL_Y + h, z0 - lean))]
    b = [np.array(q) for q in ((cx0, SILL_Y, z1), (cx1, SILL_Y, z1), (cx1, SILL_Y + h, z0 - lean - 0.008), (cx0, SILL_Y + h, z0 - lean - 0.008))]
    silver = srgb(190, 192, 194)
    part.quad([f[1], b[1], b[2], f[2]], c=silver)
    part.quad([f[3], f[2], b[2], b[3]], c=silver)
    part.quad(f, uv=[(0, 1), (1, 1), (1, 0), (0, 0)], c=(1, 1, 1), mat=CLOCK)
    return part


def board():
    """The dark board between the sill and the window."""
    part = Part()
    strip(part, WXF, SILL_Y, BASE_Z, WXF, RAIL0, BASE_Z, np.ones(3) * 0.42, WOOD, wood_uv)
    return part


def window():
    """The sash, standing out over the board: its rail, stiles and bars, and
    the head and the wall over it. Drawn with depth: the garden, which
    sways, is behind it."""
    part = Part()
    one = np.ones(3)
    bars = sorted([(c - ww / 2, c + ww / 2, ww > 0.05) for c, ww in STILES + MUNTINS])
    edges = [WX0, WX1]
    for x0, x1, wide in bars:
        edges += [x0, x1] if not wide else [x0, (x0 + x1) / 2 - 0.008, (x0 + x1) / 2 + 0.008, x1]
    edges = sorted(e for e in edges if WX0 <= e <= WX1)
    strip(part, WXF, RAIL0, FRAME_Z, edges, RAIL1, FRAME_Z, one * 0.80, WOOD, wood_uv)
    grain = lambda p: (p[1] / 0.75, p[0] / 0.16)
    # Up in lengths, so none on the screen reaches far past its edge (the
    # cart clips what does, and its grain slides).
    lengths = (RAIL1, SASH_CUT, 1.74, WINDOW_TOP)
    bead, reveal = srgb(196, 128, 74), srgb(150, 88, 50)
    for a, b in zip(edges[:-1], edges[1:]):
        middle = (a + b) / 2
        solid = any(x0 <= middle <= x1 for x0, x1, _ in bars)
        groove = b - a < 0.02
        if not solid:
            # The bead at the foot of the pane, and the head's underside.
            part.quad([(a, RAIL1, FRAME_Z), (b, RAIL1, FRAME_Z), (b, GLASS_Y, GLASS_Z), (a, GLASS_Y, GLASS_Z)], c=bead)
            part.quad([(a, WINDOW_TOP, GLASS_Z), (b, WINDOW_TOP, GLASS_Z), (b, WINDOW_TOP, FRAME_Z), (a, WINDOW_TOP, FRAME_Z)], c=reveal)
        for y0, y1 in zip(lengths[:-1], lengths[1:]):
            if solid:
                part.quad([(a, y0, FRAME_Z), (b, y0, FRAME_Z), (b, y1, FRAME_Z), (a, y1, FRAME_Z)],
                          uv=[grain((x, y)) for x, y in ((a, y0), (b, y0), (b, y1), (a, y1))], c=one * (0.35 if groove else 1), mat=WOOD)
            else:
                # The bars' sides.
                yg = GLASS_Y if y0 == RAIL1 else y0
                for x, out in ((a, 1), (b, -1)):
                    if WX0 < x < WX1:
                        q = [(x, y0, FRAME_Z), (x, yg, GLASS_Z), (x, y1, GLASS_Z), (x, y1, FRAME_Z)]
                        part.quad(q if out > 0 else q[::-1], c=reveal)
    strip(part, edges, WINDOW_TOP, FRAME_Z, WXC, HEAD_TOP, FRAME_Z, one * 0.80, WOOD, wood_uv)
    strip(part, WXC, HEAD_TOP, FRAME_Z, WXC, HEAD_TOP, WALL_Z, WALL)
    strip(part, WXC, HEAD_TOP, WALL_Z, WXC, WALL_TOP, WALL_Z, WALL)
    return part


# The garden's foot is hidden by the window's rail, from every framing in
# REACH: any lower and it would be drawn over the wall, which has no depth.
GARDEN_Y = (0.83, 1.62, 2.30, 3.05)


def garden():
    """Leaves outside, well back; they sway. Self-lit: its colours are final."""
    part = Part()
    z = -2.3
    xs, ys = (-5.2, -3.35, -1.5, 0.05, 1.30, 2.2), GARDEN_Y
    for i in range(len(xs) - 1):
        for j in range(len(ys) - 1):
            q = [(xs[i], ys[j], z), (xs[i + 1], ys[j], z), (xs[i + 1], ys[j + 1], z), (xs[i], ys[j + 1], z)]
            part.quad(q, uv=[(p[0] / 1.5, -p[1] / 0.75) for p in q],
                      c=[np.ones(3) * min(1.0, mix(0.72, 1.0, (p[1] - 0.15) / 1.6)) for p in q], mat=GARDEN)
    return part


GARDEN_MATRIX = np.eye(4)
GARDEN_MATRIX[:3, :3] = rot_y(-90)              # its X axis towards us
GARDEN_MATRIX[:3, 3] = (-1.5, -1.6, -2.3)
GARDEN_SWING, GARDEN_SECONDS = 0.9, 5.6

# ---------------------------------------------------------------------------
# The carpet: where the sun falls on it is worked out as shapes (the panes'
# light on the floor, less the horse's shadow), and the floor's triangles
# are cut along their edges.

PENUMBRA = 0.012
CARPET_LIGHT = srgb(216, 208, 192)


def on_floor(p, y=0.0):
    s = norm(SUN_TO)
    p = np.asarray(p, float)
    t = (p[..., 1] - y) / s[1]
    return np.stack([p[..., 0] - t * s[0], p[..., 2] - t * s[2]], -1)


def polygons(g):
    if g.is_empty:
        return []
    return [q for q in (g.geoms if hasattr(g, "geoms") else [g]) if isinstance(q, Polygon)]


def seen_floor(moves, spare=0.03):
    """The part of the floor that any of these framings ever sees."""
    points = []
    tan = math.tan(math.radians(CAM_YFOV / 2))
    for move in moves:
        view = framed(*move)
        for sway in (-2.6, 0, 2.6):
            for bob in (-0.85, 0.85):
                m = drifted_camera(sway, bob, view)
                for u in np.linspace(-1.02, 1.02, 5):
                    for v in np.linspace(-1.02, 0.9, 25):
                        d = m[:3, :3] @ np.array([u * tan * 4 / 3, v * tan, -1])
                        if d[1] < -1e-3:
                            q = m[:3, 3] - d * m[1, 3] / d[1]
                            if q[2] > WALL_Z - 0.2:
                                points.append((q[0], q[2]))
    hull = MultiPolygon([Point(p).buffer(1e-4) for p in points]).convex_hull.buffer(spare, join_style=2)
    return hull.intersection(sbox(WX0, WALL_Z + 0.024, WX1, 3))


def carpet(shadow_casters, first=False):
    """The floor, as Part-like triangles, and how much sun each corner gets.
    first: only as much as the first framing sees (it lights the room)."""
    edge_z = WALL_Z + 0.024
    visible = seen_floor([(0, 0, 1.0)], 0.0) if first else seen_floor(REACH)
    stations = WXS[1:-1] if first else WXS
    # A simple outline, its wall side broken just as the skirting's foot is.
    front = [p for p in visible.simplify(0.02).exterior.coords[:-1] if p[1] > edge_z + 0.02]
    ring = [(x, edge_z) for x in stations]
    rest = [p for p in Polygon([(stations[0], edge_z), (stations[-1], edge_z)] + front).convex_hull.exterior.coords[:-1] if p[1] > edge_z + 0.02]
    rest.sort(key=lambda p: math.atan2(p[1] - edge_z, p[0] + 0.3))
    ring = ring + rest
    outline = Polygon(ring)
    assert outline.is_valid

    light = []
    for a, b in panes(True):
        corners = [(a, GLASS_Y, GLASS_Z), (b, GLASS_Y, GLASS_Z), (b, WINDOW_TOP, GLASS_Z), (a, WINDOW_TOP, GLASS_Z)]
        light.append(Polygon(on_floor(corners)))
    light = unary_union(light)
    shade = unary_union([Polygon(t).buffer(0.0008) for t in on_floor(shadow_casters) if Polygon(t).area > 1e-7])
    lit = light.difference(shade)
    p = PENUMBRA
    lit = lit.buffer(-0.016).buffer(0.032).buffer(-0.016).simplify(0.010)
    lit = unary_union([q for q in polygons(lit) if q.area > 0.0012])
    lit = unary_union([Polygon(q.exterior, [h for h in q.interiors if Polygon(h).area > 0.0012]) for q in polygons(lit)])
    core = lit.buffer(-p, join_style=2).simplify(0.006)
    outer = lit.buffer(p, join_style=2).simplify(0.006)
    inside = outline.buffer(-0.02)
    core, outer = core.intersection(inside), outer.intersection(outline.buffer(-0.012))

    verts, segs, index = [], [], {}

    def add(q):
        k = (round(q[0], 4), round(q[1], 4))
        if k not in index:
            index[k] = len(verts)
            verts.append(q)
        return index[k]

    def add_ring(coords):
        ids = [add(q) for q in coords]
        for a, b in zip(ids, ids[1:] + ids[:1]):
            if a != b:
                segs.append((a, b))
    add_ring(ring)
    for g in (core, outer):
        for q in polygons(g):
            for r in [q.exterior, *q.interiors]:
                add_ring(list(r.coords)[:-1])
    # A few more, where the horse darkens the carpet round it.
    keep_off = unary_union([core.boundary, outer.boundary]).buffer(0.02) if not core.is_empty else Point(9, 9)
    extra = []
    for side in (-GAUGE - 0.07, -GAUGE, 0.0, GAUGE):
        for z in (-0.45, -0.28, -0.12, 0.04, 0.20, 0.38):
            q = HORSE[:3, :3] @ np.array((side, 0, z)) + HORSE[:3, 3]
            extra.append((q[0], q[2]))
    for x in np.arange(-1.7 - 3 * 0.36, 1.6, 0.36):
        for z in (WALL_Z + 0.09, WALL_Z + 0.25, 0.15, 0.45):
            extra.append((x, z))
    # And along the frame's foot as it's drawn now, to keep the triangles
    # that reach past it short.
    for x in np.arange(-0.6, 1.3, 0.42):
        extra.append((x, 0.86))
    placed = []
    for q in extra:
        pt = Point(q)
        if inside.contains(pt) and not keep_off.contains(pt) and all(math.dist(q, k) > 0.085 for k in placed):
            placed.append(q)
            add(q)
    t = tri_lib.triangulate({"vertices": np.array(verts), "segments": np.array(segs)}, "pYY")
    v = t["vertices"]
    assert len(v) == len(verts), "the carpet's outline was broken: a T-junction"
    sun = np.zeros(len(v))
    grown = core.buffer(0.002)
    for i, q in enumerate(v):
        sun[i] = 1.0 if grown.contains(Point(q)) else 0.0
    rows, suns = [], []
    up = (0, 1, 0)
    for a, b, c in t["triangles"]:
        ids = [a, b, c]
        (ax, az), (bx, bz), (cx, cz) = v[a], v[b], v[c]
        if (bx - ax) * (cz - az) - (bz - az) * (cx - ax) > 0:
            ids = [a, c, b]
        rows.append([[v[k][0], 0, v[k][1], *up, v[k][0] / 0.33, v[k][1] / 0.50, *CARPET_LIGHT, CARPET] for k in ids])
        suns.append([sun[k] for k in ids])
    return np.array(rows), np.array(suns)


# ---------------------------------------------------------------------------
# The light. What each corner sees, by casting rays: the sky through the
# window, the sun if it reaches, and what the rest of the room gives back
# (three bounces). Then graded for the screen.

SUN = np.array([1.0, 0.86, 0.64]) * 1.9
SKY = np.array([1.00, 1.04, 1.06]) * 6.0
LEAVES = np.array([0.62, 0.84, 0.42]) * 3.2


class Rays:
    def __init__(self, triangles):
        self.scene = rtcore_scene.EmbreeScene()
        self.mesh = TriangleMesh(self.scene, np.ascontiguousarray(triangles, np.float32))

    def cast(self, o, d):
        out = self.scene.run(np.ascontiguousarray(o, np.float32), np.ascontiguousarray(d, np.float32), output=1)
        return out["primID"], out["u"], out["v"]

    def first(self, o, d):
        return self.scene.run(np.ascontiguousarray(o, np.float32), np.ascontiguousarray(d, np.float32))


def shell(bars=True):
    """The rest of the room, only for the light: never drawn."""
    part = Part()
    cream, wall = srgb(214, 206, 192), WALL
    x0, x1, z0, z1, h = -3.2, 2.6, WALL_Z, 3.2, 2.5

    def sheet(o, u, v, c, n=4):
        o, u, v = [np.asarray(k, float) for k in (o, u, v)]
        for i in range(n):
            for j in range(n):
                p = [o + u * a / n + v * b / n for a, b in ((i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1))]
                part.quad(p, c=c)
    sheet((x0, h, z0), (x1 - x0, 0, 0), (0, 0, z1 - z0), cream)                 # ceiling
    sheet((x0, 0, z1), (0, h, 0), (x1 - x0, 0, 0), cream)
    sheet((x0, 0, z0), (0, h, 0), (0, 0, z1 - z0), wall)
    sheet((x1, 0, z0), (0, 0, z1 - z0), (0, h, 0), wall)
    sheet((x0, -0.002, z0), (0, 0, z1 - z0), (x1 - x0, 0, 0), CARPET_LIGHT * 0.8)
    gx = panes()
    left, right = gx[0][0], gx[-1][1]
    zz = GLASS_Z
    sheet((x0, WINDOW_TOP, zz), (x1 - x0, 0, 0), (0, h - WINDOW_TOP, 0), cream, 2)
    for a, b in ((x0, left), (right, x1)):
        sheet((a, 0, zz), (b - a, 0, 0), (0, h, 0), wall, 2)
    sheet((left, 0, zz - 0.02), (right - left, 0, 0), (0, GLASS_Y - 0.0, 0), wall, 2)
    for (a, _), (_, b) in zip(gx[1:], gx[:-1]) if bars else ():
        sheet((b, GLASS_Y, zz), (a - b, 0, 0), (0, WINDOW_TOP - GLASS_Y, 0), srgb(150, 88, 50), 1)
    return part.array()


def sky(d):
    """What's through the window, that way."""
    up = smooth(0.15, 0.65, d[:, 1])[:, None]
    return LEAVES * (1 - up) + SKY * up


def hemisphere(n):
    k = np.arange(n) + 0.5
    r = np.sqrt(k / n)
    a = k * math.pi * (3 - math.sqrt(5))
    return np.stack([r * np.cos(a), r * np.sin(a), np.sqrt(1 - r * r)], -1)


def bake(tris, floor_sun, two_sided, lights):
    """Light at each corner of tris (n, 3, 12): linear, before its colour.
    floor_sun: a (n, 3) array, how much sun, or nan where rays decide.
    lights: (n,), the triangles that give light back and get in its way; the
    rest only receive it."""
    around = shell()
    everything = np.concatenate([tris, around])
    n_own = len(tris)
    giving = np.nonzero(np.concatenate([lights, np.ones(len(around), bool)]))[0]
    rays = Rays(everything[giving][..., :3])
    pos, nor = everything[..., :3].reshape(-1, 3), everything[..., 3:6].reshape(-1, 3)
    centre = np.repeat(everything[..., :3].mean(1), 3, 0)
    # Step off the surface, and a little in from the corner.
    inward = centre - pos
    length = np.linalg.norm(inward, axis=1, keepdims=True)
    inward = inward / np.maximum(length, 1e-9) * np.minimum(length * 0.12, 0.006)
    key = np.round(np.concatenate([pos * 1e4, nor * 50], 1)).astype(np.int64)
    _, first, which = np.unique(key, axis=0, return_index=True, return_inverse=True)
    which = which.ravel()
    count = np.bincount(which)[:, None]
    mean_in = np.stack([np.bincount(which, inward[:, k]) for k in range(3)], 1) / count
    p, n = pos[first], norm(nor[first])
    o = p + mean_in + n * 0.0025
    sheet = np.concatenate([two_sided, np.zeros(len(around), bool)])
    is_sheet = np.repeat(sheet, 3)[first]

    # The bars' shadows are cut into the carpet, exactly; elsewhere they'd
    # only blotch the corners they happened to land on, so the sun ignores
    # them there.
    solid = tris[lights & (tris[:, 0, 11] != WOOD)]
    sun_rays = Rays(np.concatenate([solid, shell(False)])[..., :3])
    s = norm(SUN_TO)
    a = norm(np.cross(s, (0, 0, 1)))
    b = np.cross(s, a)
    direct = np.zeros(len(p))
    disc = hemisphere(24)[:, :2] * 0.022
    for dx, dy in disc:
        d = np.broadcast_to(norm(s + dx * a + dy * b), p.shape)
        clear = sun_rays.first(o, d) < 0
        cosine = n @ s
        facing = np.where(is_sheet, np.maximum(cosine, 0) * 0.75 + 0.35 * np.abs(cosine), np.maximum(cosine, 0))
        direct += clear * facing / len(disc)
        if is_sheet.any():
            o2 = p + mean_in - n * 0.0025
            clear2 = sun_rays.first(o2[is_sheet], d[is_sheet]) < 0
            direct[is_sheet] += (clear2 * np.maximum(-cosine[is_sheet], 0) * 0.5) / len(disc)
    if floor_sun is not None:
        given = np.concatenate([floor_sun.reshape(-1), np.full(3 * len(around), np.nan)])[first]
        direct = np.where(np.isnan(given), direct, given * max(s[1], 0))
    sun = direct[:, None] * SUN

    u = norm(np.cross(n, np.where(np.abs(n[:, 1:2]) < 0.9, [[0, 1, 0]], [[1, 0, 0]])))
    v = np.cross(n, u)
    dirs = hemisphere(320)
    albedo = everything[..., 8:11]
    tint = {MANE: 0.55, CARPET: 0.86, WOOD: 0.18, SEAT: 0.2, SWAG: 0.1}
    glow = albedo.copy()
    for m, k in tint.items():
        glow[everything[:, 0, 11] == m] *= k
    glow[everything[:, 0, 11] == WOOD] *= (1.4, 0.8, 0.5)
    hits = []
    for d in dirs:
        w = d[0] * u + d[1] * v + d[2] * n
        hits.append((w, *rays.cast(o, w)))
    total = sun.copy()
    for bounce in range(3):
        corner_light = total[which].reshape(-1, 3, 3)
        sent = corner_light * glow
        gathered = np.zeros_like(total)
        for w, prim, hu, hv in hits:
            hit = prim >= 0
            got = np.empty((len(p), 3))
            got[~hit] = sky(w[~hit])
            q, bu, bv = giving[prim[hit]], hu[hit][:, None], hv[hit][:, None]
            got[hit] = sent[q, 0] * (1 - bu - bv) + sent[q, 1] * bu + sent[q, 2] * bv
            gathered += got / len(dirs)
        total = sun + gathered
    ambient = gathered
    return sun[which].reshape(-1, 3, 3)[:n_own], ambient[which].reshape(-1, 3, 3)[:n_own]


FILL = np.array([1.00, 0.94, 0.88]) * 0.42
FILL_FROM = np.array([-0.60, 0.55, 0.58])
EXPOSURE = 1.05


def grade(albedo, sun, ambient, normals, sheen, fill_share):
    """Light and colour to what's stored: a soft fill from our side, then a
    shoulder so the sunlit parts keep their colour."""
    facing = (0.5 + 0.5 * (normals @ norm(FILL_FROM)))[..., None] ** 1.6
    # The fill follows the room's own light, so corners stay dark.
    near = ambient.mean(-1, keepdims=True)
    fill = FILL * (0.12 + 1.0 * facing) * np.clip(near / 0.35, 0.15, 1.2)
    fill = fill * fill_share[:, None, None]
    x = np.maximum(albedo * (sun + ambient + fill) + sheen, 1e-6) * EXPOSURE
    knee = 0.55

    def shoulder(v):
        return np.where(v < knee, v, knee + (1 - knee) * (1 - np.exp(-(v - knee) / (1 - knee))))
    top = x.max(-1, keepdims=True)
    return 0.7 * x * shoulder(top) / top + 0.3 * shoulder(x)


GLOSS = {HIDE: 0.050, PLAIN: 0.022, SWAG: 0.030, SEAT: 0.020}


def reflections(tris, mover):
    """The window's shine on paint and rubber, as seen from where the camera
    stands. It hardly moves, so its reflections can be kept too."""
    rays = Rays(np.concatenate([tris, shell()])[..., :3])
    p, n = tris[..., :3].reshape(-1, 3), tris[..., 3:6].reshape(-1, 3)
    gloss = np.repeat([GLOSS.get(int(round(m)), 0) for m in tris[:, 0, 11]], 3) * np.repeat(mover == 1, 3)
    out = np.zeros_like(p)
    pick = gloss > 0
    v = norm(CAMERA[:3, 3] - p[pick])
    m = n[pick]
    r = 2 * (m * v).sum(1, keepdims=True) * m - v
    a = norm(np.cross(r, (0.3, 1, 0.2)))
    b = np.cross(r, a)
    for x, y in hemisphere(40)[:, :2] * 0.34:
        d = norm(r + x * a + y * b)
        clear = (rays.first(p[pick] + m * 0.004, d) < 0) & ((d * m).sum(1) > 0)
        out[pick] += clear[:, None] * np.array([0.92, 1.0, 1.04]) * 4.5 / 40
    out *= gloss[:, None] * 2.0
    return out.reshape(-1, 3, 3)


# ---------------------------------------------------------------------------
# What's never seen is left out: rays from the camera at every extreme of its
# drift and of the rocking, and any triangle none of them meets is dropped.


def pose(points, matrix, degrees, roll):
    """Points (world, at rest) of a mover turned as the title turns it."""
    inverse = np.linalg.inv(matrix)
    local = points @ inverse[:3, :3].T + inverse[:3, 3]
    local = local @ rot_x(degrees).T + (0, 0, roll * math.radians(degrees))
    return local @ matrix[:3, :3].T + matrix[:3, 3]


HORSE_NODE = HORSE.copy()
HORSE_NODE[:3, 3] = HORSE_AT + (0, ROCKER_R, 0)


def seen(horse_tris, fine=True):
    """The horse's triangles that show. Turning the camera where it stands
    (a framing's pan and tilt) shows nothing new; pulling it back does."""
    tan = math.tan(math.radians(CAM_YFOV / 2))
    keep = np.zeros(len(horse_tris), bool)
    swung = SWING_DEGREES * 1.05
    swings = (-PUSHED, -10, -7, -swung, -0.5 * swung, 0, 0.5 * swung, swung, 7, 10, PUSHED) if fine else (-PUSHED, -swung, 0, swung, PUSHED)
    sways = (-2.6, -1.3, 0, 1.3, 2.6) if fine else (-2.5, 0, 2.5)
    k = 0
    for swing in swings:
        rays = Rays(pose(horse_tris[..., :3], HORSE_NODE, swing, ROCKER_R))
        usual = abs(swing) <= swung
        for dolly in (1.0, 1.15, 1.32) if usual else (1.0, 1.32):
            for sway in sways if usual else sways[::2]:
                for bob in (-0.85, 0, 0.85) if fine and usual else (0,):
                    m = drifted_camera(sway, bob, framed(dolly=dolly))
                    k += 1
                    jx, jy = (k * 0.618) % 1, (k * 0.755) % 1
                    n = 2
                    # A little wider than the screen, for the pushed horse.
                    x = ((np.arange(400 * n) + jx) / n - 200) / 120 * tan
                    y = (150 - (np.arange(300 * n) + jy) / n) / 120 * tan
                    gx, gy = np.meshgrid(x, y)
                    d = np.stack([gx.ravel(), gy.ravel(), -np.ones(gx.size)], -1) @ m[:3, :3].T
                    hit = rays.first(np.broadcast_to(m[:3, 3], d.shape).copy(), d)
                    keep[np.unique(hit[hit >= 0])] = True
    return keep


# ---------------------------------------------------------------------------
# The file


class Glb:
    def __init__(self):
        self.binary = bytearray()
        self.json = {"asset": {"version": "2.0", "generator": "hobby_horse.py"}, "scene": 0, "scenes": [{}], "nodes": [],
                     "meshes": [], "materials": [], "accessors": [], "bufferViews": [], "textures": [], "images": [],
                     "samplers": [], "cameras": []}

    def view(self, data, target=None):
        while len(self.binary) % 4:
            self.binary.append(0)
        v = {"buffer": 0, "byteOffset": len(self.binary), "byteLength": len(data)}
        if target:
            v["target"] = target
        self.binary += data
        self.json["bufferViews"].append(v)
        return len(self.json["bufferViews"]) - 1

    def accessor(self, a, kind, component, target):
        a = np.asarray(a, {5126: np.float32, 5123: np.uint16}[component])
        out = {"bufferView": self.view(a.tobytes(), target), "componentType": component, "count": len(a), "type": kind}
        if target == 34962 and kind == "VEC3":
            out["min"], out["max"] = a.min(0).tolist(), a.max(0).tolist()
        self.json["accessors"].append(out)
        return len(self.json["accessors"]) - 1

    def write(self, path):
        js = {k: v for k, v in self.json.items() if v != []}
        while len(self.binary) % 4:
            self.binary.append(0)
        js["buffers"] = [{"byteLength": len(self.binary)}]
        text = json.dumps(js, separators=(",", ":")).encode()
        text += b" " * (-len(text) % 4)
        total = 12 + 8 + len(text) + 8 + len(self.binary)
        with open(path, "wb") as f:
            f.write(struct.pack("<III", 0x46546C67, 2, total))
            f.write(struct.pack("<II", len(text), 0x4E4F534A) + text)
            f.write(struct.pack("<II", len(self.binary), 0x004E4942) + bytes(self.binary))


WRAPS = {"clamp": 33071, "repeat": 10497, "mirror": 33648}


def quaternion(m):
    r = m[:3, :3]
    w = math.sqrt(max(0, 1 + r[0, 0] + r[1, 1] + r[2, 2])) / 2
    if w > 1e-3:
        return [float(v) for v in ((r[2, 1] - r[1, 2]) / (4 * w), (r[0, 2] - r[2, 0]) / (4 * w), (r[1, 0] - r[0, 1]) / (4 * w), w)]
    raise ValueError("a half turn")


def export(path, tris, section, colours):
    g = Glb()
    js = g.json
    material_of = {}
    for mat in sorted(set(tris[:, 0, 11].round().astype(int))):
        entry = {"name": MATERIALS[mat], "doubleSided": True, "pbrMetallicRoughness": {"metallicFactor": 0, "roughnessFactor": 1}}
        if mat in TEXTURES:
            im, ws, wt = TEXTURES[mat]()
            data = io.BytesIO()
            im.save(data, "PNG", bits=4 if im.mode == "P" else 8)
            js["images"].append({"bufferView": g.view(data.getvalue()), "mimeType": "image/png", "name": MATERIALS[mat]})
            js["samplers"].append({"magFilter": 9729, "minFilter": 9729, "wrapS": WRAPS[ws], "wrapT": WRAPS[wt]})
            js["textures"].append({"source": len(js["images"]) - 1, "sampler": len(js["samplers"]) - 1})
            entry["pbrMetallicRoughness"]["baseColorTexture"] = {"index": len(js["textures"]) - 1}
        js["materials"].append(entry)
        material_of[mat] = len(js["materials"]) - 1

    def add_mesh(name, which, matrix):
        """The triangles picked out, a primitive for each material."""
        inverse = np.linalg.inv(matrix)
        primitives = []
        for mat in material_of:
            pick = which & (tris[:, 0, 11].round().astype(int) == mat)
            if not pick.any():
                continue
            p = tris[pick][..., :3].reshape(-1, 3) @ inverse[:3, :3].T + inverse[:3, 3]
            uv, c = tris[pick][..., 6:8].reshape(-1, 2), colours[pick].reshape(-1, 3)
            if mat in TEXTURES:
                # Whole repeats off, to keep the coordinates near nought.
                ws, wt = TEXTURES[mat]()[1:]
                whole = np.array([{"clamp": 0, "repeat": 1, "mirror": 2}[k] for k in (ws, wt)])
                uv = uv - np.floor(uv.min(0) / np.maximum(whole, 1)) * whole
            key = np.round(np.concatenate([p * 1e5, c * 2000] + ([uv * 4000] if mat in TEXTURES else []), 1)).astype(np.int64)
            _, first, index = np.unique(key, axis=0, return_index=True, return_inverse=True)
            attributes = {"POSITION": g.accessor(p[first], "VEC3", 5126, 34962), "COLOR_0": g.accessor(np.clip(c[first], 0, 1), "VEC3", 5126, 34962)}
            if mat in TEXTURES:
                attributes["TEXCOORD_0"] = g.accessor(uv[first], "VEC2", 5126, 34962)
            primitives.append({"attributes": attributes, "indices": g.accessor(index.ravel(), "SCALAR", 5123, 34963),
                               "material": material_of[mat], "mode": 4})
        js["meshes"].append({"name": name, "primitives": primitives})
        node = {"name": name, "mesh": len(js["meshes"]) - 1}
        if not np.allclose(matrix, np.eye(4)):
            node["translation"] = [float(v) for v in matrix[:3, 3]]
            node["rotation"] = quaternion(matrix)
        js["nodes"].append(node)
        return node

    # In the order they're drawn: the background first, later over earlier.
    js["nodes"].append({"name": "room", "extras": {"background": True}, "children": [1, 2, 3, 4]})
    for name in ("carpet", "wall", "board", "clock", "window"):
        add_mesh(name, section == SECTIONS.index(name), np.eye(4))
    add_mesh("horse", section == SECTIONS.index("horse"), HORSE_NODE)["extras"] = {"behaviors": [
        {"kind": "rock", "degrees": SWING_DEGREES, "seconds": SWING_SECONDS, "radius": ROCKER_R}]}
    add_mesh("garden", section == SECTIONS.index("garden"), GARDEN_MATRIX)["extras"] = {"behaviors": [
        {"kind": "swing", "degrees": GARDEN_SWING, "seconds": GARDEN_SECONDS}]}
    js["cameras"].append({"type": "perspective", "perspective": {
        "yfov": math.radians(CAM_YFOV), "aspectRatio": 4 / 3, "znear": 0.1, "zfar": 12.0}})
    js["nodes"].append({"name": "camera", "camera": 0, "translation": [float(v) for v in CAMERA[:3, 3]], "rotation": quaternion(CAMERA)})
    js["nodes"].append({"name": "focus", "translation": list(FOCUS)})
    js["scenes"][0] = {"name": "hobby-horse", "nodes": [0, *range(5, len(js["nodes"]))], "extras": {"background": "3a2018"}}
    g.write(path)


def to_world(a):
    a = a.copy()
    a[..., :3] = a[..., :3] @ HORSE[:3, :3].T + HORSE[:3, 3]
    a[..., 3:6] = a[..., 3:6] @ HORSE[:3, :3].T
    return a


SECTIONS = ["carpet", "wall", "board", "clock", "window", "horse", "garden"]


def build(fine=True):
    """Every triangle that's kept, its section (SECTIONS) and its colours."""
    solid, petals = horse()
    solid, petals = to_world(solid), to_world(np.concatenate(petals))
    casters = np.concatenate([solid, petals])[..., :3]
    floor, floor_sun = carpet(casters)
    pieces = [floor, walls().array(), board().array(), clock().array(), window().array(), np.concatenate([solid, petals]), garden().array()]
    tris = np.concatenate(pieces)
    section = np.repeat(np.arange(len(pieces)), [len(p) for p in pieces])
    is_horse = section == SECTIONS.index("horse")
    mover = np.where(is_horse, 1, np.where(section == SECTIONS.index("garden"), 2, 0))
    sheets = np.zeros(len(tris), bool)
    start = np.nonzero(is_horse)[0][0] + len(solid)
    sheets[start:start + len(petals)] = True
    suns = np.full((len(tris), 3), np.nan)
    suns[:len(floor)] = floor_sun

    # The horse's hidden backs are found by looking; the room is made
    # without any but a few edges that face away from every camera.
    keep = np.ones(len(tris), bool)
    keep[is_horse] = seen(tris[is_horse], fine)
    eyes = np.array([drifted_camera(sway, bob, framed(*move))[:3, 3] for move in REACH for sway in (-2.6, 2.6) for bob in (-0.85, 0.85)])
    corner, out = tris[..., 0, :3], np.cross(tris[:, 1, :3] - tris[:, 0, :3], tris[:, 2, :3] - tris[:, 0, :3])
    faces = ((eyes[None] - corner[:, None]) * out[:, None]).sum(-1).max(1) > 0
    keep &= is_horse | faces
    lit = mover != 2
    # The light is worked out in the room as it was when the set ended at the
    # frame, so that how far it runs on now changes nothing in it.
    lamp, lamp_sun = carpet(casters, first=True)
    above = tris[lit][..., 1].min(1) > SASH_CUT - 1e-6         # the bars' upper lengths, which it didn't have
    lights = np.concatenate([(section[lit] != 0) & ~(above & (section[lit] == SECTIONS.index("window"))), np.ones(len(lamp), bool)])
    sun, ambient = bake(np.concatenate([tris[lit], lamp]), np.concatenate([suns[lit], lamp_sun]),
                        np.concatenate([sheets[lit], np.zeros(len(lamp), bool)]), lights)
    sun, ambient = sun[:lit.sum()], ambient[:lit.sum()]
    colours = tris[..., 8:11].copy()
    view = norm(CAMERA[:3, 3] - np.array(FOCUS))
    normals = tris[lit][..., 3:6].copy()
    facing = np.sign((normals * view).sum(-1, keepdims=True))
    normals = np.where(sheets[lit][:, None, None], normals * facing, normals)
    sheen = reflections(tris[lit], mover[lit])
    share = np.where(mover[lit] == 1, 1.15, 0.85)
    share[tris[lit][:, 0, 11] == CARPET] = 0.10
    share[sheets[lit]] = 1.6
    colours[lit] = grade(tris[lit][..., 8:11], sun, ambient, normals, sheen, share)
    print(f"{len(tris)} triangles made, {keep.sum()} kept: "
          + ", ".join(f"{name} {(keep & (section == k)).sum()}" for k, name in enumerate(SECTIONS))
          + f" (petals {keep[start:start + len(petals)].sum()} of the horse)")
    # The seat's glare is painted on: rays would catch it only where the
    # mane happened to leave corners.
    p, n = np.concatenate([solid, petals])[..., :3], tris[mover == 1][..., 3:6]
    local = (p - HORSE[:3, 3]) @ HORSE[:3, :3]
    pan = (np.abs(local[..., 1] - SEAT_Y) < 1e-4) & (n[..., 1] > 0.99) & (local[..., 2] > SEAT_Z0) & (local[..., 2] < SEAT_Z1 + 1e-4)
    pan &= pan.all(1, keepdims=True)
    x, z = local[..., 0], local[..., 2]
    glare = smooth(SEAT_W / 2, SEAT_W / 2 - 0.013, np.abs(x)) * mix(1.0, 0.62, smooth(-0.13, 0.02, z))
    paint = mix(srgb(150, 44, 42)[None, None], srgb(255, 236, 224)[None, None], glare[..., None])
    where = np.nonzero(mover == 1)[0]
    painted = colours[where]
    painted[pan] = paint[pan]
    colours[where] = painted
    return tris[keep], section[keep], colours[keep]


if __name__ == "__main__":
    export(OUT, *build(not QUICK))
    print(f"wrote {OUT}")
