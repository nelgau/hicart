#!/usr/bin/env python3
"""The chair: a scene for the title screen.

    chair_scene.py OUT.glb

Builds the whole scene from the numbers in this file: the chair, the
character folded over it, the painted backdrop, their textures and their
light. Needs numpy, scipy, Pillow, manifold3d and embreex:

    pip install numpy scipy pillow manifold3d embreex

How it goes:
  1. Everything is modelled as closed solids, in the chair's own axes
     (metres, +Y up, the chair facing +Z). The limbs are rings traced over
     the reference photo: each is two pixels of it (the limb's two sides)
     and a depth from the camera the photo was taken with (PHOTO_CAMERA).
  2. The solids are joined into one (a boolean union) with the floor, so
     whatever touches shares its vertices, nothing passes through anything,
     and what's buried is gone.
  3. The light is baked: a soft key and a sky, and one bounce.
  4. The raised boot is brought a little nearer along the camera's line of
     sight, so it can turn clear of the chair (`nearer`).
  5. What the camera never sees is left out: never, anywhere in its drift,
     with the boots and laces turned up to 16 degrees and the scene reframed.
"""
import json
import math
import struct
import sys
import zlib

import numpy as np
import manifold3d as m3
from embreex import rtcore_scene
from embreex.mesh_construction import TriangleMesh
from PIL import Image, ImageDraw

norm = lambda v: np.asarray(v, float) / np.linalg.norm(v)
V3 = lambda *a: np.array(a, float)

# ---------------------------------------------------------------------------
# The photo's camera, solved from the chair's corners: focal length in the
# photo's pixels, yaw, pitch, roll, distance, and the shift of its target.
PHOTO_W, PHOTO_H = 1206, 1496
PHOTO_CAMERA = (2932.23, 0.43048, 0.32810, 0.01002, 3.53639, -0.08046, 0.11436)


def photo_camera():
    f, yaw, pitch, roll, dist, tx, ty = PHOTO_CAMERA
    cy, sy, cp, sp = math.cos(yaw), math.sin(yaw), math.cos(pitch), math.sin(pitch)
    fwd = V3(-sy * cp, -sp, -cy * cp)
    right = V3(cy, 0, -sy)
    up = np.cross(right, fwd)
    cr, sr = math.cos(roll), math.sin(roll)
    r2, u2 = right * cr + up * sr, up * cr - right * sr
    return f, V3(0, .4, 0) - fwd * dist + right * tx + up * ty, r2, u2, fwd


PF, PPOS, PR, PU, PFW = photo_camera()


def px(x, y, depth):
    """The point the photo shows at (x, y), at this depth."""
    return PPOS + (PFW + PR * (x - PHOTO_W / 2) / PF - PU * (y - PHOTO_H / 2) / PF) * depth


def photo_xy(p):
    d = np.asarray(p, float) - PPOS
    z = d @ PFW
    return np.stack([PHOTO_W / 2 + PF * (d @ PR) / z, PHOTO_H / 2 - PF * (d @ PU) / z], -1), z


# ---------------------------------------------------------------------------
# Solids

def srgb(h):
    h = h.lstrip('#')
    return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], float) / 255


to_linear = lambda c: np.where(np.asarray(c) <= .04045, np.asarray(c) / 12.92, ((np.asarray(c) + .055) / 1.055) ** 2.4)
to_srgb = lambda c: np.where(np.clip(c, 0, 1) <= .0031308, np.clip(c, 0, 1) * 12.92, 1.055 * np.clip(c, 1e-9, 1) ** (1 / 2.4) - .055)


class Solid:
    """A closed mesh: vertices, triangles, a colour (sRGB) for each corner."""

    def __init__(self, material, crease=50, group='still'):
        self.material, self.crease, self.group = material, crease, group
        self.v, self.f, self.c = [], [], []

    def add(self, points):
        n = len(self.v)
        self.v.extend(np.asarray(p, float) for p in points)
        return list(range(n, len(self.v)))

    def tri(self, a, b, c, col):
        col = np.asarray(col, float)
        self.f.append((a, b, c))
        self.c.append(np.broadcast_to(col, (3, 3)).copy() if col.ndim == 1 else col)

    def quad(self, a, b, c, d, col, flip=False):
        cols = np.asarray(col, float)
        if cols.ndim == 1:
            cols = np.broadcast_to(cols, (4, 3))
        # Split along the shorter diagonal: rounder forms.
        d1 = np.linalg.norm(self.v[a] - self.v[c])
        d2 = np.linalg.norm(self.v[b] - self.v[d])
        if (d1 <= d2) != flip:
            self.tri(a, b, c, cols[[0, 1, 2]]); self.tri(a, c, d, cols[[0, 2, 3]])
        else:
            self.tri(a, b, d, cols[[0, 1, 3]]); self.tri(b, c, d, cols[[1, 2, 3]])

    def loft(self, rings, colours, cap=(None, None)):
        """Rings of the same number of points, joined; colours: one a strip,
        or a pair (from, to); the ends closed with a fan."""
        ids = [self.add(r) for r in rings]
        n = len(rings[0])
        if not isinstance(colours, list):
            colours = [colours] * (len(rings) - 1)
        for i in range(len(rings) - 1):
            col = colours[i]
            c0, c1 = col if isinstance(col, tuple) else (col, col)
            for k in range(n):
                j = (k + 1) % n
                self.quad(ids[i][k], ids[i][j], ids[i + 1][j], ids[i + 1][k], np.array([c0, c0, c1, c1]))
        for end, ring, col in ((0, ids[0], cap[0]), (1, ids[-1], cap[1])):
            if col is None:
                col = colours[0] if end == 0 else colours[-1]
                if isinstance(col, tuple):
                    col = col[0] if end == 0 else col[1]
            for k in range(1, n - 1):
                a, b, c = ring[0], ring[k], ring[k + 1]
                self.tri(*((a, c, b) if end == 0 else (a, b, c)), col)
        return ids

    def manifold(self):
        v, f, c = np.array(self.v), np.array(self.f), np.array(self.c)
        vol = np.einsum('ij,ij->i', v[f[:, 0]], np.cross(v[f[:, 1]], v[f[:, 2]])).sum()
        if vol < 0:
            f, c = f[:, ::-1], c[:, ::-1]
        cr = np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]])
        fn = cr / np.maximum(np.linalg.norm(cr, axis=1), 1e-12)[:, None]
        around = [[] for _ in v]
        for t, tri in enumerate(f):
            for a in tri:
                around[a].append(t)
        lim = math.cos(math.radians(self.crease))
        out, index, tris, frm, to = [], {}, [], [], []
        first = {}
        for t, tri in enumerate(f):
            row = []
            for k, a in enumerate(tri):
                near = [s for s in around[a] if fn[s] @ fn[t] > lim]
                nn = norm(cr[near].sum(0) + 1e-15)
                key = (a,) + tuple(np.round(nn, 3)) + tuple(np.round(c[t, k], 3))
                if key not in index:
                    index[key] = len(out)
                    out.append(np.concatenate([v[a], nn, c[t, k]]))
                    if a in first:
                        frm.append(index[key]); to.append(first[a])
                    else:
                        first[a] = index[key]
                row.append(index[key])
            tris.append(row)
        mesh = m3.Mesh(np.array(out, np.float32), np.array(tris, np.uint32),
                       np.array(frm, np.uint32), np.array(to, np.uint32))
        m = m3.Manifold(mesh)
        if m.status() != m3.Error.NoError:
            raise SystemExit(f'{self.material}: {m.status()}')
        return m.as_original()


def ellipse(c, a, l, n, power=2.0, phase=0.0):
    """n points round c: a and l are its half axes, as vectors."""
    t = 2 * np.pi * np.arange(n) / n + phase
    cs, sn = np.cos(t), np.sin(t)
    p = 2 / power
    return [c + a * np.sign(x) * abs(x) ** p + l * np.sign(y) * abs(y) ** p for x, y in zip(cs, sn)]


def tangents(centres):
    c = np.array(centres)
    t = np.gradient(c, axis=0)
    return t / np.linalg.norm(t, axis=1)[:, None]


def traced(table, n, power=2.0):
    """Rings from the photo: each row is (x1, y1, x2, y2, depth, ratio): the
    limb's two sides there, how deep, and how thick it is that way."""
    mid = [px((r[0] + r[2]) / 2, (r[1] + r[3]) / 2, r[4]) for r in table]
    tan = tangents(mid)
    rings = []
    for r, c, t in zip(table, mid, tan):
        a = (px(r[0], r[1], r[4]) - px(r[2], r[3], r[4])) / 2
        l = norm(np.cross(t, a)) * np.linalg.norm(a) * r[5]
        rings.append(ellipse(c, a, l, n, power))
    return rings


def framed(table, n, power=2.0, phase=0.0):
    """Rings from places in space: (centre, sideways, half width, half thickness)."""
    tan = tangents([r[0] for r in table])
    rings = []
    for (c, lat, rl, rt), t in zip(table, tan):
        lat = np.asarray(lat, float)
        lat = norm(lat - t * (lat @ t))
        rings.append(ellipse(np.asarray(c, float), lat * rl, np.cross(t, lat) * rt, n, power, phase))
    return rings


def pipe(path, radius, n=6, phase=0.0, up=(0, 0, 1)):
    """Rings along a path, turned as little as they can be."""
    path = [np.asarray(p, float) for p in path]
    tan = tangents(path)
    radius = radius if hasattr(radius, '__len__') else [radius] * len(path)
    a = np.asarray(up, float)
    rings = []
    for p, t, r in zip(path, tan, radius):
        a = norm(a - t * (a @ t))
        rings.append(ellipse(p, a * r, np.cross(t, a) * r, n, 2, phase))
    return rings


solids = []


def solid(*args, **kw):
    s = Solid(*args, **kw)
    solids.append(s)
    return s

# ---------------------------------------------------------------------------
# Colours (sRGB): before the light

WHITE, RUBBER = srgb('f2eff0'), srgb('b9b6ae')
JEANS, JEANS_IN = srgb('3b3b46'), srgb('24242b')
DENIM, DENIM_IN = srgb('86adc4'), srgb('5b7f97')
BLACK = srgb('1c1c22')
JACKET = srgb('2a2d4a')
SKIN, SKIN_WARM = srgb('e6b199'), srgb('d88f78')
HAIR = srgb('3b2a22')
SOCK, SOCK2 = srgb('566099'), srgb('444c80')
RED = srgb('c9232d')
STRAP = srgb('96502f')
LEATHER = srgb('363a44')


# ---------------------------------------------------------------------------
# The chair

SEAT_W, SEAT_FRONT, SEAT_BACK = .365, .194, -.176
SEAT_YF, SEAT_YB = .4536, .4287
FOOT_F, FOOT_B = (.1573, .1997), (.2195, -.2773)
PIPE = .0128


def seat_y(z):
    return SEAT_YB + (SEAT_YF - SEAT_YB) * (z - SEAT_BACK) / (SEAT_FRONT - SEAT_BACK)


def rounded_rect(hx, z0, z1, r, y, steps=2, sides=(1, 1, 1, 1)):
    """A rounded rectangle, seen from above; the sides cut in `sides` parts."""
    out = []
    corners = [(hx - r, z1 - r, 0), (-hx + r, z1 - r, 90), (-hx + r, z0 + r, 180), (hx - r, z0 + r, 270)]
    for k, (cx, cz, a0) in enumerate(corners):
        for s in range(steps + 1):
            a = math.radians(a0 + 90 * s / steps)
            out.append((cx + r * math.cos(a), cz + r * math.sin(a)))
        nx, nz, a1 = corners[(k + 1) % 4]
        a = math.radians(a0 + 90)
        p, q = np.array(out[-1]), np.array((nx + r * math.cos(a), nz + r * math.sin(a)))
        for s in range(1, sides[k]):
            out.append(tuple(p + (q - p) * s / sides[k]))
    return [V3(x, (y(z) if callable(y) else y), z) for x, z in out]


def make_chair():
    s = solid('seat', crease=60)
    # The seat: a rim, a rounded edge, a dish.
    sides = (4, 3, 3, 3)
    grow = lambda d, y: rounded_rect(SEAT_W / 2 - d, SEAT_BACK + d, SEAT_FRONT - d, .042 - d * .6, lambda z: seat_y(z) + y, 2, sides)
    rings = [grow(.006, -.034), grow(0, -.030), grow(0, -.006), grow(.007, 0.0)]
    inner = rounded_rect(SEAT_W / 2 - .055, SEAT_BACK + .055, SEAT_FRONT - .055, .02, lambda z: seat_y(z) - .003, 2, sides)
    s.loft(rings + [inner], WHITE)

    # The front legs, bent in under the seat.
    for x in (-1, 1):
        fx, fz = FOOT_F
        s = solid('frame', crease=70)
        path = [(x * fx, -.01, fz), (x * fx, .016, fz), (x * fx, .02, fz), (x * fx * .995, .20, fz - .004),
                (x * (fx - .002), .385, fz - .012), (x * (fx - .018), .43, fz - .022)]
        s.loft(pipe(path, [.0165, .0165, PIPE, PIPE, PIPE, PIPE], 6, .3), [RUBBER, RUBBER, WHITE, WHITE, WHITE])

    # The back legs, which run on up round the backrest in one pipe.
    bx, bz = FOOT_B
    half = [(bx, -.01, bz), (bx, .016, bz), (bx - .0005, .02, bz + .001), (.211, .22, -.232), (.2025, .40, -.1865),
            (.2016, .46, -.186), (.2016, .60, -.210), (.2022, .73, -.240)]
    corner = [(.2015, .795, -.2565), (.190, .840, -.268), (.160, .868, -.276), (.115, .8775, -.2805)]
    right = half + corner
    left = [(-x, y, z) for x, y, z in reversed(right)]
    path = right + left
    r = [.0165, .0165] + [PIPE] * (len(path) - 4) + [.0165, .0165]
    cols = [RUBBER, RUBBER] + [WHITE] * (len(path) - 5) + [RUBBER, RUBBER]
    s = solid('frame', crease=70)
    s.loft(pipe(path, r, 6, .5), cols)

    # The brackets from the seat to the back legs.
    for x in (-1, 1):
        s = solid('seat', crease=30)
        a = [V3(x * .165, y, z) for y, z in ((.402, -.170), (.402, -.128), (.420, -.128), (.420, -.170))]
        b = [V3(x * .2015, y, z) for y, z in ((.404, -.196), (.404, -.178), (.420, -.178), (.420, -.196))]
        s.loft([a, b], WHITE)

    # The backrest: a sheet, bent, its edges in the pipe.
    s = solid('backrest', crease=40)
    rows = []
    lean = lambda y: -.2105 - (y - .60) * .245
    # x at the pipe's middle for each height; the bottom edge a little bowed
    stations = [(.700, .2018), (.784, .2012), (.838, .188), (.866, .150)]
    cols_x = np.linspace(-1, 1, 7)
    front, back = [], []
    for y, hx in stations:
        for side, store in ((0, front), (1, back)):
            row = []
            for u in cols_x:
                bow = .020 * (1 - u * u)
                yy = y + (0 if y > .701 else -.004 * (1 - u * u))
                row.append(V3(u * hx, yy, lean(y) - bow - side * .007))
            store.append(row)
    grid = [[s.add([p])[0] for p in row] for row in front]
    gridb = [[s.add([p])[0] for p in row] for row in back]
    m, n = len(grid), len(cols_x)
    for i in range(m - 1):
        for j in range(n - 1):
            s.quad(grid[i][j], grid[i][j + 1], grid[i + 1][j + 1], grid[i + 1][j], WHITE)
            s.quad(gridb[i][j + 1], gridb[i][j], gridb[i + 1][j], gridb[i + 1][j + 1], WHITE)
    loop = [(0, j) for j in range(n)] + [(i, n - 1) for i in range(1, m)] + [(m - 1, j) for j in range(n - 2, -1, -1)] + [(i, 0) for i in range(m - 2, 0, -1)]
    for (a, b), (c, d) in zip(loop, loop[1:] + loop[:1]):
        s.quad(grid[c][d], grid[a][b], gridb[a][b], gridb[c][d], WHITE)

    # Under it, the open back: in the photo the pink never got in there, so
    # it's still green. A sheet of that green, from pipe to pipe.
    s = solid('green', crease=30)
    rows = []
    for y in (.52, .61, .703):
        z = lean(y) - .004
        rows.append([V3(-.2016, y, z), V3(.2016, y, z), V3(.2016, y, z - .006), V3(-.2016, y, z - .006)])
    s.loft(rows, srgb('45a062'))


# ---------------------------------------------------------------------------
# The legs, traced: near one along the seat, far one up over the back

NEAR_LEG = [  # x1 y1 x2 y2 depth thickness
    (366, 559, 304, 640, 3.050, .92),
    (425, 597, 347, 673, 3.110, .92),
    (482, 633, 396, 712, 3.170, .92),
    (530, 670, 440, 762, 3.230, .90),
    (552, 700, 478, 802, 3.280, .90),
    (559, 713, 494, 836, 3.320, .92),
    (567, 717, 532, 853, 3.350, .92),
    (586, 711, 584, 853, 3.385, .92),
    (640, 690, 645, 846, 3.430, .92),
    (740, 645, 754, 829, 3.525, .92),
    (826, 604, 848, 801, 3.665, .70),
    (866, 640, 862, 797, 3.770, .62),
]
FAR_LEG = [
    (656, 336, 694, 402, 3.530, .92),
    (616, 359, 664, 444, 3.495, .92),
    (565, 386, 620, 483, 3.460, .92),
    (500, 407, 562, 487, 3.400, .92),
    (452, 432, 546, 482, 3.350, .92),
    (428, 460, 543, 482, 3.330, .92),
    (429, 497, 546, 485, 3.330, .92),
    (454, 532, 560, 487, 3.350, .92),
    (505, 580, 618, 498, 3.390, .92),
    (572, 632, 688, 526, 3.460, .92),
    (640, 684, 757, 540, 3.540, .92),
    (735, 660, 822, 566, 3.640, .90),
]


def make_legs():
    for name, table in (('near', NEAR_LEG), ('far', FAR_LEG)):
        s = solid('jeans', crease=75)
        rings = traced(table, 10)
        # The hem: turned in, so the leg is open round the sock.
        c = np.mean(rings[0], 0)
        t = norm(np.mean(rings[1], 0) - c)
        lip = [c + (p - c) * .80 for p in rings[0]]
        deep = [c + (p - c) * .74 + t * .02 for p in rings[0]]
        s.loft([deep, lip] + rings, [JEANS_IN * .6, JEANS_IN] + [JEANS] * (len(rings) - 1))

    # The seat of the trousers: from inside both thighs to the waistband.
    s = solid('jeans', crease=75)
    s.loft(framed(PELVIS, 10), JEANS)


PELVIS = [  # centre, sideways (to his far side), half width, half thickness
    ((.030, .590, -.100), (-.30, .92, -.15), .085, .065),
    ((.052, .583, -.160), (-.30, .92, -.15), .122, .090),
    ((.066, .568, -.218), (-.30, .92, -.20), .138, .096),
    ((.094, .545, -.276), (-.30, .90, -.28), .135, .102),
    ((.126, .515, -.328), (-.25, .85, -.40), .122, .098),
]
WAIST = [
    ((.120, .530, -.300), (-.25, .87, -.36), .105, .085),
    ((.136, .505, -.343), (-.23, .84, -.42), .113, .091),
    ((.142, .488, -.362), (-.22, .82, -.46), .112, .090),
    ((.150, .445, -.400), (-.15, .74, -.60), .112, .092),
    ((.150, .400, -.420), (-.10, .66, -.70), .105, .086),
]
SHIRT = [
    ((.145, .390, -.425), (-.10, .66, -.70), .108, .088),
    ((.143, .452, -.400), (-.18, .76, -.55), .130, .100),
    ((.143, .456, -.398), (-.18, .76, -.55), .144, .113),
    ((.105, .380, -.440), (-.10, .62, -.75), .146, .106),
    ((.062, .290, -.455), (.02, .42, -.88), .150, .108),
    ((.015, .222, -.445), (.10, .22, -.95), .160, .110),
    ((-.035, .178, -.428), (.13, .08, -.98), .170, .112),
    ((-.090, .150, -.406), (.15, .02, -.98), .172, .108),
    ((-.165, .138, -.385), (.16, .00, -.98), .135, .092),
    ((-.222, .130, -.365), (.18, .00, -.98), .082, .072),
]


def make_body():
    s = solid('plain', crease=75)
    s.loft(framed(WAIST, 8), [SKIN, SKIN, BLACK, BLACK])
    s = solid('denim', crease=70)
    s.loft(framed(SHIRT, 10), [DENIM_IN * .5, DENIM_IN] + [DENIM] * 7)
    make_collar()
    make_jacket()
    make_near_arm()
    make_far_arm()
    make_head()


def make_collar():
    """The shirt's collar and the edge its buttons are on, hanging to the floor."""
    s = solid('denim', crease=40)
    a = [(604, 893, 3.905), (640, 905, 3.86), (648, 985, 3.83), (612, 972, 3.865)]
    b = [(590, 940, 3.895), (612, 962, 3.86), (616, 1003, 3.84), (585, 985, 3.86)]
    c = [(568, 962, 3.875), (581, 972, 3.845), (575, 994, 3.825), (555, 990, 3.845)]
    back = PFW * .022
    loops = [[px(*p) for p in q] for q in (a, b, c)]
    # each station: a strip's two edges, front and back
    s.loft([[q[0], q[1], q[2], q[3], q[3] + back, q[2] + back, q[1] + back, q[0] + back] for q in loops], DENIM)


def make_jacket():
    """The jacket, fallen open: a padded sheet from his near side to the floor."""
    s = solid('jacket', crease=60)
    # (photo x, y, depth), along the top (against the shirt) and down to the hem
    top = [(600, 998, 3.90), (650, 990, 3.80), (715, 975, 3.76), (785, 948, 3.76), (845, 910, 3.80), (884, 868, 3.84)]
    mid = [(600, 1020, 3.85), (658, 1022, 3.72), (730, 1025, 3.65), (800, 1020, 3.65), (848, 1005, 3.70), (873, 985, 3.76)]
    hem = [(603, 1035, 3.84), (655, 1056, 3.71), (722, 1078, 3.63), (790, 1090, 3.63), (832, 1097, 3.68), (851, 1099, 3.745)]
    rows = [[px(*p) for p in row] for row in (top, mid, hem)]
    back = PFW * .030 + V3(0, .012, 0)
    tuck = [[p + back * k for p in row] for row, k in zip(rows, (3.0, 1.2, .8))]
    outer = rows + tuck[::-1]
    # a closed loft along its length: each station a loop of six points
    s.loft([[outer[i][j] for i in range(6)] for j in range(6)], JACKET)


NEAR_ELBOW, NEAR_WRIST = V3(.140, .056, -.070), V3(-.088, .046, .122)


def make_near_arm():
    e, w = NEAR_ELBOW, NEAR_WRIST
    fore = norm(w - e)
    s = solid('denim', crease=70)
    sh = V3(-.080, .100, -.330)
    ups = [sh, sh + (e - sh) * .35, sh + (e - sh) * .72, e + V3(-.012, .0, -.012), e + V3(.018, .000, .012), e + fore * .035 + V3(.012, 0, .008), e + fore * .062]
    r = [.055, .062, .060, .055, .050, .053, .056]
    rings = pipe(ups, r, 8, 0, (0, 1, 0))
    c = np.mean(rings[-1], 0)
    lip = [c + (p - c) * .84 for p in rings[-1]]
    s.loft(rings + [lip, [p - fore * .008 for p in lip]], [DENIM] * 6 + [DENIM_IN, DENIM_IN], (None, DENIM_IN))
    s = solid('denim', crease=70)
    s.loft(pipe([e + fore * .03, e + fore * .062, e + fore * .094], [.044, .0455, .0445], 8, 0, (0, 1, 0)), BLACK)
    s = solid('plain', crease=80)
    q = [e + fore * .06, e + fore * .11, e + fore * .17, w - fore * .035, w]
    s.loft(pipe(q, [.038, .0415, .040, .030, .027], 8, 0, (0, 1, 0)), SKIN)
    # The hand: on its back, the fingers curling up.
    hand(w, fore, V3(.10, .93, .30), curl=(.55, .75, .95, .75), spread=.10, thumb=-1, roll=0)


FAR_ELBOW, FAR_WRIST = px(438, 836, 3.94), px(397, 1012, 3.875)


def make_far_arm():
    e, w = FAR_ELBOW, FAR_WRIST
    fore = norm(w - e)
    s = solid('denim', crease=70)
    sh = V3(-.215, .185, -.480)
    path = [sh, sh + (e - sh) * .45 + V3(0, .03, 0), sh + (e - sh) * .80 + V3(0, .035, 0), e + V3(-.004, .022, .012), e + fore * .035, e + fore * .062]
    rings = pipe(path, [.055, .060, .060, .058, .058, .060], 8, 0, (0, 1, 0))
    c = np.mean(rings[-1], 0)
    lip = [c + (p - c) * .84 for p in rings[-1]]
    s.loft(rings + [lip, [p - fore * .008 for p in lip]], [DENIM] * 5 + [DENIM_IN, DENIM_IN], (None, DENIM_IN))
    s = solid('denim', crease=70)
    s.loft(pipe([e + fore * .03, e + fore * .062, e + fore * .100], [.047, .049, .048], 8, 0, (0, 1, 0)), BLACK)
    s = solid('plain', crease=80)
    q = [e + fore * .06, e + fore * .13, e + fore * .19, w - fore * .02, w + fore * .004]
    s.loft(pipe(q, [.040, .041, .035, .0275, .027], 8, 0, (1, 0, 0)), SKIN)
    s = solid('plain', crease=50)
    s.loft(pipe([w - fore * .013, w + fore * .013], [.0315, .0315], 8, 0, (1, 0, 0)), STRAP)
    d = norm(px(318, 1088, 3.80) - w)
    hand(w, d, V3(.16, .93, .33), curl=(.10, .06, .10, .20), spread=.32, thumb=1, roll=0)


def hand(wrist, along, palm, curl, spread, thumb, roll):
    """A hand: a palm, four fingers, a thumb. `palm`: the way it faces."""
    along = norm(along)
    palm = norm(palm - along * (palm @ along))
    side = np.cross(palm, along) * thumb             # towards the thumb
    s = solid('plain', crease=80)
    at = lambda a, b, c: wrist + along * a + side * b + palm * c
    sect = lambda a, b0, b1, t0, t1: [at(a, b0, 0), at(a, b0 * .7, t1), at(a, b1 * .7, t1), at(a, b1, 0), at(a, b1 * .7, -t0), at(a, b0 * .7, -t0)]
    s.loft([sect(-.012, -.026, .026, .017, .017), sect(.022, -.033, .034, .017, .016), sect(.060, -.042, .041, .015, .011), sect(.094, -.042, .040, .012, .009)],
           [(SKIN, SKIN), (SKIN, SKIN), (SKIN, SKIN_WARM * .4 + SKIN * .6)])
    lengths = (.062, .080, .086, .076)                 # little finger to first
    for k in range(4):
        b = -.0325 + .0215 * k
        fan = (k - 1.4) * spread / 1.5
        d = norm(along + side * fan * .6)
        p = at(.086, b, 0)
        L, r = lengths[k], .0098 if k else .0086
        path, bend = [p], 0
        for part in (.40, .33, .27):
            bend += curl[k]
            q = path[-1] + (d * math.cos(bend) + palm * math.sin(bend)) * L * part * 1.18
            path.append(q)
        s = solid('plain', crease=85)
        s.loft(pipe(path, [r * 1.1, r * 1.05, r, r * .62], 5, 0, palm), [SKIN, SKIN, (SKIN, SKIN_WARM)], (None, SKIN_WARM))
    p0 = at(.020, .020, .004)
    path = [p0, at(.044, .046, .012), at(.070, .060, .020), at(.092, .064, .026)]
    s = solid('plain', crease=85)
    s.loft(pipe(path, [.014, .0125, .0105, .0065], 5, 0, palm), [SKIN, SKIN, (SKIN, SKIN_WARM)], (None, SKIN_WARM))


HEAD = V3(-.343, .108, -.345)


def head_frame():
    """A plain head of his own, lying on its back: crown to the left, the face
    up and a little to us."""
    crown = norm(V3(-.955, -.02, -.10))
    face = V3(.05, .58, .82)
    face = norm(face - crown * (face @ crown))
    left = np.cross(crown, face)
    return crown, face, left, lambda h, f, l: HEAD + crown * h + face * f + left * l


def make_head():
    at = head_frame()[3]
    # height up the head, front, back, half width, for each ring
    table = [(-.098, .046, -.052, .046), (-.078, .072, -.064, .054), (-.052, .083, -.074, .064), (-.020, .086, -.086, .070),
             (.012, .084, -.094, .074), (.045, .082, -.094, .074), (.078, .062, -.078, .060), (.100, .028, -.042, .032)]
    s = solid('face', crease=85)
    rings = []
    for h, f, b, w in table:
        ring = []
        for k in range(10):
            a = 2 * math.pi * k / 10
            c, sn = math.cos(a), math.sin(a)
            ring.append(at(h, (f + b) / 2 + (f - b) / 2 * np.sign(c) * abs(c) ** .85, w * np.sign(sn) * abs(sn) ** .85))
        rings.append(ring)
    s.loft(rings[::-1], np.ones(3))
    # The nose, the ears, the neck.
    s = solid('face', crease=60)
    s.loft([[at(.018, .078, -.008), at(.018, .078, .008), at(.018, .070, 0)], [at(-.020, .110, -.012), at(-.020, .110, .012), at(-.026, .070, 0)],
            [at(-.030, .088, -.012), at(-.030, .088, .012), at(-.032, .068, 0)]], np.ones(3))
    for sg in (-1, 1):
        s = solid('face', crease=60)
        ear = lambda l, g: [at(.022 * g - .004, -.002, sg * l), at(.012 * g - .004, -.024 * g, sg * l), at(-.018 * g - .004, -.020 * g, sg * l), at(-.030 * g - .004, -.004, sg * l), at(-.004, .008 * g, sg * l)]
        a, b = ear(.062, .8), ear(.088, 1.0)
        s.loft([a, b] if sg > 0 else [a[::-1], b[::-1]], np.ones(3))
    s = solid('plain', crease=80)
    neck = [(-.175, .130, -.372), (-.220, .118, -.362), (-.262, .112, -.354), (-.290, .110, -.351)]
    s.loft(pipe(neck, [.060, .056, .055, .055], 8, 0, (0, 1, 0)), SKIN * .5 + SKIN_WARM * .5)


# ---------------------------------------------------------------------------
# The boots

SOLE = [(-.074, 0), (-.052, .029), (-.005, .036), (.058, .033), (.120, .043), (.176, .044), (.212, .028), (.226, 0)]


def boot_loop(y, z0, z1, wide, y_at=None):
    """A slice of a boot: the sole's outline, squeezed between z0 and z1."""
    a, b = SOLE[0][0], SOLE[-1][0]
    pts = []
    order = [(z, -w) for z, w in SOLE] + [(z, w) for z, w in SOLE[-2:0:-1]]
    for z, w in order:
        zz = z0 + (z1 - z0) * (z - a) / (b - a)
        pts.append((w * wide, y_at(z) if y_at else y, zz))
    return pts


def make_boot(name, at, group):
    s = solid(name, crease=48, group=group)
    grey = np.ones(3)
    heel = lambda z: 0.0 if z < .02 else (.012 if z < .09 else .001)
    levels = [boot_loop(0, -.072, .220, .96, heel), boot_loop(.034, -.076, .228, 1.02), boot_loop(.040, -.077, .230, 1.05), boot_loop(.043, -.073, .222, .97),
              boot_loop(.066, -.073, .218, 1.0), boot_loop(.090, -.071, .178, 1.0), boot_loop(.115, -.069, .125, 1.0), boot_loop(.145, -.065, .085, 1.05),
              boot_loop(.180, -.068, .066, 1.18), boot_loop(.206, -.074, .064, 1.25), boot_loop(.206, -.064, .054, 1.06), boot_loop(.180, -.058, .048, .98)]
    side, welt, tread = srgb('4a4544'), srgb('a8714c'), srgb('8f857e')
    s.loft([[at(*p) for p in lv] for lv in levels], [side, welt, welt] + [grey] * 6 + [np.array([.85, .12, .14]), np.array([.42, .12, .14])], (tread, np.array([.25, .1, .1])))


def boot_frame(collar_px, depth, heel_to_toe, tilt_toe, shaft, tilt_shaft, scale):
    """Where a boot is, from the photo: its collar's middle, and which way (in
    the picture, and away from us) its toe points and its shaft goes."""
    fwd = norm(PR * heel_to_toe[0] - PU * heel_to_toe[1] + PFW * tilt_toe)
    up = PR * shaft[0] - PU * shaft[1] + PFW * tilt_shaft
    up = norm(up - fwd * (up @ fwd))
    side = np.cross(up, fwd)
    c = px(*collar_px, depth)
    o = c - up * .206 * scale + fwd * .005 * scale
    return (lambda x, y, z: o + (side * x + up * y + fwd * z) * scale), (side, up, fwd, o)


NEAR_BOOT = dict(collar_px=(312, 591), depth=3.035, heel_to_toe=(-.570, .822), tilt_toe=.02, shaft=(.80, .52), tilt_shaft=.46, scale=1.0)
FAR_BOOT = dict(collar_px=(710, 343), depth=3.535, heel_to_toe=(-.085, -.99), tilt_toe=.03, shaft=(-.97, .06), tilt_shaft=-.46, scale=1.03)


def make_boots():
    for name, spec, leg, slack, lean, slim in (('near_boot', NEAR_BOOT, NEAR_LEG, -.002, .002, [.040, .042, .037, .033, .032]),
                                               ('far_boot', FAR_BOOT, FAR_LEG, .004, .012, [.037, .034, .030, .030, .030])):
        at, (side, up, fwd, o) = boot_frame(**spec)
        make_boot(name, at, name)
        # The sock: out of the trouser leg and into the boot, which it doesn't touch.
        r = leg[0]
        hem = px((r[0] + r[2]) / 2, (r[1] + r[3]) / 2, r[4])
        nxt = leg[1]
        inside = px((nxt[0] + nxt[2]) / 2, (nxt[1] + nxt[3]) / 2, nxt[4])
        # Slim where it goes in, and forward of the middle: the boot can turn 15
        # degrees either way round it.
        c1, c0 = at(0, .212, slack), at(0, .194, slack)
        path = [inside * .45 + hem * .55, hem + fwd * lean, hem * .5 + c1 * .5 + fwd * lean, c1, c0]
        s = solid('plain', crease=80)
        s.loft(pipe(path, slim, 8, 0, side), [SOCK, SOCK, SOCK2, SOCK2])

# ---------------------------------------------------------------------------
# The title's camera: where the photo's stood, turned so the figure runs from
# row 64 (the raised boot's toe, up into the title) to row 208 (the nearest
# chair foot), its middle on column 160. Solved once, for the first version of
# this scene, and kept: how the scene sits under the title is framing.json's.

SCREEN_W, SCREEN_H = 320, 240
CAMERA = (0.4665688050105398, 0.2693239779236103, 387.58956329892897)   # yaw, pitch, focal length in pixels
FOCUS = V3(-.02, .44, .02)          # what the camera drifts round, in the chair's axes


class Screen:
    def __init__(self, yaw, pitch, focal):
        self.yaw, self.pitch, self.f = yaw, pitch, focal
        cy, sy, cp, sp = math.cos(yaw), math.sin(yaw), math.cos(pitch), math.sin(pitch)
        self.fwd = V3(-sy * cp, -sp, -cy * cp)
        self.right = V3(cy, 0, -sy)
        self.up = np.cross(self.right, self.fwd)
        self.pos = PPOS

    def ray(self, x, y):
        x, y = np.asarray(x, float), np.asarray(y, float)
        return (self.fwd + self.right * ((x - SCREEN_W / 2) / self.f)[..., None]
                - self.up * ((y - SCREEN_H / 2) / self.f)[..., None])

    def xy(self, p):
        d = np.asarray(p, float) - self.pos
        z = d @ self.fwd
        return np.stack([SCREEN_W / 2 + self.f * (d @ self.right) / z, SCREEN_H / 2 - self.f * (d @ self.up) / z], -1), z


# ---------------------------------------------------------------------------
# The backdrop: a floor that curves up into a wall, square to the camera.
# Cut into tiles that are each 64 texels for about 66 pixels of the screen,
# so the painted edge is drawn a texel to a pixel. The outermost tiles are past
# the frame, all round it: room to reframe. At the camera's own framing they
# aren't drawn, so all they cost is their textures' loads.

TILE_X = [-88] + [-16 + 70.4 * k for k in range(6)] + [408]
TILE_Y = [-72, -12, 54, 120, 186, 252, 336]
ROWS = [-72, -12, 21, 54, 87, 104, 112, 120, 128, 137, 147, 158, 172, 186, 219, 252, 336]
COVE_R = .52                        # how tightly the floor curves up
FLOOR_ROW = 158                     # the row (at rest) where the curve starts


class Backdrop:
    def __init__(self, cam):
        self.cam = cam
        # stage axes: the camera's, flat on the floor
        self.x = cam.right
        self.z = -norm(V3(cam.fwd[0], 0, cam.fwd[2]))
        d = cam.ray(160., FLOOR_ROW)
        self.cove = float((cam.pos + d * (-cam.pos[1] / d[1])) @ self.z)
        self.grid = np.array([[self.hit(x, y) for x in TILE_X] for y in ROWS])

    def hit(self, sx, sy):
        """Where the ray through this pixel meets the backdrop."""
        d, o = self.cam.ray(sx, sy), self.cam.pos
        if d[1] < 0:
            p = o + d * (-o[1] / d[1])
            if p @ self.z >= self.cove - 1e-9:
                p[1] = 0.0
                return p
        # the cove: an arc of radius R about (y=R, z=cove); in the plane of y and z
        dz, oz = d @ self.z, o @ self.z
        a = d[1] ** 2 + dz ** 2
        b = 2 * (d[1] * (o[1] - COVE_R) + dz * (oz - self.cove))
        c = (o[1] - COVE_R) ** 2 + (oz - self.cove) ** 2 - COVE_R ** 2
        disc = b * b - 4 * a * c
        if disc > 0:
            p = o + d * (-b + math.sqrt(disc)) / (2 * a)
            if p[1] <= COVE_R and p @ self.z <= self.cove:
                return p
        return o + d * ((self.cove - COVE_R - oz) / dz)

    def cells(self):
        """Each cell of the grid: (row, column, its four corners' places)."""
        for i in range(len(ROWS) - 1):
            for j in range(len(TILE_X) - 1):
                g = self.grid
                yield i, j, (g[i, j], g[i, j + 1], g[i + 1, j + 1], g[i + 1, j])

    @staticmethod
    def tile(i, j):
        """The tile a cell is in, and its corners' texture coordinates there."""
        y0, y1 = ROWS[i], ROWS[i + 1]
        t = max(k for k in range(len(TILE_Y) - 1) if TILE_Y[k] <= y0)
        v = [(.5 + 63 * (y - TILE_Y[t]) / (TILE_Y[t + 1] - TILE_Y[t])) / 64 for y in (y0, y1)]
        a, b = .5 / 64, 63.5 / 64
        return (t, j), np.array([(a, v[0]), (b, v[0]), (b, v[1]), (a, v[1])])

    @staticmethod
    def past_frame(tile):
        """Whether a tile is one of the outermost."""
        return tile[0] in (0, len(TILE_Y) - 2) or tile[1] in (0, len(TILE_X) - 2)

    def is_floor(self, i):
        return ROWS[i] >= FLOOR_ROW

    def floor_solid(self):
        """The flat of the floor as a slab, to be joined with what stands on it.
        Each face keeps its number, so its tile can be found again."""
        first = ROWS.index(FLOOR_ROW)
        g = self.grid[first:]
        m, n = g.shape[:2]
        v = np.concatenate([g.reshape(-1, 3), g.reshape(-1, 3) - V3(0, .3, 0)])
        v[:m * n, 1] = 0
        idx = lambda i, j, low=0: i * n + j + low * m * n
        f, ids = [], []
        self.faces = []
        for i in range(m - 1):
            for j in range(n - 1):
                a, b, c, d = idx(i, j), idx(i, j + 1), idx(i + 1, j + 1), idx(i + 1, j)
                tile, uv = self.tile(first + i, j)
                for tri, k in (((a, c, b), (0, 2, 1)), ((a, d, c), (0, 3, 2))):
                    f.append(tri); ids.append(len(self.faces))
                    self.faces.append((tile, v[list(tri)].copy(), uv[list(k)]))
                f += [(a + m * n, b + m * n, c + m * n), (a + m * n, c + m * n, d + m * n)]
                ids += [9000, 9000]
        edge = [idx(0, j) for j in range(n)] + [idx(i, n - 1) for i in range(1, m)] + [idx(m - 1, j) for j in range(n - 2, -1, -1)] + [idx(i, 0) for i in range(m - 2, 0, -1)]
        for a, b in zip(edge, edge[1:] + edge[:1]):
            f += [(a, b, b + m * n), (a, b + m * n, a + m * n)]
            ids += [9001 + len(f), 9001 + len(f)]
        f = np.array(f, np.uint32)
        vol = np.einsum('ij,ij->i', v[f[:, 0]], np.cross(v[f[:, 1]], v[f[:, 2]])).sum()
        if vol < 0:
            f = f[:, ::-1].copy()
        pad = np.zeros((len(v), 6)); pad[:, 1] = 1; pad[:, 3:] = 1
        self.floor_id = m3.Manifold.reserve_ids(1)
        man = m3.Manifold(m3.Mesh(np.hstack([v, pad]).astype(np.float32), f, run_index=np.array([0, 3 * len(f)], np.uint32),
                                  run_original_id=np.array([self.floor_id], np.uint32), face_id=np.array(ids, np.uint32)))
        if man.status() != m3.Error.NoError:
            raise SystemExit(f'floor: {man.status()}')
        return man


# ---------------------------------------------------------------------------
# Putting the solids together

class Mesh:
    """Triangles of one material, in one group (still, or a thing that moves)."""

    def __init__(self, v, n, c, f, material, group):
        self.v, self.n, self.c, self.f = v, n, c, f
        self.material, self.group = material, group
        self.at = v                 # where it's drawn (export's nearer moves some of it, once the light's baked)


def join(backdrop):
    """Every solid of a group into one, and out again by material."""
    out = []
    groups = {}
    for s in solids:
        groups.setdefault(s.group, []).append(s)
    for group, members in groups.items():
        parts, owner = [], {}
        for s in members:
            m = s.manifold()
            owner[m.original_id()] = s.material
            parts.append(m)
        if group == 'still':
            parts.append(backdrop.floor_solid())
            owner[backdrop.floor_id] = 'floor'
        whole = m3.Manifold.batch_boolean(parts, m3.OpType.Add) if len(parts) > 1 else parts[0]
        whole = whole.simplify(.0004)
        mesh = whole.to_mesh()
        P, T = np.asarray(mesh.vert_properties, float), np.asarray(mesh.tri_verts, int)
        runs, ids = np.asarray(mesh.run_index) // 3, np.asarray(mesh.run_original_id)
        face = np.asarray(mesh.face_id)
        by = {}
        for a, b, i in zip(runs[:-1], runs[1:], ids):
            by.setdefault(owner[int(i)], []).append(np.arange(a, b))
        for material, sel in by.items():
            sel = np.concatenate(sel)
            t = T[sel]
            used, inv = np.unique(t, return_inverse=True)
            q = P[used]
            me = Mesh(q[:, :3], q[:, 3:6] / np.maximum(np.linalg.norm(q[:, 3:6], axis=1), 1e-9)[:, None], np.clip(q[:, 6:9], 0, 1), inv.reshape(-1, 3), material, group)
            if material == 'floor':
                me.face = face[sel]
            out.append(me)
    return out

# ---------------------------------------------------------------------------
# Light

KEY = 1.18                          # the key light's strength
KEY_FROM = (-.36, 1.0, .34)         # in stage axes: from the left, above, in front
KEY_SPREAD = .09
SKY_TOP, SKY_SIDE = V3(.52, .52, .56), V3(.42, .35, .38)     # the room's own light, linear
SHADE_FLOOR = .055                  # nothing's quite black: a game of 1998 wouldn't have it


def hemisphere(n):
    """n directions over a hemisphere, thicker towards its pole (cosine), Z up."""
    i = np.arange(n) + .5
    r, t = np.sqrt(i / n), math.pi * (1 + 5 ** .5) * i
    return np.stack([r * np.cos(t), r * np.sin(t), np.sqrt(1 - i / n)], -1)


def basis(n):
    a = np.where(np.abs(n[:, :1]) > .7, [[0., 1., 0.]], [[1., 0., 0.]])
    t = np.cross(a, n); t /= np.linalg.norm(t, axis=1)[:, None]
    return t, np.cross(n, t)


class Light:
    def __init__(self, tris, albedo, backdrop):
        """tris: every triangle there is (n, 3, 3), before any is left out."""
        self.scene = rtcore_scene.EmbreeScene()
        TriangleMesh(self.scene, tris.astype(np.float32))
        self.albedo = albedo
        self.lit = np.full((len(tris), 3), .30)            # what each triangle sends on
        x, z = backdrop.x, backdrop.z
        key = norm(x * KEY_FROM[0] + V3(0, KEY_FROM[1], 0) + z * KEY_FROM[2])
        t, b = basis(key[None])
        i = np.arange(24) + .5
        r, a = KEY_SPREAD * np.sqrt(i / 24), math.pi * (1 + 5 ** .5) * i
        self.keys = np.array([norm(key + t[0] * u + b[0] * v) for u, v in zip(r * np.cos(a), r * np.sin(a))])
        self.dirs = hemisphere(192)
        self.half = norm(key - backdrop.cam.fwd)            # for the sheen: between the light and us

    def key(self, p, n):
        total = np.zeros(len(p))
        for d in self.keys:
            c = np.maximum(n @ d, 0)
            hid = self.scene.run(p.astype(np.float32), np.broadcast_to(d, p.shape).astype(np.float32).copy(), query='OCCLUDED')
            total += np.where(np.asarray(hid) >= 0, 0, c)      # -1 where nothing's in the way
        return total / len(self.keys)

    def sky(self, p, n, bounce=True):
        t, b = basis(n)
        total, open_ = np.zeros((len(p), 3)), np.zeros(len(p))
        for d in self.dirs:
            w = t * d[0] + b * d[1] + n * d[2]
            hit = np.asarray(self.scene.run(p.astype(np.float32), w.astype(np.float32), query='INTERSECT'))
            miss = hit < 0
            up = np.clip(w[:, 1], 0, 1)[:, None]
            light = SKY_SIDE + (SKY_TOP - SKY_SIDE) * up
            if bounce:
                light = np.where(miss[:, None], light, self.albedo[hit] * self.lit[hit])
            else:
                light = np.where(miss[:, None], light, 0)
            total += light; open_ += miss
        return total / len(self.dirs), open_ / len(self.dirs)


# ---------------------------------------------------------------------------
# The backdrop's paint

PINK, GREEN, GREEN_DEEP = srgb('f093be'), srgb('78bc84'), srgb('45a062')
PINK_DEEP = srgb('e47da4')          # where it's shaded: deeper, not greyer
# The pinks as the cart keeps them (of 31), the same in every tile, so none
# changes where two tiles meet
PINKS = [V3(*c) / 31 for c in ((29, 18, 23), (29, 17, 22), (28, 16, 21), (28, 15, 20))]

# Where the pink stops (screen pixels, at rest), as areas left green. The
# title sits on plain pink. Past the frame the pink runs on to either side, as
# it does in the photo, between the same two edges.
GREEN_AREAS = [
    [(-200, -200), (560, -200), (560, 70), (404, 68), (382, 57), (360, 62), (332, 58), (314, 44), (300, 38), (292, 24), (276, 13), (250, 11), (228, 5), (206, 9), (186, 8), (168, 2),
     (140, 4), (112, 9), (84, 7), (62, 12), (44, 15), (30, 30), (22, 46), (4, 58), (-40, 66), (-62, 60), (-84, 71), (-200, 70)],
    [(-200, 188), (-84, 182), (-60, 191), (-40, 186), (-6, 190), (14, 197), (40, 198), (58, 204), (52, 212), (34, 218), (40, 226), (58, 231), (84, 236), (112, 235), (140, 238), (170, 234),
     (204, 233), (226, 226), (240, 215), (262, 210), (280, 198), (300, 190), (316, 178), (360, 166), (382, 157), (404, 163), (560, 150), (560, 500), (-200, 500)],
]
# Flecks the brush missed, along where the floor turns up
FLECKS = [(24, 158, 15, 1.6), (52, 154, 6, 1.2), (118, 156, 5, 1.2), (243, 158, 19, 2.6), (281, 161, 14, 1.8), (310, 157, 10, 1.6), (222, 155, 7, 1.0), (60, 208, 9, 2.6), (88, 226, 8, 1.6),
          (-36, 157, 12, 1.8), (-66, 160, 9, 1.4), (354, 159, 13, 2.2), (386, 158, 8, 1.4)]
# Under the chair it stays green, shade or no shade (photo pixels, on the floor)
UNDER = [(470, 935), (600, 950), (680, 1010), (760, 1060), (720, 1130), (560, 1150), (500, 1130), (470, 1070), (452, 1020)]
CALM = [(38, 14, 282, 62), (108, 207, 212, 227)]         # round the title, and under PRESS START: nothing stray
PAINT_SCALE = 4
CANVAS = (-96, -80, 512, 424)       # what's painted: its corner and size, in screen pixels
FRAMED = (-24, -20, 368, 280)       # the first version's canvas: its edges' roughness is kept as it was


def value_noise(cell, seed):
    """Smooth noise over the canvas, a value every `cell` samples. Inside
    FRAMED it's always the same; what's past that is drawn round it."""
    s = PAINT_SCALE
    h, w = FRAMED[3] * s, FRAMED[2] * s
    inner = np.random.default_rng(seed).standard_normal((int(h / cell) + 3, int(w / cell) + 3))
    pad = int(max(CANVAS[2] - FRAMED[2], CANVAS[3] - FRAMED[3]) * s / cell) + 3
    g = np.random.default_rng(seed + 100).standard_normal((inner.shape[0] + 2 * pad, inner.shape[1] + 2 * pad))
    g[pad:pad + inner.shape[0], pad:pad + inner.shape[1]] = inner
    y = (np.arange(CANVAS[3] * s) + (CANVAS[1] - FRAMED[1]) * s) / cell
    x = (np.arange(CANVAS[2] * s) + (CANVAS[0] - FRAMED[0]) * s) / cell
    yi, xi = np.floor(y).astype(int), np.floor(x).astype(int)
    fy, fx = (y - yi)[:, None], (x - xi)[None]
    yi, xi = yi + pad, xi + pad
    fy, fx = fy * fy * (3 - 2 * fy), fx * fx * (3 - 2 * fx)
    a = g[yi][:, xi] * (1 - fx) + g[yi][:, xi + 1] * fx
    b = g[yi + 1][:, xi] * (1 - fx) + g[yi + 1][:, xi + 1] * fx
    return a * (1 - fy) + b * fy


def distance_to(mask):
    """Signed distance, in pixels, from a mask's edge (+ inside)."""
    from scipy.ndimage import distance_transform_edt as edt
    return edt(mask) - edt(~mask)


class Paint:
    """Where the backdrop is green, over the screen (and a margin round it)."""

    def __init__(self, cam):
        self.x0, self.y0, self.w, self.h = CANVAS
        s = PAINT_SCALE
        size = (self.w * s, self.h * s)
        img = Image.new('1', size)
        pen = ImageDraw.Draw(img)
        to = lambda p: ((p[0] - self.x0) * s, (p[1] - self.y0) * s)
        for area in GREEN_AREAS:
            pen.polygon([to(p) for p in area], fill=1)
        shape = (self.h * s, self.w * s)
        self.noise = value_noise(13 * s, 1) * 2.6 + value_noise(5.2 * s, 2) * 1.9 + value_noise(2.2 * s, 3) * 1.25 + value_noise(1.0 * s, 4) * .55
        field = distance_to(np.array(img)) / s + self.noise
        yy, xx = np.mgrid[0:shape[0], 0:shape[1]] / s
        xx += self.x0; yy += self.y0
        for x, y, w, h in FLECKS:
            d = 1 - np.sqrt(((xx - x) / w) ** 2 + ((yy - y) / h) ** 2)
            field = np.maximum(field, d * 2.2 + self.noise * .75 - 1.0)
        under = Image.new('1', size)
        ImageDraw.Draw(under).polygon([to(cam.xy(px(*p, 4.0))[0]) for p in UNDER], fill=1)
        self.under = distance_to(np.array(under)) / s
        for x0, y0, x1, y1 in CALM:
            out = np.maximum(np.maximum(x0 - xx, xx - x1), np.maximum(y0 - yy, yy - y1))
            field = np.minimum(field, np.maximum(out, -1) * 1.2)
        self.field = field

    def at(self, xy, which):
        s = PAINT_SCALE
        i = np.clip(((xy[..., 1] - self.y0) * s).astype(int), 0, self.h * s - 1)
        j = np.clip(((xy[..., 0] - self.x0) * s).astype(int), 0, self.w * s - 1)
        return getattr(self, which)[i, j]


def paint_tiles(backdrop, paint, light):
    """Each tile's picture: 64x64, in sRGB."""
    cam = backdrop.cam
    n, sub = 64, 4
    tiles = {}
    for i, j, corners in backdrop.cells():
        tile, uv = backdrop.tile(i, j)
        img = tiles.setdefault(tile, np.full((n, n, 3), np.nan))
        # the texels whose centres are in this cell (and past its ends, at a tile's own edge)
        first, last = ROWS[i] in TILE_Y, ROWS[i + 1] in TILE_Y
        v = (np.arange(n) + .5) / n
        rows = np.nonzero((v >= uv[0, 1] - 1e-9 if not first else v > -1) & (v < uv[2, 1] - 1e-9 if not last else v < 2))[0]
        if not len(rows):
            continue
        su = (np.arange(n * sub) + .5) / (n * sub)
        sv = (rows[0] + (np.arange(len(rows) * sub) + .5) / sub) / n
        U, W = np.meshgrid((su - uv[0, 0]) / (uv[1, 0] - uv[0, 0]), (sv - uv[0, 1]) / (uv[2, 1] - uv[0, 1]))
        a, b, c, d = corners
        # the cell is two triangles, split from its first corner to its third
        upper = U >= W
        P = np.where(upper[..., None], a + (b - a) * U[..., None] + (c - b) * W[..., None], a + (d - a) * W[..., None] + (c - d) * U[..., None])
        xy, _ = cam.xy(P)
        green = paint.at(xy, 'field') > 0
        # the light, once a texel, on the floor and cove
        mid = P[sub // 2::sub, sub // 2::sub].reshape(-1, 3)
        nrm = np.cross(d - a, b - a); nrm = norm(nrm if nrm @ cam.fwd < 0 else -nrm)
        N = np.broadcast_to(nrm, mid.shape)
        o = mid + N * .004
        key = light.key(o, N) / max(nrm @ light.keys.mean(0), 1e-6)
        _, open_ = light.sky(o, N, bounce=False)
        shape = (len(rows), n)
        up = lambda q: np.repeat(np.repeat(q.reshape(shape), sub, 0), sub, 1)
        key, open_ = up(key), up(open_)
        shadow = 1 - (.62 * key + .38 * open_)
        noise = paint.at(xy, 'noise')
        # the pink stays flat, but for a breath of shade on the floor
        near = np.clip((xy[..., 1] - FLOOR_ROW) / 14, 0, 1)
        dusk = near * np.clip(1.5 * (shadow - .05), 0, .8)
        shaded = (shadow + np.clip(noise, -6, 6) * .022 > .30) & (near > 0)
        deep = shaded | (paint.at(xy, 'under') + noise * .5 > 0)
        base = np.where(green[..., None], GREEN, np.where(deep[..., None], GREEN_DEEP, PINK + (PINK_DEEP - PINK) * dusk[..., None]))
        amount = np.where(deep, .42 + .58 * np.clip(1.25 * (.45 * key + .55 * open_), 0, 1), 1.0)
        col = to_linear(base) * (amount ** 1.6)[..., None]
        col = col.reshape(len(rows), sub, n, sub, 3).mean((1, 3))
        img[rows] = to_srgb(col)
    for k, img in tiles.items():
        assert not np.isnan(img).any(), k
    return tiles


# ---------------------------------------------------------------------------
# Textures

five = lambda c: np.round(np.asarray(c) * 31) / 31


def to_palette(img, fixed=(), count=16):
    """Few colours: k-means, the fixed ones kept, all in the cart's 5 bits."""
    px_ = img.reshape(-1, 3)
    uniq, inv, n = np.unique(np.round(px_ * 255), axis=0, return_inverse=True, return_counts=True)
    uniq = uniq / 255
    centres = [np.asarray(f, float) for f in fixed]
    if not centres:
        centres = [uniq[n.argmax()]]
    w = n ** .75
    while len(centres) < count:
        d = np.min([((uniq - c) ** 2).sum(1) for c in centres], 0) * w
        if d.max() < 1e-7:
            break
        centres.append(uniq[d.argmax()])
    C = np.array(centres)
    for _ in range(25):
        k = ((uniq[:, None] - C[None]) ** 2).sum(2).argmin(1)
        for q in range(len(fixed), len(C)):
            if (k == q).any():
                C[q] = np.average(uniq[k == q], axis=0, weights=w[k == q])
    C = five(C)
    k = ((uniq[:, None] - C[None]) ** 2).sum(2).argmin(1)
    return k[np.ravel(inv)].reshape(img.shape[:2]), C


def png(indices=None, palette=None, grey=None, clear=None):
    chunk = lambda kind, body: struct.pack('>I', len(body)) + kind + body + struct.pack('>I', zlib.crc32(kind + body))
    if grey is not None:
        h, w = grey.shape
        head, extra = struct.pack('>IIBBBBB', w, h, 8, 0, 0, 0, 0), b''
        rows = [bytes([0]) + r.astype(np.uint8).tobytes() for r in grey]
    else:
        h, w = indices.shape
        head = struct.pack('>IIBBBBB', w, h, 4, 3, 0, 0, 0)
        extra = chunk(b'PLTE', np.round(palette * 255).astype(np.uint8).tobytes())
        if clear is not None:
            extra += chunk(b'tRNS', bytes([0 if k == clear else 255 for k in range(len(palette))]))
        rows = [bytes([0]) + ((r[0::2] << 4) | r[1::2]).astype(np.uint8).tobytes() for r in indices]
    return b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', head) + extra + chunk(b'IDAT', zlib.compress(b''.join(rows), 9)) + chunk(b'IEND', b'')


class Decal:
    """A texture painted in the photo's pixels, and laid on from where the
    photo's camera was: a seam or a hook drawn at the place it has there."""

    SS = 8

    def __init__(self, box, size, base, grey=False, gain=None):
        self.box, self.size, self.grey = box, size, grey
        self.img = Image.new('RGB', (size[0] * self.SS, size[1] * self.SS), self.c(base))
        self.pen = ImageDraw.Draw(self.img)
        self.mask, self.noise = None, None
        # what it takes out of the colour under it, given back at the vertices
        self.gain = gain or (float(base) if grey else 1.0)

    @staticmethod
    def c(col):
        if isinstance(col, (int, float)):
            col = (col, col, col)
        return tuple(int(round(float(v) * 255)) for v in col)

    def to(self, p):
        x0, y0, x1, y1 = self.box
        return ((p[0] - x0) / (x1 - x0) * self.img.width, (p[1] - y0) / (y1 - y0) * self.img.height)

    def scale(self, w):
        x0, y0, x1, y1 = self.box
        return w * .5 * (self.img.width / (x1 - x0) + self.img.height / (y1 - y0))

    def line(self, pts, col, w):
        q = [self.to(p) for p in pts]
        wd = max(1, int(round(self.scale(w))))
        self.pen.line(q, fill=self.c(col), width=wd, joint='curve')
        r = wd / 2
        for x, y in (q[0], q[-1]):
            self.pen.ellipse((x - r, y - r, x + r, y + r), fill=self.c(col))

    def fold(self, pts, w, amount, soft=.5):
        """A soft stroke, lighter or darker: a fold in cloth."""
        from PIL import ImageFilter
        m = Image.new('L', self.img.size)
        pen = ImageDraw.Draw(m)
        n = 14
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            for k in range(n):
                f = k / n
                x, y = self.to((x0 + (x1 - x0) * f, y0 + (y1 - y0) * f))
                r = self.scale(w) / 2
                pen.ellipse((x - r, y - r, x + r, y + r), fill=255)
        m = np.asarray(m.filter(ImageFilter.GaussianBlur(self.scale(w) * soft)), float)[..., None] / 255
        a = np.asarray(self.img, float) / 255
        self.img = Image.fromarray(np.round(np.clip(a * (1 + amount * m), 0, 1) * 255).astype(np.uint8))
        self.pen = ImageDraw.Draw(self.img)

    def poly(self, pts, col):
        self.pen.polygon([self.to(p) for p in pts], fill=self.c(col))

    def dot(self, p, r, col, ry=None):
        a, b = self.to((p[0] - r, p[1] - (ry or r))), self.to((p[0] + r, p[1] + (ry or r)))
        self.pen.ellipse(a + b, fill=self.c(col))

    def small(self):
        a = np.asarray(self.img.resize(self.size, Image.BOX), float) / 255
        return a if self.noise is None else np.clip(a + self.noise[..., None], 0, 1)

    def uv(self, p):
        xy, _ = photo_xy(p)
        x0, y0, x1, y1 = self.box
        return np.stack([(xy[:, 0] - x0) / (x1 - x0), (xy[:, 1] - y0) / (y1 - y0)], -1)

    def png(self, count=16, clear=False):
        a = self.small()
        if self.grey:
            return png(grey=np.round(a[..., 0] * 255))
        if not clear:
            return png(*to_palette(a, count=count))
        # cut out: what was never painted is a hole; the hole's own colour is
        # the paint's, so no other shows where the filter reaches into it
        there = np.asarray(self.mask.resize(self.size, Image.BOX), float) / 255 > .42
        k, pal = to_palette(np.where(there[..., None], a, a[there].mean(0)), count=count - 1)
        k = np.where(there, k, len(pal))
        return png(k, np.vstack([pal, five(a[there].mean(0))]), clear=len(pal))


# ---------------------------------------------------------------------------
# The textures' pictures, drawn at the places things have in the photo (none of
# it is the photo's own pixels)

def weave(size, amount, seed):
    r = np.random.default_rng(seed)
    a = r.standard_normal((size[1], size[0]))
    return a * amount


def decals():
    d = {}
    # The jeans: seams, pockets, folds. (Grey: the vertices have the colour.)
    t = Decal((296, 336, 930, 862), (64, 64), .62, grey=True)
    dark, lit = .30, 1.0
    for pts, w, amount in (
            # round the near knee, and along that leg
            ([(556, 716), (520, 745), (478, 760)], 13, -.42), ([(562, 720), (532, 772), (508, 806)], 13, -.42), ([(568, 722), (566, 780), (556, 822)], 13, -.36), ([(576, 718), (618, 762), (640, 806)], 13, -.34),
            ([(540, 728), (500, 782)], 11, .45), ([(552, 748), (536, 806)], 11, .50), ([(584, 748), (596, 806)], 12, .42), ([(486, 800), (506, 832)], 16, .30),
            ([(372, 585), (430, 625), (500, 680)], 16, .36), ([(330, 640), (390, 690), (440, 740)], 14, -.30), ([(400, 640), (440, 678)], 9, -.30),
            ([(640, 716), (720, 690), (790, 680)], 20, .34), ([(650, 800), (730, 780), (800, 776)], 12, -.30), ([(660, 780), (720, 760)], 11, .36), ([(700, 700), (740, 740), (800, 760)], 10, -.28),
            # the far knee, and that leg
            ([(552, 482), (500, 466), (452, 462)], 13, -.42), ([(550, 486), (506, 500), (462, 502)], 12, -.40), ([(554, 488), (528, 530), (512, 560)], 12, -.36), ([(556, 478), (524, 444), (500, 424)], 11, -.36),
            ([(530, 484), (480, 482), (446, 482)], 10, .50), ([(536, 466), (500, 444), (470, 440)], 11, .48), ([(536, 502), (500, 532)], 11, .42),
            ([(580, 404), (640, 376)], 14, .34), ([(600, 462), (660, 436)], 12, -.30), ([(560, 420), (610, 420), (650, 408)], 9, -.26),
            ([(570, 510), (640, 552), (700, 566)], 18, .34), ([(560, 580), (620, 620), (660, 650)], 13, -.28), ([(640, 590), (690, 610), (740, 606)], 12, .28), ([(700, 548), (730, 580), (780, 596)], 10, -.30),
            # the seat of them
            ([(780, 648), (850, 640)], 22, .24), ([(770, 706), (790, 740), (850, 760)], 12, -.26)):
        t.fold(pts, w, amount)
    t.line([(684, 672), (762, 628), (836, 604), (880, 610)], dark, 9)            # between
    t.line([(688, 680), (766, 637), (838, 613), (880, 618)], .84, 6)
    t.line([(545, 456), (610, 430), (696, 386)], lit, 6)                         # the far shin's seam
    t.line([(530, 526), (600, 590), (676, 664)], .84, 6)                         # the far thigh's
    t.line([(380, 606), (470, 676), (540, 740)], .78, 6)                         # the near shin's
    pocket = [(812, 630), (808, 674), (823, 731), (868, 738)]
    t.line(pocket, lit, 7); t.line([(812, 630), (872, 624)], lit, 7)
    t.line([(720, 534), (766, 566), (812, 560)], lit, 7)
    d['jeans'] = t

    # The denim: its weave, the placket and its buttons, the seams.
    t = Decal((372, 780, 962, 1160), (64, 64), .86, grey=True)
    for pts, w, amount in (([(400, 850), (440, 830), (480, 830)], 12, -.28), ([(410, 870), (450, 862)], 10, -.24), ([(410, 838), (450, 818)], 12, .16),
                           ([(630, 900), (690, 930), (760, 930)], 13, -.26), ([(660, 985), (740, 950), (820, 900)], 13, -.26), ([(640, 950), (720, 935), (800, 880)], 14, .16),
                           ([(770, 1064), (780, 1096), (766, 1130)], 11, -.28), ([(790, 1076), (800, 1110)], 12, .16), ([(910, 740), (940, 800)], 12, -.20)):
        t.fold(pts, w, amount)
    t.line([(392, 868), (425, 886), (462, 897)], .66, 6)
    t.line([(934, 742), (930, 790), (900, 830)], .68, 6)
    t.line([(600, 905), (606, 940), (572, 990)], .62, 6)
    for p in ((580, 966), (567, 992), (613, 930)):
        t.dot(p, 6, 1.0)
    t.noise = weave((64, 64), .030, 5)
    d['denim'] = t

    # The jacket: quilted.
    t = Decal((595, 850, 895, 1105), (32, 32), .74, grey=True)
    for k in range(-1, 5):
        y = 905 + k * 46
        q = [(590, y + 34), (690, y + 30), (790, y + 6), (900, y - 40)]
        t.line(q, .42, 9); t.line([(a, b + 13) for a, b in q], 1.0, 12)
    d['jacket'] = t

    # The head: hair, an eye open, a brow, an ear, stubble. Nobody in particular.
    crown, face, left, at = head_frame()
    k = .76                                     # so the whites of his eyes can be brighter than he is
    skin, hair, warm = SKIN * k, HAIR * k, SKIN_WARM * k
    P = lambda h, f, l: tuple(photo_xy(at(h, f, l)[None])[0][0])
    t = Decal((446, 850, 614, 996), (32, 32), skin, gain=k)
    near = 1 if left @ -PFW > 0 else -1
    jaw = skin * .88 + srgb('9a6a6a') * k * .12
    t.poly([P(-.110, -.07, near * .06), P(-.110, .06, near * .05), P(-.112, .06, -near * .05), P(-.080, .09, -near * .05), P(-.078, .092, 0), P(-.060, .06, near * .066), P(-.030, .0, near * .075), P(-.040, -.09, near * .06)], jaw)
    t.poly([P(.060, .09, -near * .08), P(.064, .09, 0), P(.056, .05, near * .07), P(.030, .022, near * .078), P(.004, .012, near * .08), P(-.004, -.02, near * .08), P(-.03, -.045, near * .075), P(-.05, -.12, near * .04), P(.12, -.12, near * .05), P(.13, .06, 0), P(.12, .1, -near * .05)], hair)
    t.line([P(-.044, .084, near * .032), P(-.060, .090, near * .014), P(-.060, .090, -near * .014), P(-.044, .084, -near * .030)], srgb('8c3f38') * k, 8)
    for s_ in (near, -near):
        e = P(.014, .082, s_ * .030)
        t.dot(e, 10.5, srgb('ffffff'), 9.5)
        t.dot((e[0] + 3, e[1] + 1), 5.4, srgb('17141a'))
        t.line([P(.040, .086, s_ * .014), P(.042, .078, s_ * .050)], hair, 9)
    t.line([P(.016, .092, near * .012), P(-.020, .112, near * .013), P(-.030, .09, near * .012)], skin * .78, 6)
    ear = P(-.004, -.008, near * .082)
    t.dot(ear, 13, warm, 11); t.dot(ear, 6, warm * .72, 5)
    d['face'] = t

    # The boots.
    for name, spec, box, size in (('near_boot', NEAR_BOOT, (46, 426, 350, 714), (64, 64)), ('far_boot', FAR_BOOT, (664, 146, 862, 416), (32, 64))):
        at_, (side, up, fwd, o) = boot_frame(**spec)
        Q = lambda x, y, z: tuple(photo_xy(at_(x, y, z)[None])[0][0])
        s_ = 1 if side @ -PFW > 0 else -1               # the side we see
        w_ = lambda z: float(np.interp(z, [q[0] for q in SOLE], [q[1] for q in SOLE])) * s_
        k = 1.35                                # room above the leather for its shine
        hide = LEATHER * k
        t = Decal(box, size, hide, gain=k)
        lighter, darker = hide * 1.45, hide * .62
        # the sole's zone: pale, for its own colours to come through
        rim = [Q(w_(z) * 1.03, .0415, z * 1.02) for z in np.linspace(-.074, .226, 14)]
        under = [Q(-w_(z) * 1.05, -.004, z) for z in np.linspace(.226, -.074, 14)]
        out = [Q(w_(z) * 1.05, -.03, z) for z in np.linspace(.240, -.085, 14)]
        pale = V3(1, 1, 1)
        t.poly(rim + out, pale); t.poly(rim + under, pale)
        for z in np.linspace(-.062, .206, 13):
            if .025 < z < .085:
                continue
            t.line([Q(w_(z) * 1.02, .020, z), Q(w_(z) * .98, .001, z)], V3(.30, .28, .27), 6)
            t.line([Q(w_(z) * .98, .001, z), Q(-w_(z) * .98, .001, z + .010)], V3(.42, .39, .37), 7)
        for z in np.linspace(.03, .08, 4):
            t.line([Q(w_(z), .012, z), Q(-w_(z), .012, z)], V3(.58, .55, .52), 4)
        # leather: a scuffed toe, the seam round the ankle, the heel's
        t.line([Q(w_(.19) * .9, .062, .196), Q(w_(.16) * .9, .070, .165), Q(w_(.12), .074, .12)], lighter, 13)
        t.line([Q(w_(-.03), .06, -.04), Q(w_(-.03), .10, -.045)], lighter, 13)
        t.line([Q(w_(.1), .052, .15), Q(w_(.05), .052, .05), Q(w_(0), .052, -.05)], darker, 9)
        t.line([Q(.034 * s_, .166, -.066), Q(.044 * s_, .170, 0), Q(.03 * s_, .166, .064)], V3(.62, .56, .50), 5)
        # the hooks, up the instep, and the laces between them and over
        hooks = [(.066, .150), (.080, .124), (.096, .098), (.114, .073), (.138, .048), (.164, .028), (.188, .014)]
        lace = []
        for y, z in hooks:
            ridge = float(np.interp(y + .010, [.043, .066, .090, .115, .145, .180, .206], [.222, .218, .178, .125, .085, .066, .064]))
            lace.append((Q(.036 * s_, y, z), Q(.006 * s_, y + .010, ridge - .004)))
        for (h, mid), (h2, mid2) in zip(lace, lace[1:]):
            t.line([h2, mid], np.clip(RED * .8 * k, 0, 1), 7); t.line([h, mid2], np.clip(RED * k, 0, 1), 9)
        for h, _ in lace:
            t.dot((h[0] + 1.5, h[1] + 2), 9, darker); t.dot(h, 7.5, V3(1, 1, 1))
        if name == 'near_boot':
            c = Q(.045 * s_, .135, -.018)               # a patch: a shield, plain
            a_, b_ = np.array(Q(.045 * s_, .155, -.018)) - c, np.array(Q(.045 * s_, .135, .000)) - c
            pt = lambda u, v: tuple(np.array(c) + a_ * u + b_ * v)
            t.poly([pt(-1.05, 0), pt(-.35, 1.0), pt(.85, .8), pt(.85, -.8), pt(-.35, -1.0)], srgb('d8a030'))
            t.poly([pt(-.62, 0), pt(-.18, .55), pt(.30, .5), pt(.30, -.5), pt(-.18, -.55)], srgb('c23a28'))
        d[name] = t

    # The chair: its paint, chipped. The seat, close; the frame, less so.
    chip, rust = srgb('3a332f'), srgb('8b6a55')
    crop = lambda x, y: (x / 2 + 280, y / 2 + 760)
    t = Decal((452, 788, 892, 908), (64, 16), V3(1, 1, 1))
    for x, y, r, k in ((390, 148, 10, 4), (410, 102, 14, 5), (650, 194, 6, 4), (790, 208, 16, 5), (880, 215, 16, 5), (910, 236, 14, 12), (962, 206, 14, 7),
                       (1116, 94, 14, 6), (1140, 80, 11, 6), (1148, 112, 6, 10)):
        t.dot(crop(x, y), r / 2 + 2.2, rust, k / 2 + 2.4)
        t.dot(crop(x, y), r / 2 + .6, chip, k / 2 + 1.0)
    d['seat'] = t
    t = Decal((452, 396, 934, 1254), (64, 64), V3(1, 1, 1))
    for x, y, r, k in ((715, 1062, 3.5, 22), (728, 1094, 3, 12), (871, 850, 3.5, 14), (469, 1030, 3, 10), (908, 1040, 3, 9)):
        t.dot((x, y), r + 2.5, rust * .6 + .4, k + 3); t.dot((x, y), r, rust * .7, k)
    d['frame'] = t

    # The backrest: only its light, painted when that's known (paint_backrest).
    d['backrest'] = Decal((590, 402, 906, 588), (64, 32), 1.0, grey=True)

    # The laces that hang free: cut out.
    for name, box, size, strokes in (
            ('near_laces', NEAR_LACES, (16, 32), [([(262, 640), (244, 640), (233, 653), (240, 668), (258, 662), (264, 642)], 11), ([(264, 640), (281, 628), (291, 640), (282, 654), (264, 644)], 10),
                                                  ([(264, 644), (267, 690), (277, 726), (285, 744)], 10), ([(266, 644), (281, 674), (287, 720), (295, 774)], 10)]),
            ('far_laces', FAR_LACES, (16, 16), [([(692, 330), (672, 324), (664, 304), (676, 290), (690, 306), (694, 328)], 10), ([(694, 330), (697, 302), (710, 286), (724, 294), (716, 316), (696, 330)], 10),
                                                 ([(692, 332), (674, 340), (664, 358)], 10), ([(694, 332), (700, 352), (692, 380)], 10)])):
        t = Decal(box, size, RED)
        t.mask = Image.new('RGB', t.img.size)
        keep, t.pen = t.pen, ImageDraw.Draw(t.mask)
        for pts, w in strokes:
            t.line(pts, V3(1, 1, 1), w)
        t.pen, t.mask = keep, t.mask.convert('L')
        t.line(strokes[0][0], RED * .78, 14)
        d[name] = t
    return d


NEAR_LACES, FAR_LACES = (222, 618, 306, 786), (654, 280, 734, 388)

# ---------------------------------------------------------------------------
# What moves: a node each, rocking about its own X axis

def movers():
    """name: (where the node is, its X axis, degrees either way, seconds)."""
    out = {}
    for name, spec, y, z, deg, sec in (('near_boot', NEAR_BOOT, .150, -.004, 5.0, 3.4), ('far_boot', FAR_BOOT, .150, -.004, 4.5, 2.3)):
        at, (side, up, fwd, o) = boot_frame(**spec)
        out[name] = (nearer(at(0, y, z)[None], name, name)[0], side, deg, sec)
    out['near_laces'] = (px(263, 640, LACE_DEPTH['near_laces']), PFW, 9.0, 1.7)
    return out


# The raised boot is brought nearer the camera, straight along its line of
# sight and smaller by as much, so it can turn without its heel going into the
# chair's back: from the title's camera it looks just the same. The shin comes
# with it, less and less towards the knee. It's done last, when the light is
# baked, so the light's the same too.
NEARER = .97
SHIN = (V3(499, 457, 0), V3(675, 369, 0))   # the shin's middle in the photo, from the knee to the hem


def nearer(p, material, group):
    p = np.asarray(p, float)
    if group == 'far_boot':
        k = np.full(len(p), NEARER)
    elif material in ('jeans', 'plain'):
        xy, z = photo_xy(p)
        a, b = SHIN[0][:2], SHIN[1][:2]
        along = (xy - a) @ (b - a) / ((b - a) @ (b - a))
        off = np.abs((xy - a) @ np.array([-(b - a)[1], (b - a)[0]])) / np.linalg.norm(b - a)
        s = np.clip(along / .85, 0, 1) * np.clip((90 - off) / 25, 0, 1) * (z < 3.64)
        k = 1 - (1 - NEARER) * s * s * (3 - 2 * s)
    else:
        return p
    return PPOS + (p - PPOS) * k[:, None]


LACE_DEPTH = {'near_laces': 2.950, 'far_laces': 3.440}
LACE_GROUP = {'near_laces': 'near_laces', 'far_laces': 'far_boot'}


def card(name, box):
    """Free laces: one flat quad, cut out."""
    x0, y0, x1, y1 = box
    d = LACE_DEPTH[name]
    v = np.array([px(x0, y0, d), px(x1, y0, d), px(x1, y1, d), px(x0, y1, d)])
    n = np.tile(norm(-PFW + V3(0, .8, 0) - PR * .3), (4, 1))
    m = Mesh(v, n, np.ones((4, 3)), np.array([[0, 3, 2], [0, 2, 1]]), name, LACE_GROUP[name])
    m.at = nearer(v, name, m.group)
    return m


def rotate(p, origin, axis, degrees):
    a = math.radians(degrees)
    q = p - origin
    return origin + q * math.cos(a) + np.cross(axis, q) * math.sin(a) + np.outer(q @ axis, axis) * (1 - math.cos(a))


# ---------------------------------------------------------------------------
# What's never seen is left out: every triangle is looked for from all over
# the camera's drift (and a little past it), with what moves turned as far as
# it could be, and with the scene reframed.

DRIFT_SWAY, DRIFT_BOB = 2.5, .8
REACH = 16.0                        # degrees either way: more than their swing, for what may push them later
REFRAME_PX, REFRAME_DOLLY = 40, .12 # how far the framing may move the view, and the camera in or out


def check_clear(moves):
    """What moves must not go through anything, as far as REACH."""
    still = m3.Manifold.batch_boolean([solid_at(s, lambda p: p) for s in solids if s.group == 'still'], m3.OpType.Add)
    solid_of = lambda q, f: m3.Manifold(m3.Mesh(np.asarray(q, np.float32), np.asarray(f, np.uint32)))
    moving = {s.group: s for s in solids if s.group != 'still'}
    for box, name in ((NEAR_LACES, 'near_laces'), (FAR_LACES, 'far_laces')):
        c = card(name, box)
        moving[name] = c
    for name, s in moving.items():
        group = LACE_GROUP.get(name, name)
        o, axis = moves[group][:2]
        for part in (-1, -.7, -.4, 0, .4, .7, 1):
            turned = REACH * part
            if name in LACE_GROUP:
                v = np.vstack([s.at, s.at + PFW * .001])
                f = [(0, 1, 2), (0, 2, 3), (4, 6, 5), (4, 7, 6)] + [q for i in range(4) for q in ((i, (i + 1) % 4 + 4, (i + 1) % 4), (i, i + 4, (i + 1) % 4 + 4))]
                f = np.array(f)
                if np.einsum('ij,ij->i', v[f[:, 0]], np.cross(v[f[:, 1]], v[f[:, 2]])).sum() < 0:
                    f = f[:, ::-1].copy()
                m = solid_of(rotate(v, o, axis, turned), f)
                others = [still] + [solids_moved(moving[g], moves, a) for g in ('near_boot', 'far_boot')
                                    for a in ((turned,) if g == group else (-REACH, 0, REACH))]
            else:
                m = solids_moved(s, moves, turned)
                others = [still]
            through = max((m ^ x).volume() for x in others)
            if through > 1e-9:
                print(f'  {name} goes through something, turned {turned:+.0f} degrees: {through * 1e6:.2f} cm3')


def solids_moved(s, moves, degrees):
    return solid_at(s, lambda p: rotate(p, *moves[s.group][:2], degrees))


def solid_at(s, move):
    m = s.manifold().to_mesh()
    P = np.asarray(m.vert_properties, float)
    v = move(nearer(P[:, :3], s.material, s.group))
    return m3.Manifold(m3.Mesh(np.hstack([v, P[:, 3:]]).astype(np.float32), m.tri_verts, m.merge_from_vert, m.merge_to_vert))


def drifted(sway, bob):
    """Where the camera is, seen from the scene, at a moment of its drift."""
    a, b = math.radians(sway), math.radians(bob)
    ry = np.array([[math.cos(a), 0, math.sin(a)], [0, 1, 0], [-math.sin(a), 0, math.cos(a)]])
    rx = np.array([[1, 0, 0], [0, math.cos(b), -math.sin(b)], [0, math.sin(b), math.cos(b)]])
    return ry @ rx


def with_neighbours(meshes, kept, cam):
    """What's seen, and what shares an edge with it and faces us: a sliver
    can show for a moment between the ones looked at."""
    edges = {}
    names = [[[tuple(np.round(p, 6)) for p in t] for t in m.at[m.f]] for m in meshes]
    for tris, sel in zip(names, kept):
        for t in np.nonzero(sel)[0]:
            for k in range(3):
                edges[frozenset((tris[t][k], tris[t][(k + 1) % 3]))] = True
    out = []
    for m, tris, sel in zip(meshes, names, kept):
        sel = sel.copy()
        p = m.at[m.f]
        n = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
        n /= np.maximum(np.linalg.norm(n, axis=1), 1e-12)[:, None]
        away = p.mean(1) - cam.pos
        facing = (n * away).sum(1) / np.linalg.norm(away, axis=1) < .06
        for t in np.nonzero(~sel & facing)[0]:
            sel[t] = any(frozenset((tris[t][k], tris[t][(k + 1) % 3])) in edges for k in range(3))
        out.append(sel)
    return out


def seen(meshes, cam, moves, stage):
    """For each mesh, which of its triangles are ever seen."""
    def grid(per_pixel):
        # wider than the screen: turning the camera is looking elsewhere in this
        m = REFRAME_PX
        x, y = np.meshgrid(np.arange(-m, SCREEN_W + m, 1 / per_pixel) + .5 / per_pixel, np.arange(-m, SCREEN_H + m, 1 / per_pixel) + .5 / per_pixel)
        return cam.ray(x.ravel(), y.ravel())
    fine, screen = grid(3), grid(1)
    counts = [np.zeros(len(m.f), int) for m in meshes]
    starts = np.cumsum([0] + [len(m.f) for m in meshes])
    # looked for closely at a few moments, and then at many, a ray to a pixel
    poses = [(s * 1.1, b * 1.2, 0, p, q, fine) for s in (-1, 0, 1) for b in (-1, 1) for p, q in ((-1, 1), (0, 0), (1, -1), (-1, -1), (1, 1))]
    poses += [(s, 0, back, 0, 0, fine) for s in (-1, 1) for back in (-1, 1)]
    poses += [(math.sin(k * .61), math.sin(k * .95), 0, math.sin(k * 2.7), math.sin(k * 1.3), screen) for k in range(260)]
    poses += [(math.sin(k * .73), math.sin(k * 1.1), math.sin(k * 1.9), math.sin(k * 2.3), math.sin(k * 1.7), screen) for k in range(300)]
    outside = 0
    for sway, bob, back, near, far, base in poses:
        sway, bob = sway * DRIFT_SWAY, bob * DRIFT_BOB
        turned = {'near_boot': near * REACH, 'far_boot': far * REACH}
        tris = []
        for m in meshes:
            v = m.at
            if m.group in moves:
                v = rotate(v, *moves[m.group][:2], turned[m.group])
            tris.append(v[m.f])
        scene = rtcore_scene.EmbreeScene()
        TriangleMesh(scene, np.concatenate(tris).astype(np.float32))
        turn = stage.T @ drifted(sway, bob) @ stage          # the drift's in the stage's axes
        away = -cam.fwd * ((FOCUS - cam.pos) @ cam.fwd) * REFRAME_DOLLY * back
        o = FOCUS + (cam.pos + away - FOCUS) @ turn
        d = (base @ turn).astype(np.float32)
        hit = np.asarray(scene.run(np.broadcast_to(o, d.shape).astype(np.float32).copy(), d, query='INTERSECT'))
        outside += int((hit < 0).sum())
        n = np.bincount(hit[hit >= 0], minlength=starts[-1])
        for k in range(len(meshes)):
            counts[k] = np.maximum(counts[k], n[starts[k]:starts[k + 1]])
    if outside:
        print(f'  {outside} rays found nothing: the backdrop does not fill the screen')
    return with_neighbours(meshes, [c >= 1 for c in counts], cam)


def mend(meshes):
    """Where a vertex sits partway along another triangle's edge, that triangle
    is cut there, so both sides of the edge have it."""
    from scipy.spatial import cKDTree
    # first, what's a hair apart is made one
    allv = np.concatenate([m.v for m in meshes])
    root = np.arange(len(allv))
    def find(i):
        while root[i] != i:
            root[i] = root[root[i]]; i = root[i]
        return i
    for i, j in cKDTree(allv).query_pairs(6e-4):
        a, b = find(i), find(j)
        root[max(a, b)] = min(a, b)
    allv = allv[[find(i) for i in range(len(allv))]]
    at = 0
    for m in meshes:
        m.v = allv[at:at + len(m.v)].copy(); at += len(m.v)
        a, b, c = (m.v[m.f[:, k]] for k in range(3))
        ok = (np.abs(a - b).max(1) > 1e-7) & (np.abs(b - c).max(1) > 1e-7) & (np.abs(a - c).max(1) > 1e-7)
        m.f = m.f[ok]
        if hasattr(m, 'face'):
            m.face = m.face[ok]
    for _ in range(40):
        pts = np.unique(np.concatenate([m.v for m in meshes]), axis=0)
        cuts = 0
        for m in meshes:
            tri = m.v[m.f]
            for k in range(3):
                a, b = tri[:, k], tri[:, (k + 1) % 3]
                d = b - a
                L2 = (d ** 2).sum(1)
                todo = {}
                for t in range(len(tri)):
                    lo, hi = np.minimum(a[t], b[t]) - .0006, np.maximum(a[t], b[t]) + .0006
                    q = pts[((pts >= lo) & (pts <= hi)).all(1)]
                    if not len(q) or L2[t] < 1e-12:
                        continue
                    s = (q - a[t]) @ d[t] / L2[t]
                    off = np.linalg.norm(q - a[t] - s[:, None] * d[t], axis=1)
                    ok = (s > 1e-4) & (s < 1 - 1e-4) & (off < min(.0011 * math.sqrt(L2[t]), .00055))
                    ok &= (np.linalg.norm(q - a[t], axis=1) > 2e-5) & (np.linalg.norm(q - b[t], axis=1) > 2e-5)
                    if ok.any():
                        i = np.nonzero(ok)[0][0]
                        todo[t] = (q[i], s[i])
                if todo:
                    f = [list(x) for x in m.f]
                    for t, (q, s) in todo.items():
                        i, j, o = m.f[t][k], m.f[t][(k + 1) % 3], m.f[t][(k + 2) % 3]
                        new = len(m.v)
                        m.v = np.vstack([m.v, q]); m.n = np.vstack([m.n, norm(m.n[i] * (1 - s) + m.n[j] * s)])
                        m.c = np.vstack([m.c, m.c[i] * (1 - s) + m.c[j] * s])
                        if hasattr(m, 'uv'):
                            m.uv = np.vstack([m.uv, m.uv[i] * (1 - s) + m.uv[j] * s])
                        f[t] = [i, new, o]; f.append([new, j, o])
                        cuts += 1
                    m.f = np.array(f)
                    break
        if not cuts:
            return
    print('  mend: some cracks left')


def keep(m, sel):
    f = m.f[sel]
    used, inv = np.unique(f, return_inverse=True)
    out = Mesh(m.v[used], m.n[used], m.c[used], inv.reshape(-1, 3), m.material, m.group)
    out.at = m.at[used]
    if hasattr(m, 'face'):
        out.face = m.face[sel]
    return out


# ---------------------------------------------------------------------------
# The bake: the light at each vertex, times its colour

BACKREST_TINT = srgb('fff4f8')
# What shines: how much, and how tightly
LIFT = {'face': 1.3}                 # under the seat, but we want to see him
SHEEN = {'near_boot': (1.1, 9), 'far_boot': (1.1, 9), 'jacket': (.9, 8), 'jeans': (.55, 5), 'frame': (.2, 10)}


def paint_backrest(t, drawn, light):
    """The light on the backrest, texel by texel: a leg's shadow has an edge."""
    m = next(m for m in drawn if m.material == 'backrest')
    scene = rtcore_scene.EmbreeScene()
    TriangleMesh(scene, m.v[m.f].astype(np.float32))
    (w, h), (x0, y0, x1, y1) = t.size, t.box
    X, Y = np.meshgrid(x0 + (np.arange(w) + .5) / w * (x1 - x0), y0 + (np.arange(h) + .5) / h * (y1 - y0))
    d = PFW + PR * ((X.ravel() - PHOTO_W / 2) / PF)[:, None] - PU * ((Y.ravel() - PHOTO_H / 2) / PF)[:, None]
    r = scene.run(np.broadcast_to(PPOS, d.shape).astype(np.float32).copy(), d.astype(np.float32), output=1)
    hit = np.nonzero(r['primID'] >= 0)[0]
    f, u, v = m.f[r['primID'][hit]], r['u'][hit], r['v'][hit]
    n = m.n[f[:, 0]] * (1 - u - v)[:, None] + m.n[f[:, 1]] * u[:, None] + m.n[f[:, 2]] * v[:, None]
    n /= np.linalg.norm(n, axis=1)[:, None]
    p = PPOS + d[hit] * r['tfar'][hit][:, None] + n * .004
    lit = np.maximum(KEY * light.key(p, n)[:, None] + light.sky(p, n)[0], SHADE_FLOOR)
    grey = to_srgb(to_linear(WHITE) * tone(lit)).mean(1)
    from scipy.interpolate import NearestNDInterpolator
    fill = NearestNDInterpolator(np.stack([X.ravel()[hit], Y.ravel()[hit]], 1), grey)(X, Y)
    t.img = Image.fromarray(np.repeat(np.round(fill * 255).astype(np.uint8)[..., None], 3, 2))


def bake(meshes, light, all_meshes):
    """Two passes: the first for what each triangle sends on, the second for keeps."""
    def points(m):
        # A little off the surface and in from the vertex, so a vertex in a
        # corner is as dark as the corner, not as what it touches.
        mid, n = np.zeros_like(m.v), np.zeros(len(m.v))
        c = m.v[m.f].mean(1)
        for k in range(3):
            np.add.at(mid, m.f[:, k], c); np.add.at(n, m.f[:, k], 1)
        mid /= np.maximum(n, 1)[:, None]
        return m.v + (mid - m.v) * .22 + m.n * .005
    sent = []
    for m in all_meshes:
        p = m.v[m.f].mean(1); n = m.n[m.f].mean(1); n /= np.maximum(np.linalg.norm(n, axis=1), 1e-9)[:, None]
        s, _ = light.sky(p + n * .004, n)
        sent.append(KEY * light.key(p + n * .004, n)[:, None] + s)
    light.lit = np.concatenate(sent)
    for m in meshes:
        p = points(m)
        s, _ = light.sky(p, m.n)
        m.key = light.key(p, m.n)
        m.light = KEY * m.key[:, None] + s


# ---------------------------------------------------------------------------
# The file

class Glb:
    def __init__(self):
        self.bin = b''
        self.j = {'asset': {'version': '2.0', 'generator': 'chair_scene.py'}, 'scene': 0, 'scenes': [{'name': 'chair', 'nodes': [], 'extras': {'background': 'f094bd'}}],
                  'nodes': [], 'meshes': [], 'materials': [], 'accessors': [], 'bufferViews': [], 'buffers': [{}], 'cameras': [],
                  'images': [], 'textures': [], 'samplers': [{'magFilter': 9729, 'minFilter': 9729, 'wrapS': 33071, 'wrapT': 33071}]}

    def view(self, data, **kw):
        self.bin += b'\0' * (-len(self.bin) % 4)
        self.j['bufferViews'].append(dict(buffer=0, byteOffset=len(self.bin), byteLength=len(data), **kw))
        self.bin += data
        return len(self.j['bufferViews']) - 1

    def accessor(self, a, kind, ctype, **kw):
        a = np.ascontiguousarray(a)
        self.j['accessors'].append(dict(bufferView=self.view(a.tobytes(), target=34963 if kind == 'SCALAR' else 34962), componentType=ctype, count=len(a), type=kind, **kw))
        return len(self.j['accessors']) - 1

    def material(self, name, image=None, cutout=False):
        m = {'name': name, 'pbrMetallicRoughness': {'metallicFactor': 0, 'roughnessFactor': 1}, 'extensions': {'KHR_materials_unlit': {}}}
        self.j['extensionsUsed'] = ['KHR_materials_unlit']
        if image is not None:
            self.j['images'].append({'name': name, 'mimeType': 'image/png', 'bufferView': self.view(image)})
            self.j['textures'].append({'sampler': 0, 'source': len(self.j['images']) - 1})
            m['pbrMetallicRoughness']['baseColorTexture'] = {'index': len(self.j['textures']) - 1}
        if cutout:
            m['alphaMode'] = 'MASK'
        self.j['materials'].append(m)
        return len(self.j['materials']) - 1

    def mesh(self, name, v, colour, f, uv, material):
        """One mesh; corners that are the same in every way are made one."""
        cols = [np.round(v, 6), np.round(colour, 4)] + ([np.round(uv, 5)] if uv is not None else [])
        _, first, inv = np.unique(np.hstack(cols), axis=0, return_index=True, return_inverse=True)
        order = np.argsort(first); rank = np.empty_like(order); rank[order] = np.arange(len(order))
        first = first[order]
        f = rank[np.ravel(inv)][f]
        f = f[(f[:, 0] != f[:, 1]) & (f[:, 1] != f[:, 2]) & (f[:, 0] != f[:, 2])]
        p = v[first].astype(np.float32)
        at = {'POSITION': self.accessor(p, 'VEC3', 5126, min=[float(x) for x in p.min(0)], max=[float(x) for x in p.max(0)]),
              'COLOR_0': self.accessor(colour[first].astype(np.float32), 'VEC3', 5126)}
        if uv is not None:
            at['TEXCOORD_0'] = self.accessor(uv[first].astype(np.float32), 'VEC2', 5126)
        self.j['meshes'].append({'name': name, 'primitives': [{'attributes': at, 'indices': self.accessor(f.astype(np.uint16).ravel(), 'SCALAR', 5123), 'material': material, 'mode': 4}]})
        return len(self.j['meshes']) - 1

    def node(self, root=True, **kw):
        self.j['nodes'].append(kw)
        if root:
            self.j['scenes'][0]['nodes'].append(len(self.j['nodes']) - 1)
        return len(self.j['nodes']) - 1

    def write(self, path):
        self.bin += b'\0' * (-len(self.bin) % 4)
        self.j['buffers'][0]['byteLength'] = len(self.bin)
        text = json.dumps(self.j, separators=(',', ':')).encode()
        text += b' ' * (-len(text) % 4)
        with open(path, 'wb') as fh:
            fh.write(struct.pack('<III', 0x46546C67, 2, 28 + len(text) + len(self.bin)))
            fh.write(struct.pack('<II', len(text), 0x4E4F534A) + text + struct.pack('<II', len(self.bin), 0x004E4942) + self.bin)


def quaternion(m):
    """A rotation matrix (columns are where the axes go) as x, y, z, w."""
    K = np.array([[m[0, 0] - m[1, 1] - m[2, 2], 0, 0, 0], [m[0, 1] + m[1, 0], m[1, 1] - m[0, 0] - m[2, 2], 0, 0],
                  [m[0, 2] + m[2, 0], m[1, 2] + m[2, 1], m[2, 2] - m[0, 0] - m[1, 1], 0], [m[2, 1] - m[1, 2], m[0, 2] - m[2, 0], m[1, 0] - m[0, 1], np.trace(m)]]) / 3
    w, v = np.linalg.eigh(K)
    return v[:, -1]


def main(path):
    make_chair(); make_legs(); make_body(); make_boots()
    cam = Screen(*CAMERA)
    back = Backdrop(cam)
    stage = np.stack([back.x, V3(0, 1, 0), back.z])     # the chair's axes to the stage's
    meshes = join(back)
    pictures = decals()
    moves = movers()

    # The floor joined to the figure, and the rest of the backdrop.
    floor = next(m for m in meshes if m.material == 'floor')
    meshes = [m for m in meshes if m.material != 'floor']
    floor = keep(floor, (floor.face < len(back.faces)) & (np.abs(floor.v[floor.f][:, :, 1]) < .002).all(1))
    tiles = {}                                            # tile: [positions, uvs] by triangle
    for tri, face in zip(floor.f, floor.face):
        tile, corners, uvs = back.faces[int(face)]
        p = floor.v[tri]
        a, b, c = corners
        M = np.stack([b - a, c - a], 1)
        w = np.linalg.lstsq(M, (p - a).T, rcond=None)[0]
        uv = uvs[0] + w.T @ np.stack([uvs[1] - uvs[0], uvs[2] - uvs[0]])
        tiles.setdefault(tile, []).append((p, uv))
    for i, j, (a, b, c, d) in back.cells():
        if back.is_floor(i):
            continue
        tile, uv = back.tile(i, j)
        q = np.array([a, b, c, d])
        for k in ([0, 2, 1], [0, 3, 2]):
            tiles.setdefault(tile, []).append((q[k], uv[k]))
    backs = {}
    for tile, tris in tiles.items():
        v = np.concatenate([t[0] for t in tris]); uv = np.concatenate([t[1] for t in tris])
        m = Mesh(v, np.tile(V3(0, 1, 0), (len(v), 1)), np.ones((len(v), 3)), np.arange(len(v)).reshape(-1, 3), 'backdrop', 'still')
        m.uv, m.past_frame = uv, back.past_frame(tile)
        backs[tile] = m

    everything = meshes + list(backs.values())
    mend(everything)
    for m in everything:
        m.at = nearer(m.v, m.material, m.group)
    check_clear(moves)
    # The light. The laces are too thin to shade anything, the green sheet's only
    # paint, and the backdrop past the frame is left out: the light in the frame
    # doesn't change with how far the set reaches.
    solid_ones = [m for m in everything if m.material != 'green' and not getattr(m, 'past_frame', False)]
    albedo = np.concatenate([to_linear(m.c[m.f].mean(1)) * (.55 if m.material in ('near_boot', 'far_boot') else 1) if m.material != 'backdrop'
                             else np.tile(to_linear(PINK) * .5 + to_linear(GREEN) * .5, (len(m.f), 1)) for m in solid_ones])
    for m, a in zip(solid_ones, np.split(albedo, np.cumsum([len(m.f) for m in solid_ones])[:-1])):
        if m.material in ('near_boot', 'far_boot'):
            a[:] = to_linear(LEATHER)
    light = Light(np.concatenate([m.v[m.f] for m in solid_ones]), albedo, back)
    cards = [card('near_laces', NEAR_LACES), card('far_laces', FAR_LACES)]
    looked = seen(everything, cam, moves, stage)       # (not the laces: they have holes)
    drawn = [keep(m, s) for m, s in zip(meshes, looked) if s.any()] + cards
    paint_backrest(pictures['backrest'], drawn, light)
    bake(drawn, light, solid_ones)
    pictures_back = paint_tiles(back, Paint(cam), light)

    glb = Glb()
    to_stage = lambda p: p @ stage.T
    nodes = {}
    for name, (o, axis, deg, sec) in moves.items():
        x = norm(axis); y = norm(V3(0, 1, 0) - x * x[1]); z = np.cross(x, y)
        R = stage @ np.stack([x, y, z], 1)
        nodes[name] = (o, R, dict(name=name + '_swing', translation=[float(q) for q in to_stage(o)], rotation=[float(q) for q in quaternion(R)],
                                  extras={'behaviors': [{'kind': 'swing', 'degrees': deg, 'seconds': sec}]}, children=[]))
    order = ['near_laces', 'near_boot', 'far_laces', 'far_boot', 'jeans', 'plain', 'denim', 'jacket', 'face', 'seat', 'backrest', 'frame', 'green']
    stats = []
    for m in sorted(drawn, key=lambda m: order.index(m.material)):
        lit = np.maximum(m.light * LIFT.get(m.material, 1.0), SHADE_FLOOR)
        if m.material == 'backrest':
            lit = to_linear(BACKREST_TINT) / to_linear(m.c)
        elif m.material == 'green':
            lit[:] = 1 / .88                            # as the shoulder leaves it: its own colour
        elif m.material in SHEEN:
            strong, tight = SHEEN[m.material]
            lit = lit + strong * np.maximum(m.n @ light.half, 0)[:, None] ** tight * np.minimum(m.key / .5, 1)[:, None]
        colour = to_linear(m.c) * (tone(lit) if m.material != 'backrest' else lit)
        t = pictures.get(m.material)
        uv = None
        if t is not None:
            uv = t.uv(m.v)
            if t.mask is not None:
                uv = np.array([(0, 0), (1, 0), (1, 1), (0, 1)], float)
            colour = np.clip(colour / float(to_linear(t.gain) if t.gain <= 1 else 1 / to_linear(1 / t.gain)), 0, 1)
        mat = glb.material(m.material, t and t.png(clear=t.mask is not None), t is not None and t.mask is not None)
        if m.group in nodes:
            o, R, node = nodes[m.group]
            v = to_stage(m.at - o) @ R
            node['children'].append(glb.node(False, name=m.material, mesh=glb.mesh(m.material, v, np.clip(colour, 0, 1), m.f, uv, mat)))
        else:
            glb.node(name=m.material, mesh=glb.mesh(m.material, to_stage(m.at), np.clip(colour, 0, 1), m.f, uv, mat))
        stats.append((m.material, len(m.f)))
    for name, (o, R, node) in nodes.items():
        glb.node(**node)
    # The backdrop: the pipeline's background, drawn first and without depth,
    # which is cheap. Everything else stands on it or in front of it.
    looked_back = dict(zip(backs, looked[len(meshes):]))
    # A little darker to the corners, and even behind the title and PRESS START.
    shade = lambda xy: (1 - .11 * np.clip(((xy[:, 0] - 160) / 185) ** 2 + ((xy[:, 1] - 120) / 145) ** 2 - .62, 0, 1)[:, None])
    plain_tris = {}                                       # by colour: the tiles that are all one colour have no texture
    set_nodes = []
    for tile, m in sorted(backs.items()):
        sel = looked_back[tile] | m.past_frame
        k, pal = to_palette(pictures_back[tile], fixed=PINKS)
        f = m.f[sel]
        colour = to_linear(np.ones((len(m.v), 3)) * shade(cam.xy(m.v)[0]))
        if (k == k[0, 0]).all():
            plain = tuple(pal[k[0, 0]])
            plain_tris.setdefault(plain, []).append((m.v[f].reshape(-1, 3), to_linear(to_srgb(colour) * plain)[f].reshape(-1, 3)))
            continue
        mat = glb.material('backdrop_%d%d' % tile, png(k, pal))
        set_nodes.append(glb.node(False, name='backdrop_%d%d' % tile, mesh=glb.mesh('backdrop_%d%d' % tile, to_stage(m.v), colour, f, m.uv, mat)))
        stats.append(('backdrop_%d%d' % tile, len(f)))
    for plain, parts in plain_tris.items():
        name = 'backdrop_pink' if plain[0] > plain[1] else 'backdrop_green'
        v, c = (np.concatenate([p[k] for p in parts]) for k in (0, 1))
        set_nodes.append(glb.node(False, name=name, mesh=glb.mesh(name, to_stage(v), c, np.arange(len(v)).reshape(-1, 3), None, glb.material(name))))
        stats.append((name, len(v) // 3))
    glb.node(name='backdrop', children=set_nodes, extras={'background': True})
    # The camera, and what it drifts round.
    R = stage @ np.stack([cam.right, cam.up, -cam.fwd], 1)
    glb.j['cameras'].append({'type': 'perspective', 'perspective': {'yfov': 2 * math.atan(SCREEN_H / 2 / cam.f), 'aspectRatio': 4 / 3, 'znear': .1, 'zfar': 30.0}})
    glb.node(name='camera', camera=0, translation=[float(q) for q in to_stage(cam.pos)], rotation=[float(q) for q in quaternion(R)])
    glb.node(name='focus', translation=[float(q) for q in to_stage(FOCUS)])
    glb.write(path)
    print(f'{path}: {sum(n for _, n in stats)} triangles, {len(glb.j["textures"])} textures')
    print('  ' + ', '.join(f'{a} {b}' for a, b in stats))


def tone(e):
    """The light's shoulder: bright stays short of white."""
    return e / (1 + e * .12)


if __name__ == '__main__':
    if len(sys.argv) != 2:
        sys.exit(__doc__.split('\n\n')[1])
    main(sys.argv[1])
