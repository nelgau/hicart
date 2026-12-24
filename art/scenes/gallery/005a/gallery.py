#!/usr/bin/env python3
"""The gallery: the room around the umbrella, for the title screen.

    python3 gallery.py [OUT.glb]

writes the scene (gallery.glb by default). Needs numpy and Pillow, as the
converter's preview does; nothing else. It runs in under half a minute, most of
it the light.

How it goes, top to bottom:

  1. THE CAMERA    and two helpers that go between the floor and the screen,
                   so things on the floor can be placed by screen pixel.
  2. THE ROOM      the plan: where the walls stand. Metres.
  3. THE LIGHT     a small ray-caster: what every vertex sees of a lit ceiling,
                   with the walls, the plinth and the umbrella in the way and
                   the light bouncing between them.
  4. THE MESHER    a constrained Delaunay triangulation. Every surface is one
                   flat outline with its marks (a seam, a strip of light, the
                   tape) cut into it, so nothing lies on anything and there
                   are no T-junctions.
  5. THE CLOTH     the drop cloth's folds, as a height at each place.
  6. TEXTURES      the cloth's folds and the floorboards, 16 colours each.
  7. THE SURFACES  each wall, the floor, the plinth.
  8. THE FILE      a .glb writer.

To change a colour, look for PAINT. To change the layout, THE ROOM; what hangs
off it follows.
"""

import io
import json
import math
import struct
import sys

import numpy as np
from PIL import Image

OUT = sys.argv[1] if len(sys.argv) > 1 else "gallery.glb"
rng = np.random.default_rng(20130516)       # the day it was posted


def srgb_to_linear(c):
    c = np.asarray(c, float)
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def linear_to_srgb(c):
    c = np.clip(np.asarray(c, float), 0, None)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - 0.055)


def paint(r, g, b):
    """A colour given as it looks on the screen, 0 to 255, in linear light."""
    return srgb_to_linear(np.array([r, g, b]) / 255)


def smoothstep(a, b, x):
    t = np.clip((np.asarray(x, float) - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


# ---------------------------------------------------------------------------
# 1. THE CAMERA
#
# Held where the phone was: standing, a little above the umbrella's middle,
# looking slightly down (6.7 degrees in the Vine, worked out from how its
# upright lines lean together).

W, H = 320, 240
YFOV = math.radians(40)
FOCAL = (H / 2) / math.tan(YFOV / 2)        # pixels
EYE = np.array([0.0, 1.57, 2.60])
PITCH = math.radians(-6.6)

FORWARD = np.array([0, math.sin(PITCH), -math.cos(PITCH)])
UP = np.array([0, math.cos(PITCH), math.sin(PITCH)])
RIGHT = np.array([1.0, 0, 0])


def to_screen(p):
    """World to screen pixels (s across, t down), the camera at rest."""
    d = np.atleast_2d(np.asarray(p, float)) - EYE
    depth = d @ FORWARD
    out = np.stack([W / 2 + FOCAL * (d @ RIGHT) / depth, H / 2 - FOCAL * (d @ UP) / depth], -1)
    return out[0] if np.ndim(p) == 1 else out


def on_floor(st, y=0.0):
    """Screen pixels to the place on the floor (or at height y) seen there."""
    st = np.asarray(st, float)
    s, t = st[..., 0], st[..., 1]
    d = (FORWARD + ((s - W / 2) / FOCAL)[..., None] * RIGHT + ((H / 2 - t) / FOCAL)[..., None] * UP)
    k = (y - EYE[1]) / d[..., 1]
    return EYE + k[..., None] * d


# ---------------------------------------------------------------------------
# 2. THE ROOM: corners as (x, z), looking down from above. The camera's at +z.

UMBRELLA = np.array([0.0, 1.15, 0.0])       # its centre
UMBRELLA_SIZE = 1.1
UMBRELLA_TILT = -4.0                        # degrees back, to face the camera

SEAM = np.array([-1.97, -2.62])             # the left wall meets the standing panel
LEFT_END = np.array([-2.28, -0.70])         # the left wall, out of the frame
PANEL_END = np.array([-0.37, -2.56])        # the panel's free edge
PANEL_BACK = np.array([-0.33, -3.12])       # that edge's far side, on the back wall
CORNER = np.array([2.07, -3.12])            # back wall and right wall
RIGHT_END = np.array([1.62, -1.16])         # the right wall stops short...
RIGHT_BACK = np.array([1.785, -1.12])       # ...and shows its end
FAR_LEFT = np.array([2.62, -4.30])          # the rest of the gallery, past it
FAR_RIGHT = np.array([4.60, -4.30])
WALL_TOP = 3.35                             # over the top of the frame
GAP = 0.046                                 # the dark gap under the left walls

PLINTH_W, PLINTH_D, PLINTH_TOP = 0.70, 0.66, 0.90
PLINTH_TURN = math.radians(10.5)            # so its side comes and goes as the camera drifts
PLINTH_FRONT = np.array([0.0, -0.32])       # the middle of its front, on the floor


def turned(p):
    c, s = math.cos(PLINTH_TURN), math.sin(PLINTH_TURN)
    return PLINTH_FRONT + np.array([c * p[0] + s * p[1], -s * p[0] + c * p[1]])


PL_FL, PL_FR = turned((-PLINTH_W / 2, 0)), turned((PLINTH_W / 2, 0))
PL_BL, PL_BR = turned((-PLINTH_W / 2, -PLINTH_D)), turned((PLINTH_W / 2, -PLINTH_D))


def xyz(p, y=0.0):
    return np.array([p[0], y, p[1]])


# ---------------------------------------------------------------------------
# PAINT: what each thing would look like fully lit. White paint, all of it, but
# the phone saw a different white on every wall, and that's kept.

LEFT_WALL = paint(243, 236, 231)
PANEL = paint(236, 243, 249)
PANEL_EDGE = paint(255, 255, 255)
BACK_WALL = paint(233, 232, 239)
RIGHT_WALL = paint(214, 210, 211)
RIGHT_CAP = paint(223, 224, 235)
FAR_WALL = paint(246, 248, 250)
PLINTH = paint(232, 238, 234)
CLOTH = paint(252, 250, 241)
BOARDS = paint(255, 249, 241)
TAPE = paint(255, 60, 150)
FAR_FLOOR = paint(190, 184, 166)

# ---------------------------------------------------------------------------
# 3. THE LIGHT
#
# The room as a few plain shapes; rays from each vertex over the half of the
# world it faces. A ray that leaves the room finds the ceiling, with its banks
# of tubes, or the dimmer gallery behind the camera.

RAYS = 1536
CEILING = 3.7
TUBES = [       # banks of them: the middle (x, z) and half its size, how bright, what colour
    ((-1.25, -1.15, 0.75, 0.40), 9.0, (0.95, 1.00, 1.05)),      # left of centre, near the panel: the main light
    ((1.60, -1.75, 0.55, 0.35), 13.0, (1.00, 0.99, 1.02)),       # over the right corner
    ((2.10, 1.50, 0.80, 0.70), 5.0, (1.10, 1.00, 0.90)),        # behind the camera, warmer: finds the left wall
    ((-1.00, 2.20, 0.90, 0.60), 2.0, (0.96, 1.00, 1.05)),
    ((-0.20, 4.30, 1.30, 0.55), 7.0, (0.98, 1.00, 1.03)),       # well behind: puts the umbrella's shadow on the plinth
]


def shape(o, a, b, colour, disc=False):
    o, a, b = (np.asarray(v, float) for v in (o, a, b))
    n = np.cross(a, b)
    return {"o": o, "a": a, "b": b, "n": n / np.linalg.norm(n), "colour": np.asarray(colour), "disc": disc}


def upright(p, q, colour, y0=0.0, y1=WALL_TOP):
    return shape(xyz(p, y0), xyz(q - p, 0.0), (0, y1 - y0, 0), colour)


UMBRELLA_MEAN = paint(170, 120, 90)         # all its colours at once, spinning
_t = math.radians(UMBRELLA_TILT)
SHAPES = [
    upright(LEFT_END + (LEFT_END - SEAM), SEAM, LEFT_WALL),
    upright(SEAM, PANEL_END, PANEL),
    upright(PANEL_END, PANEL_BACK, PANEL_EDGE),
    upright(PANEL_BACK, CORNER, BACK_WALL),
    upright(CORNER, RIGHT_END, RIGHT_WALL),
    upright(RIGHT_END, RIGHT_BACK, RIGHT_CAP),
    upright(FAR_LEFT + (-0.6, 0), FAR_RIGHT, FAR_WALL),
    upright(PL_FL, PL_FR, PLINTH, 0, PLINTH_TOP),
    upright(PL_BL, PL_FL, PLINTH, 0, PLINTH_TOP),
    upright(PL_FR, PL_BR, PLINTH, 0, PLINTH_TOP),
    upright(PL_BR, PL_BL, PLINTH, 0, PLINTH_TOP),
    shape(xyz(PL_FL, PLINTH_TOP), xyz(PL_FR - PL_FL), xyz(PL_BL - PL_FL), PLINTH),
    shape((-7, 0, -7), (14, 0, 0), (0, 0, 14), 0.86 * CLOTH),
    shape(UMBRELLA, (UMBRELLA_SIZE / 2, 0, 0),
          (0, UMBRELLA_SIZE / 2 * math.cos(_t), UMBRELLA_SIZE / 2 * math.sin(_t)), UMBRELLA_MEAN, disc=True),
]


def half_world(n, count=RAYS):
    """Directions about a normal, thick where the light counts most."""
    k = np.arange(count)
    r1 = (k + 0.5) / count
    r2 = (k * 0.6180339887498949) % 1.0
    r, phi = np.sqrt(r1), 2 * np.pi * r2
    n = np.asarray(n, float) / np.linalg.norm(n)
    a = np.cross(n, (0, 1, 0) if abs(n[1]) < 0.9 else (1, 0, 0))
    a /= np.linalg.norm(a)
    b = np.cross(n, a)
    return (r * np.cos(phi))[:, None] * a + (r * np.sin(phi))[:, None] * b + np.sqrt(1 - r1)[:, None] * n


def box(x, z, cx, cz, hx, hz, soft=0.25):
    return (1 - smoothstep(hx - soft, hx + soft, np.abs(x - cx))) * (1 - smoothstep(hz - soft, hz + soft, np.abs(z - cz)))


def outside(p, d):
    """The light coming from where a ray leaves the room."""
    up = d[..., 1] > 0.02
    k = np.where(up, (CEILING - p[..., 1]) / np.where(up, d[..., 1], 1), 0)
    x, z = p[..., 0] + k * d[..., 0], p[..., 2] + k * d[..., 2]
    near = np.exp(-((np.hypot(x, z) / 7.0) ** 2))
    ceiling = (0.30 + 0.20 * near)[..., None] * np.array([0.98, 1.0, 1.04])
    for (cx, cz, hx, hz), strength, colour in TUBES:
        ceiling = ceiling + (strength * box(x, z, cx, cz, hx, hz))[..., None] * np.array(colour)
    behind = np.array([0.46, 0.45, 0.46])
    return np.where(up[..., None], ceiling, behind)


def gather(points, normal, bounce, rays=RAYS):
    """The light arriving at each point (they share a normal), red green blue."""
    points = np.asarray(points, float)
    dirs = half_world(normal, rays)
    out = np.zeros((len(points), 3))
    for start in range(0, len(points), 64):
        p = points[start:start + 64][:, None, :]
        nearest = np.full((p.shape[0], len(dirs)), np.inf)
        light = outside(p, np.broadcast_to(dirs, (p.shape[0],) + dirs.shape))
        for k, sh in enumerate(SHAPES):
            dn = dirs @ sh["n"]
            dn = np.where(np.abs(dn) < 1e-9, 1e-9, dn)
            t = ((sh["o"] - p) @ sh["n"]) / dn
            hit = p + t[..., None] * dirs - sh["o"]
            u, v = hit @ sh["a"] / (sh["a"] @ sh["a"]), hit @ sh["b"] / (sh["b"] @ sh["b"])
            inside = (u * u + v * v <= 1) if sh["disc"] else (u >= 0) & (u <= 1) & (v >= 0) & (v <= 1)
            closer = inside & (t > 1e-4) & (t < nearest)
            nearest = np.where(closer, t, nearest)
            if bounce is None:
                value = sh["colour"] * 0.45
            else:
                g = bounce[k]
                iu = np.clip(((u + 1) / 2 if sh["disc"] else u) * g.shape[1], 0, g.shape[1] - 1).astype(int)
                iv = np.clip(((v + 1) / 2 if sh["disc"] else v) * g.shape[0], 0, g.shape[0] - 1).astype(int)
                value = g[iv, iu]
            light = np.where(closer[..., None], value, light)
        out[start:start + 64] = light.mean(1)
    return out


def bounce_pass(previous):
    """The light each shape gives back, on a coarse grid."""
    out = []
    middle = np.array([0.0, 1.4, 0.8])
    for sh in SHAPES:
        nu, nv = (3, 3) if sh["disc"] else (10, 8)
        u, v = np.meshgrid((np.arange(nu) + 0.5) / nu, (np.arange(nv) + 0.5) / nv)
        if sh["disc"]:
            u, v = u * 2 - 1, v * 2 - 1
        p = sh["o"] + u[..., None] * sh["a"] + v[..., None] * sh["b"]
        n = sh["n"] if (middle - p.reshape(-1, 3).mean(0)) @ sh["n"] > 0 else -sh["n"]
        if sh["disc"]:
            n = np.array([0, 0, -1.0])      # the side the wall and the plinth see
        e = gather(p.reshape(-1, 3) + 0.01 * n, n, previous, 400)
        out.append((e * sh["colour"]).reshape(nv, nu, 3))
    return out


BOUNCE = None
for _ in range(3):
    BOUNCE = bounce_pass(BOUNCE)

EXPOSURE = 0.86


def lit(points, normal, colour, inset=None):
    """Painted and lit: linear colours for vertices on a flat surface.
    `inset` (a point inside the surface) pulls corners' samples a little way in,
    so a vertex in a corner isn't inside the next wall."""
    p = np.asarray(points, float) + 0.012 * np.asarray(normal)
    if inset is not None:
        p = p + 0.012 * (inset - p) / np.maximum(np.linalg.norm(inset - p, axis=1, keepdims=True), 1e-6)
    return EXPOSURE * gather(p, normal, BOUNCE) * colour


def film(c):
    """The phone's own curve: whites roll off softly, and a touch more contrast."""
    s = linear_to_srgb(c)
    s = np.where(s > 0.80, 0.80 + 0.19 * (1 - np.exp(-(s - 0.80) / 0.19)), s)
    return srgb_to_linear(np.clip(s, 0, 1))


# ---------------------------------------------------------------------------
# 4. THE MESHER: a constrained Delaunay triangulation, in two dimensions.


def cross2(a, b, c):
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def in_circle(a, b, c, p):
    ax, ay, bx, by, cx, cy = a[0] - p[0], a[1] - p[1], b[0] - p[0], b[1] - p[1], c[0] - p[0], c[1] - p[1]
    return ((ax * ax + ay * ay) * (bx * cy - cx * by) - (bx * bx + by * by) * (ax * cy - cx * ay)
            + (cx * cx + cy * cy) * (ax * by - bx * ay)) > 0


def in_polygon(p, poly):
    inside = False
    for i in range(len(poly)):
        (x0, y0), (x1, y1) = poly[i], poly[i - 1]
        if (y0 > p[1]) != (y1 > p[1]) and p[0] < (x1 - x0) * (p[1] - y0) / (y1 - y0) + x0:
            inside = not inside
    return inside


def triangulate(regions, lines=(), points=(), merge=1e-6):
    """Triangles filling `regions` (name -> outline, a list of 2D points), with
    an edge along every outline and every polyline in `lines`, and a vertex at
    each of `points`. Returns the vertices and, for each region, its triangles.
    A point on an outline becomes one of its vertices."""
    verts, lookup = [], {}

    def add(p):
        key = (round(p[0] / merge), round(p[1] / merge))
        if key not in lookup:
            lookup[key] = len(verts)
            verts.append((float(p[0]), float(p[1])))
        return lookup[key]

    segments = []
    for outline in regions.values():
        ids = [add(p) for p in outline]
        segments += [(ids[i - 1], ids[i]) for i in range(len(ids))]
    for line in lines:
        ids = [add(p) for p in line]
        segments += list(zip(ids, ids[1:]))
    for p in points:
        add(p)

    # Split segments where another vertex lies on them.
    split = set()
    for a, b in segments:
        if a == b:
            continue
        A, B = np.array(verts[a]), np.array(verts[b])
        d = B - A
        length2 = d @ d
        on = []
        for k, v in enumerate(verts):
            if k in (a, b):
                continue
            q = np.array(v) - A
            t = (q @ d) / length2
            if 1e-9 < t < 1 - 1e-9 and np.linalg.norm(q - t * d) < 1e-5 * math.sqrt(length2) + 1e-7:
                on.append((t, k))
        chain = [a] + [k for _, k in sorted(on)] + [b]
        split |= {(min(p, q), max(p, q)) for p, q in zip(chain, chain[1:])}

    # Bowyer and Watson: put the vertices in one at a time.
    # They're worked on a thousand across and nudged by less than anyone could
    # see, so no four are ever on one circle, nor three quite in a line.
    lo, hi = np.min(verts, 0), np.max(verts, 0)
    n = len(verts)
    big = (np.array(verts) - (lo + hi) / 2) * (1000 / float(np.max(hi - lo))) + rng.uniform(-1e-4, 1e-4, (n, 2))
    pts = [tuple(map(float, p)) for p in big] + [(-4e4, -3e4), (4e4, -3e4), (0.0, 4e4)]
    tris = {(n, n + 1, n + 2)}
    for k in rng.permutation(n):
        k = int(k)
        bad = [t for t in tris if in_circle(pts[t[0]], pts[t[1]], pts[t[2]], pts[k])]
        edges = {}
        for t in bad:
            for e in ((t[0], t[1]), (t[1], t[2]), (t[2], t[0])):
                edges[e] = True
        for t in bad:
            tris.discard(t)
        for (a, b) in edges:
            if (b, a) not in edges:
                tris.add((a, b, k))

    # Turn edges until every segment is one.
    def edge_map():
        m = {}
        for t in tris:
            for e in ((t[0], t[1]), (t[1], t[2]), (t[2], t[0])):
                m[e] = t
        return m

    m = edge_map()

    def flip(a, b):
        t0, t1 = m[(a, b)], m[(b, a)]
        c, d = next(v for v in t0 if v not in (a, b)), next(v for v in t1 if v not in (a, b))
        if cross2(pts[c], pts[d], pts[b]) <= 0 or cross2(pts[c], pts[d], pts[a]) >= 0:
            return False
        for t in (t0, t1):
            tris.discard(t)
        for t in ((c, a, d), (d, b, c)):
            tris.add(t)
            for e in ((t[0], t[1]), (t[1], t[2]), (t[2], t[0])):
                m[e] = t
        del m[(a, b)], m[(b, a)]
        return True

    for a, b in split:
        for _ in range(400):
            if (a, b) in m or (b, a) in m:
                break
            crossing = [e for e in m if e[0] < e[1] and not {a, b} & set(e) and (e[1], e[0]) in m
                        and cross2(pts[a], pts[b], pts[e[0]]) * cross2(pts[a], pts[b], pts[e[1]]) < 0
                        and cross2(pts[e[0]], pts[e[1]], pts[a]) * cross2(pts[e[0]], pts[e[1]], pts[b]) < 0]
            rng.shuffle(crossing)
            if not any(flip(int(e[0]), int(e[1])) for e in crossing):
                break
        if not ((a, b) in m or (b, a) in m):
            raise RuntimeError(f"no edge along {verts[a]} to {verts[b]}")

    # Delaunay again, but for the segments.
    for _ in range(12):
        turned_any = False
        for (a, b) in list(m):
            if a < b and (a, b) not in split and (a, b) in m and (b, a) in m:
                c = next(v for v in m[(a, b)] if v not in (a, b))
                d = next(v for v in m[(b, a)] if v not in (a, b))
                if in_circle(pts[a], pts[b], pts[c], pts[d]):
                    turned_any |= flip(a, b)
        if not turned_any:
            break

    out = {name: [] for name in regions}
    for t in sorted(tris):
        if max(t) >= n or cross2(pts[t[0]], pts[t[1]], pts[t[2]]) < 0.5:
            continue
        middle = np.mean([verts[k] for k in t], 0)
        for name, outline in regions.items():
            if in_polygon(middle, outline):
                out[name].append(t)
                break
    return np.array(verts), out


# ---------------------------------------------------------------------------
# The meshes, as they're made: name -> positions, linear colours, texture
# coordinates or None, triangles, and which texture.

MESHES = []
TEXTURES = []       # (name, Pillow image in mode P)


def mesh(name, positions, colours, triangles, uvs=None, texture=None):
    """Keeps the vertices the triangles use, once each."""
    used = sorted({k for t in triangles for k in t})
    if not used:
        return
    at = {k: i for i, k in enumerate(used)}
    MESHES.append({
        "name": name, "positions": np.asarray(positions, float)[used],
        "colours": np.clip(np.asarray(colours, float)[used], 0, 1),
        "uvs": None if uvs is None else np.asarray(uvs, float)[used],
        "triangles": [tuple(at[k] for k in t) for t in triangles], "texture": texture})


class Wall:
    """An upright surface from p to q, seen from the side `facing` is on: its
    own two dimensions are metres along, and height."""

    def __init__(self, p, q, facing=(0.0, 1.0)):
        self.p, self.q = np.asarray(p, float), np.asarray(q, float)
        self.length = float(np.linalg.norm(self.q - self.p))
        self.along = (self.q - self.p) / self.length
        n = np.array([-self.along[1], self.along[0]])
        if n @ (np.asarray(facing, float) - self.p) < 0:
            n = -n
        self.normal = np.array([n[0], 0, n[1]])

    def at(self, uy):
        uy = np.atleast_2d(np.asarray(uy, float))
        xz = self.p + uy[:, :1] * self.along
        return np.stack([xz[:, 0], uy[:, 1], xz[:, 1]], -1)


def grid(us, ys):
    return [(u, y) for u in us for y in ys]


# ---------------------------------------------------------------------------
# 5. THE CLOTH
#
# Drop cloths, over nearly all of the floor. Everything here is placed in
# screen pixels (s across, t down) and turned into the place on the floor that
# is seen there, so it can be drawn to be looked at.


def curve(points, step=1.0):
    """A smooth line through points (Catmull-Rom), as many short pieces."""
    p = np.asarray(points, float)
    p = np.vstack([2 * p[0] - p[1], p, 2 * p[-1] - p[-2]])
    out = []
    for i in range(1, len(p) - 2):
        n = max(2, int(np.linalg.norm(p[i + 1] - p[i]) / step))
        t = np.linspace(0, 1, n, endpoint=False)[:, None]
        out.append(0.5 * (2 * p[i] + (p[i + 1] - p[i - 1]) * t
                          + (2 * p[i - 1] - 5 * p[i] + 4 * p[i + 1] - p[i + 2]) * t ** 2
                          + (3 * p[i] - p[i - 1] - 3 * p[i + 1] + p[i + 2]) * t ** 3))
    return np.vstack(out + [p[-2:-1]])


def floor_xz(st):
    p = on_floor(st)
    return p[..., [0, 2]]


# Where the walls' feet are on the screen.
S_SEAM = to_screen(xyz(SEAM))
S_LEFT = to_screen(xyz(LEFT_END))


def left_foot(s):
    """The point on the left wall's foot seen at column s."""
    k = (s - S_LEFT[0]) / (S_SEAM[0] - S_LEFT[0])
    return S_LEFT + k * (S_SEAM - S_LEFT)


PINCH = left_foot(9.0)      # the cloth's corner, bunched against the left wall
BOTTOM = 251.6              # how far down the floor goes: past the frame, for when the camera dips

# Its hem, from there, across the boards and out of the bottom of the frame.
HEM_POINTS = [(15, 198.6), (20, 200.5), (30, 203.5), (37, 209), (45, 217), (57, 226), (72, 236), (83, 244.4), (92, BOTTOM)]
HEM = curve([PINCH] + HEM_POINTS + [(100, 258)])

# Folds, traced from the Vine: a line, the height at its highest and its two
# widths in metres (the side toward the camera, which hangs steep, then the side
# away, which slopes), and how it grows: "pinch" starts sharp at its first point
# and opens out along its length, "both" fades out at both ends.
FOLDS = [
    # Left: out of the pinch, fanning to the right.
    (((11, 195.6), (36, 192.0), (64, 190.6), (94, 191.6), (130, 194.0)), 0.062, 0.055, 0.170, "pinch"),
    (((12, 196.6), (36, 196.8), (64, 199.2), (94, 204.0), (130, 212.0)), 0.070, 0.060, 0.170, "pinch"),
    (((34, 203.0), (58, 206.0), (82, 212.0), (100, 219.5), (120, 230.0)), 0.034, 0.045, 0.120, "pinch"),
    (((54, 185.8), (78, 184.4), (104, 185.4)), 0.020, 0.040, 0.090, "both"),
    (((54, 215.5), (74, 214.6), (94, 214.0)), 0.016, 0.040, 0.080, "both"),
    (((84, 229.0), (96, 222.0), (112, 217.5)), 0.022, 0.040, 0.070, "both"),
    # Right: long sweeps from behind the plinth, round to the foot of the right wall.
    (((186, 184.5), (222, 181.6), (244, 178.4), (260, 176.0)), 0.030, 0.050, 0.160, "both"),
    (((186, 184.0), (212, 189.5), (232, 199.0), (248, 208.0), (264, 215.0), (290, 221.0)), 0.074, 0.055, 0.260, "both"),
    (((186, 203.0), (212, 208.0), (232, 213.0), (256, 219.5), (276, 224.5)), 0.040, 0.050, 0.120, "both"),
    (((186, 218.0), (214, 220.0), (240, 224.6), (264, 229.0), (296, 231.0)), 0.056, 0.055, 0.130, "both"),
    (((186, 229.0), (216, 231.0), (244, 236.0), (272, 242.0), (300, 246.0)), 0.060, 0.060, 0.130, "both"),
    (((266, 177.0), (271, 186.0), (277, 197.0), (284, 208.0), (298, 220.0)), 0.034, 0.050, 0.070, "both"),
    (((292, 224.0), (308, 226.5), (330, 228.0)), 0.034, 0.045, 0.110, "both"),
]


def along_fold(n, kind):
    k = np.linspace(0, 1, n)
    if kind == "pinch":
        return np.clip(k * 2.2 + 0.12, 0, 1) ** 0.7 * (1 - 0.35 * k), np.clip(0.28 + 1.1 * k, 0, 1)
    swell = np.sin(np.pi * k) ** 0.6
    return swell, 0.45 + 0.55 * swell


FOLD_LINES = []
for line, height, front, back, kind in FOLDS:
    st = curve(line, 1.5)
    tall, wide = along_fold(len(st), kind)
    FOLD_LINES.append((floor_xz(st), height * tall, front * wide, back * wide))
HEM_XZ = floor_xz(HEM)
FEET_XZ = [np.array(a) for a in (LEFT_END, SEAM, PANEL_END, PANEL_BACK, CORNER, RIGHT_END, RIGHT_BACK)]
PLINTH_XZ = [PL_FL, PL_BL, PL_BR, PL_FR]


def to_line(p, line):
    """How far each point is from a line, which piece of it is nearest, and
    whether it's on the camera's side of it."""
    a, b = line[:-1], line[1:]
    d = b - a
    q = p[:, None, :] - a
    t = np.clip((q * d).sum(-1) / np.maximum((d * d).sum(-1), 1e-12), 0, 1)
    gap = q - t[..., None] * d
    dist = np.sqrt((gap ** 2).sum(-1))
    k = dist.argmin(1)
    i = np.arange(len(p))
    return dist[i, k], k + t[i, k], gap[i, k, 1] > 0


# Little creases between the folds, more or less in their direction.
def creases(count=34):
    out = []
    while len(out) < count:
        s, t = rng.uniform(24, 330), rng.uniform(178, 250)
        if 116 < s < 200:
            continue
        slope = 0.04 + 0.0038 * (t - 190) if s < 160 else 0.10 + 0.10 * math.sin(s / 17)
        slope += rng.normal(0, 0.12)
        half = rng.uniform(5, 15)
        bend = rng.uniform(-1.2, 1.2)
        st = curve([(s - half, t - half * slope), (s, t + bend), (s + half, t + half * slope)], 2.0)
        out.append((floor_xz(st), rng.uniform(0.005, 0.013), rng.uniform(0.022, 0.034)))
    return out


CREASES = creases()
# And a few long waves in no particular place.
WAVES = [(rng.uniform(3, 9), rng.uniform(-0.5, 0.5), rng.uniform(0, 6.28), rng.uniform(0.5, 1)) for _ in range(9)]
PINCH_XZ = floor_xz(PINCH)


def off_the_cloth(xz):
    """Whether each place is on the boards, outside the hem."""
    corner = np.array([HEM_XZ[0], (-6.0, HEM_XZ[0][1]), (-6.0, 3.0), (HEM_XZ[-1][0], 3.0)])
    outline = np.vstack([HEM_XZ[::-1], corner])
    inside = np.zeros(len(xz), bool)
    for (x0, z0), (x1, z1) in zip(outline, np.roll(outline, 1, 0)):
        if z0 != z1:
            inside ^= ((z0 > xz[:, 1]) != (z1 > xz[:, 1])) & (xz[:, 0] < (x1 - x0) * (xz[:, 1] - z0) / (z1 - z0) + x0)
    return inside


def cloth_height_at(xz):
    """The cloth's height over the floor, in metres."""
    xz = np.asarray(xz, float).reshape(-1, 2)
    h = np.full(len(xz), 0.010)
    for line, height, front, back in FOLD_LINES:
        d, k, near = to_line(xz, line)
        at = np.arange(len(height))
        width = np.where(near, np.interp(k, at, front), np.interp(k, at, back))
        side = np.clip(1 - d / (1.25 * width), 0, 1)
        side = np.where(near, side ** 1.25, side ** 1.7)        # a crease along the top
        h = h + np.interp(k, at, height) * side
    for line, height, width in CREASES:
        d, _, near = to_line(xz, line)
        h = h + height * np.clip(1 - d / np.where(near, width, 2.2 * width), 0, 1)
    # Small wrinkles, running from the pinch on the left and across on the right.
    rel = xz - PINCH_XZ
    angle, radius = np.arctan2(rel[:, 1], rel[:, 0] + 0.15), np.hypot(rel[:, 0], rel[:, 1])
    left = 1 - smoothstep(-0.35, 0.15, xz[:, 0])
    for freq, slant, phase, amp in WAVES:
        fan = np.sin(freq * 2.2 * angle + slant * 2 * radius + phase) * smoothstep(0.05, 0.5, radius) * 0.0030
        across = np.sin(freq * 1.5 * (xz[:, 1] + slant * 0.5 * xz[:, 0]) + 0.8 * np.sin(1.7 * xz[:, 0] + phase) + phase) * 0.0030
        h += amp * (left * fan + (1 - left) * across)
    # The hem: a rolled edge, and flat on the boards at the very end of it.
    d, _, _ = to_line(xz, HEM_XZ)
    h += 0.034 * np.clip(1 - np.abs(d - 0.055) / np.where(d < 0.055, 0.055, 0.075), 0, 1) ** 1.2
    h *= smoothstep(-0.01, 0.045, d)
    # Up the walls' feet a little, as far as the gap.
    d, _, _ = to_line(xz, np.array(FEET_XZ[:6]))
    h += (GAP - h) * np.exp(-(d / 0.06) ** 1.5)
    h *= ~off_the_cloth(xz)
    # Down to the floor at the plinth.
    d, _, _ = to_line(xz, np.array(PLINTH_XZ + PLINTH_XZ[:1]))
    h *= smoothstep(-0.02, 0.09, d)
    return h


# Worked out once, on a grid 6 mm apart, and read from there.
MAP_X, MAP_Z, MAP_STEP = np.arange(-2.6, 3.0, 0.006), np.arange(-3.3, 0.1, 0.006), 0.006
_x, _z = np.meshgrid(MAP_X, MAP_Z)
_p = np.stack([_x, _z], -1).reshape(-1, 2)
HEIGHT_MAP = np.concatenate([cloth_height_at(_p[i:i + 20000]) for i in range(0, len(_p), 20000)]).reshape(_x.shape)


def read_map(grid_, xz):
    xz = np.asarray(xz, float).reshape(-1, 2)
    fx = np.clip((xz[:, 0] - MAP_X[0]) / MAP_STEP, 0, len(MAP_X) - 1.001)
    fz = np.clip((xz[:, 1] - MAP_Z[0]) / MAP_STEP, 0, len(MAP_Z) - 1.001)
    x, z = fx.astype(int), fz.astype(int)
    a, b = fx - x, fz - z
    return ((grid_[z, x] * (1 - a) + grid_[z, x + 1] * a) * (1 - b)
            + (grid_[z + 1, x] * (1 - a) + grid_[z + 1, x + 1] * a) * b)


def cloth_height(xz):
    return read_map(HEIGHT_MAP, xz)


# How much light each place on the cloth gets, beside a flat sheet of it: what
# it sees of the ceiling over the folds round it, brightest from over the back
# wall, so a fold's near side is in its own shade.
CLOTH_KEY = (-0.75, -0.66)


def cloth_light_map():
    gz, gx = np.gradient(HEIGHT_MAP, MAP_STEP)
    norm = np.sqrt(1 + gx * gx + gz * gz)
    total, flat = np.zeros_like(HEIGHT_MAP), 0.0
    key = math.atan2(CLOTH_KEY[1], CLOTH_KEY[0])
    for az in np.arange(16) * math.pi / 8:
        dx, dz = math.cos(az), math.sin(az)
        horizon = np.zeros_like(HEIGHT_MAP)
        for r in (0.012, 0.024, 0.042, 0.072, 0.12, 0.18):
            horizon = np.maximum(horizon, (cloth_height(_p + (r * dx, r * dz)).reshape(_x.shape) - HEIGHT_MAP) / r)
        turn = math.remainder(az - key, 2 * math.pi)
        for el in np.radians((8, 22, 36, 50, 64, 78)):
            bright = (0.45 + 0.55 * math.sin(el) + 3.6 * math.exp(-(turn / 0.7) ** 2 - ((el - 0.75) / 0.40) ** 2)) * math.cos(el)
            facing = np.clip((-gx * dx * math.cos(el) - gz * dz * math.cos(el) + math.sin(el)) / norm, 0, None)
            total += bright * facing * smoothstep(-0.10, 0.10, math.tan(el) - horizon)
            flat += bright * math.sin(el)
    return total / flat


LIGHT_MAP = cloth_light_map()


# ---------------------------------------------------------------------------
# 6. TEXTURES
#
# Three for the cloth, one for the boards, 64 by 64 in 16 colours each. They're
# drawn as the camera sees them: a texel is a pixel or two, wherever it is on
# the floor, so with no mipmaps there's still nothing finer than a pixel.

TEXELS = 64
SPLIT = 150.0                               # the cloth's two halves meet behind the plinth
# s0, t0, s1, t1: the pixels each covers. Behind the plinth, where nothing's
# seen, a texture's edge just runs on.
LEFT_WINDOW = (4.0, 172.0, 126.0, 252.0)
RIGHT_WINDOW = (192.0, 166.0, 252.0, 252.0)
LAST_WINDOW = (250.0, 166.0, 336.0, 252.0)
BOARDS_WINDOW = (-14.0, 193.0, 94.0, 254.0)


def uv_in(window, st):
    s0, t0, s1, t1 = window
    return np.stack([(st[:, 0] - s0) / (s1 - s0), (st[:, 1] - t0) / (t1 - t0)], -1)


def samples(window, over):
    s0, t0, s1, t1 = window
    n = TEXELS * over
    s, t = np.meshgrid(s0 + (np.arange(n) + 0.5) / n * (s1 - s0), t0 + (np.arange(n) + 0.5) / n * (t1 - t0))
    return np.stack([s, t], -1).reshape(-1, 2), n


def shrink(a, over):
    n = TEXELS
    return a.reshape(n, over, n, over, -1).mean((1, 3))


def to_palette(rgb, ramp):
    """16 colours along a ramp, dark to light; each texel the nearest, with the
    rounding spread about (Floyd and Steinberg's way) so soft shading stays soft."""
    ramp = np.asarray(ramp, float)
    want = rgb.reshape(TEXELS, TEXELS, 3).astype(float).copy()
    index = np.zeros((TEXELS, TEXELS), np.uint8)
    for y in range(TEXELS):
        for x in range(TEXELS):
            k = int(((ramp - want[y, x]) ** 2).sum(1).argmin())
            index[y, x] = k
            error = (want[y, x] - ramp[k]) * 0.75
            for dx, dy, part in ((1, 0, 7), (-1, 1, 3), (0, 1, 5), (1, 1, 1)):
                if 0 <= x + dx < TEXELS and y + dy < TEXELS:
                    want[y + dy, x + dx] += error * part / 16
    image = Image.fromarray(index, "P")
    image.putpalette(np.round(ramp).astype(np.uint8).reshape(-1).tolist())
    return image


def ramp5(steps):
    """16 colours, given in the 5 bits a channel the cart keeps, so that no step
    comes out pinker or greener than it was meant."""
    return np.round(np.array(steps) * 255 / 31)


CLOTH_RAMP = ramp5([(g, g, g - (1 if g < 25 else 0)) for g in (13, 15, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 31)])
CLOTH_FLAT = 28.0           # a flat sheet of it, in those 5 bits: folds go up and down from here
CLOTH_CONTRAST = 0.92       # by how much


def on_ramp(value, ramp):
    """The ramp's colour at each brightness (its green, 0 to 255)."""
    v = np.clip(value.reshape(-1), ramp[0, 1], ramp[-1, 1])
    return np.stack([np.interp(v, ramp[:, 1], ramp[:, c]) for c in range(3)], -1)


def cloth_texture(name, window):
    """What the camera sees through each texel: down each ray to the first of
    the cloth it meets, folds in front of folds and all."""
    over = 4
    st, n = samples(window, over)
    hit = np.full(len(st), -1.0)
    before, last = 0.13, None
    for y in np.linspace(0.13, 0.0, 105):
        gap = cloth_height(on_floor(st, y)[:, [0, 2]]) - y
        new = (hit < 0) & (gap >= 0)
        if last is not None:
            k = np.clip(-last / np.maximum(gap - last, 1e-9), 0, 1)
            hit = np.where(new, before + k * (y - before), hit)
        else:
            hit = np.where(new, y, hit)
        before, last = y, gap
    hit = np.maximum(hit, 0)
    base, top = on_floor(st, 0.0), on_floor(st, 0.1)
    p = (base + (top - base) * (hit / 0.1)[:, None])[:, [0, 2]]
    light = read_map(LIGHT_MAP, p)
    shade = CLOTH_FLAT * (1 + CLOTH_CONTRAST * (light - 1)) * 255 / 31
    TEXTURES.append((name, to_palette(on_ramp(shrink(shade, over), CLOTH_RAMP), CLOTH_RAMP)))


# The boards: old, whitewashed, running from the left wall toward the plinth.
BOARD_WIDTH = 0.165
BOARD_ANGLE = math.radians(27)
BOARD_RAMP = ramp5([(g + (g < 19), g, g - 2) for g in (9, 11, 13, 15, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 28, 30)])


def scuffs():
    out = []
    for s, t in ((30, 212), (12, 216), (24, 222), (42, 229), (8, 230), (30, 237), (54, 238), (2, 206), (18, 205)):
        x, z = floor_xz((s, t))
        c, n = math.cos(BOARD_ANGLE), math.sin(BOARD_ANGLE)
        out.append((x * c + z * n, -x * n + z * c, rng.uniform(0.05, 0.16), rng.uniform(0.009, 0.016), rng.uniform(0.12, 0.28)))
    return out


SCUFFS = scuffs()


def boards_texture(name, window):
    """The boards from above, at the size the camera sees them."""
    over = 5
    st, n = samples(window, over)
    p = floor_xz(st)
    along = np.array([math.cos(BOARD_ANGLE), math.sin(BOARD_ANGLE)])
    u, v = p @ along, p @ np.array([-along[1], along[0]])
    k = np.floor(v / BOARD_WIDTH).astype(int)
    across = v / BOARD_WIDTH - k
    tones = np.random.default_rng(7).uniform(-1, 1, 64)
    ends = np.random.default_rng(8).uniform(0, 3.4, 64)
    shade = 0.80 + 0.075 * tones[k % 64]
    # Worn paint: long streaks in the grain.
    for f, g, a in ((41, 2.1, 0.030), (67, 3.7, 0.030)):
        shade += a * np.sin(f * v + 2.2 * np.sin(g * u + k * 1.7) + k * 2.9) * (0.5 + 0.5 * np.sin(g * 1.9 * u + k))
    # The gaps between them, and where one ends and the next begins.
    edge = np.minimum(across, 1 - across) * BOARD_WIDTH
    worn = 0.5 + 0.5 * np.sin(2.3 * u + 5.1 * k) * np.sin(0.9 * u + 1.7 * k)      # painted over, in places
    shade -= (0.34 + 0.26 * worn) * np.exp(-(edge / 0.010) ** 2)
    end = np.abs((u + ends[k % 64]) % 3.4 - 1.7)
    shade -= 0.30 * np.exp(-(end / 0.012) ** 2)
    # Dark scuffs, long in the grain.
    for su, sv, long, thick, dark in SCUFFS:
        shade -= dark * np.exp(-((u - su) / long) ** 2 - ((v - sv) / thick) ** 2)
    # The shadow under the cloth's hem.
    d, _, _ = to_line(p, HEM_XZ)
    shade -= 0.42 * np.exp(-(d / 0.030) ** 2) + 0.10 * np.exp(-(d / 0.10) ** 2)
    TEXTURES.append((name, to_palette(on_ramp(shrink(shade * 255, over), BOARD_RAMP), BOARD_RAMP)))


cloth_texture("cloth left", LEFT_WINDOW)
cloth_texture("cloth right", RIGHT_WINDOW)
cloth_texture("cloth far right", LAST_WINDOW)
boards_texture("boards", BOARDS_WINDOW)

# ---------------------------------------------------------------------------
# 7. THE SURFACES
#
# The dark gap at the foot of the left walls shows only where the cloth doesn't
# ride up over it: a broken line of dashes. Each wall's foot is a list of
# (metres along, the cloth's height there), and the cloth's edge is the same
# points, so they share every one.


def dashes(length, gaps, extra=()):
    """The cloth's height along a wall's foot: up at GAP, but for the gaps."""
    foot = {0.0: GAP, length: GAP}
    for u in extra:
        foot[u] = GAP
    for a, b in gaps:
        for u in list(foot):
            if a < u < b:
                del foot[u]
        foot[a] = foot[b] = GAP
        lean = min(0.05, (b - a) * 0.3)
        foot[a + lean] = foot[b - lean] = 0.004
    return sorted(foot.items())


def foot_regions(foot, name="gap"):
    """The outlines of the gaps in a foot."""
    out, run = {}, []
    for u, h in foot:
        run.append((u, h))
        if h >= GAP - 1e-9:
            if len(run) > 2:
                out[f"{name}{len(out)}"] = list(run)
            run = [(u, h)]
    return out


def shaded_gap(points):
    """Nearly black at the bottom, a little light at the lip."""
    y = np.asarray(points)[:, 1]
    k = np.clip(y / GAP, 0, 1)[:, None]
    return (1 - k) * paint(52, 52, 56) + k * paint(96, 95, 98)


HEIGHTS = (0.22, 0.60, 1.10, 1.70, 2.35)

# --- The left wall. Past the pinch the cloth stops, and the gap runs on.
LEFT = Wall(SEAM, LEFT_END)
pinch_u = float(np.linalg.norm(PINCH_XZ - SEAM))
left_foot_line = dashes(LEFT.length, [(0.03, 0.30), (0.36, 0.52), (0.60, 0.76), (0.84, 1.02), (pinch_u + 0.02, LEFT.length)],
                        extra=(pinch_u,))
left_foot_line = [(u, 0.0 if u > pinch_u + 0.03 else h) for u, h in left_foot_line]
gaps = foot_regions(left_foot_line)
if left_foot_line[-1][1] < GAP:
    tail = [p for p in left_foot_line if p[0] >= pinch_u + 0.02 - 1e-9]
    gaps["tail"] = tail + [(LEFT.length, GAP)]
outline = [(u, GAP) for u, h in left_foot_line if h >= GAP - 1e-9]
if outline[-1][0] < LEFT.length:
    outline.append((LEFT.length, GAP))
BRIDGE = (0.30, 0.42)            # where something spans the seam: see the panel
sides = [(0.0, y) for y in sorted(HEIGHTS + BRIDGE)]
regions = {"wall": outline + [(LEFT.length, y) for y in HEIGHTS] + [(LEFT.length, WALL_TOP), (0.0, WALL_TOP)] + sides[::-1], **gaps}
v, t = triangulate(regions, points=grid((0.10, 0.35, 0.85, 1.40), HEIGHTS) + [(u, WALL_TOP) for u in (0.35, 0.85, 1.40)])
wall_points = LEFT.at(v)
mesh("left wall", wall_points, film(lit(wall_points, LEFT.normal, LEFT_WALL, LEFT.at((0.9, 1.4))[0])), t["wall"])
mesh("left wall gap", wall_points, shaded_gap(v), [k for name in gaps for k in t[name]])

# --- The panel standing next to it, with the dark seam between them. The seam's
# a gap too, lighter up where the light gets in, and bridged at one place low down.
STAND = Wall(SEAM, PANEL_END)
SEAM_W = 0.046
panel_foot = dashes(STAND.length, [(SEAM_W + 0.01, 0.40), (0.47, 0.60), (0.66, 0.80), (0.90, 1.05)], extra=(SEAM_W,))
gaps = foot_regions(panel_foot)
levels = sorted(HEIGHTS + BRIDGE)
seam_side = [(SEAM_W, y) for y in levels]
corner_side = [(0.0, y) for y in HEIGHTS]
regions = {
    "seam": [(0.0, GAP), (SEAM_W, GAP)] + [(SEAM_W, y) for y in levels if y <= BRIDGE[0]] + [(0.0, BRIDGE[0]), (0.0, 0.22)],
    "bridge": [(0.0, BRIDGE[0]), (SEAM_W, BRIDGE[0]), (SEAM_W, BRIDGE[1]), (0.0, BRIDGE[1])],
    "seam top": [(0.0, BRIDGE[1]), (SEAM_W, BRIDGE[1])] + [(SEAM_W, y) for y in levels if y > BRIDGE[1]]
                + [(SEAM_W, WALL_TOP), (0.0, WALL_TOP)] + corner_side[1:][::-1],
    "wall": [(u, GAP) for u, h in panel_foot if h >= GAP - 1e-9 and u >= SEAM_W - 1e-9]
            + [(STAND.length, y) for y in HEIGHTS] + [(STAND.length, WALL_TOP), (SEAM_W, WALL_TOP)] + seam_side[::-1],
    **gaps}
v, t = triangulate(regions, points=grid((0.22, 0.60, 1.05), HEIGHTS) + [(u, WALL_TOP) for u in (0.22, 0.60, 1.05)])
panel_points = STAND.at(v)
mesh("panel", panel_points, film(lit(panel_points, STAND.normal, PANEL, STAND.at((0.9, 1.4))[0])), t["wall"])
k = smoothstep(0.3, 2.6, v[:, 1])[:, None]
mesh("seam", panel_points, (1 - k) * paint(70, 72, 76) + k * paint(134, 134, 138), t["seam"] + t["seam top"])
mesh("seam bridge", panel_points, np.tile(paint(196, 200, 201), (len(v), 1)), t["bridge"])
mesh("panel gap", panel_points, shaded_gap(v), [k for name in gaps for k in t[name]])

# --- The panel's free edge, bright: it faces the tubes.
EDGE = Wall(PANEL_END, PANEL_BACK, facing=(1.5, 2.6))
v, t = triangulate({"edge": [(0, GAP), (EDGE.length, GAP)] + [(EDGE.length, y) for y in HEIGHTS] + [(EDGE.length, WALL_TOP), (0, WALL_TOP)]
                    + [(0, y) for y in HEIGHTS][::-1]})
edge_points = EDGE.at(v)
mesh("panel edge", edge_points, film(1.9 * lit(edge_points, EDGE.normal, PANEL_EDGE)), t["edge"])

# --- The back wall, with the line of light down its right corner.
BACK = Wall(PANEL_BACK, CORNER)
LINE_W = 0.046
LINE_Y = 0.24
u_line = BACK.length - LINE_W
CUT_TOP = to_screen(xyz(BACK.p + 1.95 * BACK.along))       # where the cloth changes texture: one of these
back_us = (0.14, 0.42, 0.95, 1.50, 1.95)
back_foot = [(0.0, GAP)] + [(u, GAP) for u in back_us] + [(u_line, GAP), (BACK.length, GAP)]
regions = {
    "wall": back_foot[:-1] + [(u_line, LINE_Y)] + [(u_line, y) for y in HEIGHTS if y > LINE_Y] + [(u_line, WALL_TOP), (0, WALL_TOP)]
            + [(0, y) for y in HEIGHTS][::-1],
    "foot": [(u_line, GAP), (BACK.length, GAP), (BACK.length, LINE_Y), (u_line, LINE_Y)],
    "line": [(u_line, LINE_Y), (BACK.length, LINE_Y)] + [(BACK.length, y) for y in HEIGHTS if y > LINE_Y] + [(BACK.length, WALL_TOP), (u_line, WALL_TOP)]
            + [(u_line, y) for y in HEIGHTS if y > LINE_Y][::-1]}
v, t = triangulate(regions, points=grid(back_us, HEIGHTS) + [(u, WALL_TOP) for u in back_us])
back_points = BACK.at(v)
shade = lit(back_points, BACK.normal, BACK_WALL, BACK.at((1.2, 1.4))[0])
mesh("back wall", back_points, film(shade), t["wall"])
k = smoothstep(0.2, 2.8, v[:, 1])[:, None]
mesh("line of light", back_points, (1 - k) * paint(224, 226, 226) + k * paint(252, 253, 255), t["line"])
k = smoothstep(GAP, LINE_Y, v[:, 1])[:, None]
mesh("line's foot", back_points, (1 - k) * paint(104, 104, 104) + k * paint(182, 184, 184), t["foot"])

# --- The right wall, edge-on, and its end, with a block at the bottom.
SIDE = Wall(CORNER, RIGHT_END)
side_us = (0.35, 0.95, 1.50)
right_levels = (LINE_Y,) + HEIGHTS[1:]
side_foot = [(0.0, GAP)] + [(u, GAP) for u in side_us] + [(SIDE.length, GAP)]
LEDGE = (0.250, 0.282)
end_levels = (LEDGE[0], LEDGE[1]) + HEIGHTS[1:]
v, t = triangulate({"wall": side_foot + [(SIDE.length, y) for y in end_levels] + [(SIDE.length, WALL_TOP), (0, WALL_TOP)]
                    + [(0, y) for y in right_levels][::-1]},
                   points=grid(side_us, HEIGHTS) + [(u, WALL_TOP) for u in side_us])
side_points = SIDE.at(v)
mesh("right wall", side_points, film(lit(side_points, SIDE.normal, RIGHT_WALL, SIDE.at((0.9, 1.4))[0])), t["wall"])

CAP = Wall(RIGHT_END, RIGHT_BACK)
v, t = triangulate({
    "slot": [(0.020, 0.135), (0.046, 0.135), (0.046, 0.200), (0.020, 0.200)],
    "block": [(0, GAP), (CAP.length, GAP), (CAP.length, LEDGE[0]), (0, LEDGE[0])],
    "ledge": [(0, LEDGE[0]), (CAP.length, LEDGE[0]), (CAP.length, LEDGE[1]), (0, LEDGE[1])],
    "cap": [(0, LEDGE[1]), (CAP.length, LEDGE[1])] + [(CAP.length, y) for y in HEIGHTS[1:]] + [(CAP.length, WALL_TOP), (0, WALL_TOP)]
           + [(0, y) for y in HEIGHTS[1:]][::-1]})
cap_points = CAP.at(v)
shade = lit(cap_points, CAP.normal, RIGHT_CAP)
mesh("right wall end", cap_points, film(shade), t["cap"])
mesh("ledge", cap_points, np.tile(paint(236, 238, 242), (len(v), 1)), t["ledge"])
mesh("slot", cap_points, np.tile(paint(92, 92, 98), (len(v), 1)), t["slot"])
mesh("block", cap_points, film(1.06 * shade), t["block"])

# --- Past the end of it, the rest of the gallery.
FAR = Wall(FAR_LEFT, FAR_RIGHT)
far_us = (0.5, 1.2)
v, t = triangulate({"wall": [(0, 0.0)] + [(u, 0.0) for u in far_us] + [(FAR.length, 0.0)] + [(FAR.length, y) for y in (0.6, 1.7)]
                    + [(FAR.length, WALL_TOP), (0, WALL_TOP)] + [(0, y) for y in (0.6, 1.7)][::-1]},
                   points=grid(far_us, (0.6, 1.7)))
far_points = FAR.at(v)
mesh("far wall", far_points, film(1.55 * lit(far_points, FAR.normal, FAR_WALL)), t["wall"])

# --- The floor: one sheet of triangles, cut into the cloth (a piece for each of
# its textures), the boards, the scrap of tape, and the far floor. In screen pixels.


def key3(st):
    return (round(float(st[0]), 3), round(float(st[1]), 3))


fixed = {}      # a floor vertex on some other surface's edge: exactly where that surface has it


def boundary(places):
    """Points in the world, as the floor's vertices: where each one's foot is
    on the screen."""
    out = []
    for p in places:
        key = key3(to_screen((p[0], 0.0, p[2])))
        fixed[key] = np.array(p, float)
        out.append(key)
    return out


def wall_foot(wall, foot):
    return boundary(wall.at(foot))


def drawn(points):
    return boundary([on_floor(np.array(p, float)) for p in points])


left_line = wall_foot(LEFT, left_foot_line)        # from the seam, out to the left
panel_line = wall_foot(STAND, panel_foot)
edge_line = wall_foot(EDGE, [(0, GAP), (EDGE.length, GAP)])
back_line = wall_foot(BACK, back_foot)
side_line = wall_foot(SIDE, side_foot)
cap_line = wall_foot(CAP, [(0, GAP), (CAP.length, GAP)])
far_line = wall_foot(FAR, [(u, 0.0) for u in (0.0,) + far_us + (FAR.length,)])
plinth_left = boundary([xyz(PL_FL + k * (PL_BL - PL_FL)) for k in (0, 0.33, 0.66, 1)])
plinth_back = boundary([xyz(PL_BL + k * (PL_BR - PL_BL)) for k in (0, 0.5, 1)])
plinth_right = boundary([xyz(PL_BR + k * (PL_FR - PL_BR)) for k in (0, 1)])

pinch_index = min(range(len(left_line)), key=lambda i: abs(left_foot_line[i][0] - pinch_u))
hem_line = [left_line[pinch_index]] + drawn(HEM_POINTS)
mid_back = plinth_back[1]
# Between the cloth's halves: from the back wall's foot to the middle of the plinth's back.
split_at = min(back_line, key=lambda p: abs(p[0] - SPLIT))
i = back_line.index(split_at)
cloth_left = (hem_line[::-1] + left_line[:pinch_index][::-1] + panel_line[1:] + edge_line[1:] + back_line[1:i + 1]
              + [mid_back, plinth_back[0]] + plinth_left[:-1][::-1])
far_hem = drawn([(311.5, 216.5), (322, 219.5), (340, 226)])
CUT = round(float(CUT_TOP[0]), 3)                                 # and the right half's two textures, here
cut_top = key3(CUT_TOP)
cut = [cut_top] + [(CUT, float(y)) for y in (178, 186, 193, 199, 206, 213, 220, 226, 233, 242)] + [(CUT, BOTTOM)]
j = back_line.index(cut_top)
cloth_right = back_line[i:j] + cut + [plinth_right[-1], plinth_right[0], mid_back]
cloth_last = back_line[j:] + side_line[1:] + cap_line[1:] + far_hem + [(340.0, BOTTOM)] + cut[1:][::-1]
boards = left_line[pinch_index:] + [(left_line[-1][0], BOTTOM)] + hem_line[1:][::-1]
far_floor = [cap_line[-1]] + far_line + [(far_line[-1][0], far_hem[-1][1])] + far_hem[::-1]

# The tape: a scrap of hot pink, folded over on itself.
T = np.array([70.5, 220.5])
tape_a = [T + d for d in ((-6.4, 0.2), (-0.8, -3.4), (2.6, -2.6), (0.0, 0.8))]
tape_b = [T + d for d in ((2.6, -2.6), (6.6, 3.0), (4.6, 4.6), (0.0, 0.8))]
tape_a, tape_b = ([key3(p) for p in ps] for ps in (tape_a, tape_b))

# Vertices along the folds and between them, so the cloth has some shape of its
# own; what the texture draws, the mesh follows.
lines, extra = [], []
hidden = lambda p: 128 < p[0] < 192 and p[1] > 170
for line, height, front, back, kind in FOLDS:
    if height < 0.035:
        continue
    pts = curve(line, 1.0)
    crest = pts[np.linspace(0, len(pts) - 1, 9 if height > 0.045 else 6).astype(int)[1:-1]]
    foot = to_screen(on_floor(crest) + (0, 0, 1.25 * front))
    extra += [tuple(p) for p in np.vstack([crest, foot]) if not hidden(p)]
hem_in = [(24, 197.8), (34, 201.0), (43.5, 208.5), (52, 215.5), (64, 224.2), (80, 235.5), (96, 247)]
lines.append(hem_in)
for s, t_ in ((55, 184.5), (86, 184), (108, 187), (28, 193.5), (52, 193.5), (78, 195), (106, 198), (60, 203), (84, 207), (106, 214),
              (90, 226), (108, 232), (112, 246), (213, 176), (240, 172.8), (262, 173), (212, 187), (238, 187), (262, 190), (275, 199),
              (212, 198), (212, 212), (212, 225), (212, 240), (238, 226), (238, 240), (264, 226), (264, 240), (286, 224), (290, 238),
              (314, 232), (282, 210)):
    extra.append((s, t_))
allowed = []
for p in extra:
    inside = in_polygon(p, cloth_left) or in_polygon(p, cloth_right) or in_polygon(p, cloth_last)
    apart = min(math.hypot(p[0] - q[0], p[1] - q[1]) for q in
                left_line + panel_line + back_line + side_line + hem_line + plinth_left + cut + tape_a + tape_b + hem_in + allowed + [(-99, 0)])
    if inside and apart > 1.6:
        allowed.append(p)
v, t = triangulate({"tape a": tape_a, "tape b": tape_b, "cloth left": cloth_left, "cloth right": cloth_right, "cloth far right": cloth_last,
                    "boards": boards, "far floor": far_floor},
                   lines=lines, points=allowed + [(20, 214), (2, 210), (4, 232), (40, 232), (22, 244)], merge=1e-3)
floor_points = on_floor(v)
height = cloth_height(floor_points[:, [0, 2]])
on_cloth = {k for name in ("cloth left", "cloth right", "cloth far right", "tape a", "tape b") for tri in t[name] for k in tri}
floor_points[:, 1] = [height[i] if i in on_cloth else 0.0 for i in range(len(v))]
for i, p in enumerate(v):
    if key3(p) in fixed:
        floor_points[i] = fixed[key3(p)]
v = to_screen(floor_points)     # as it's seen, folds and all: what the textures are drawn from
UPWARD = np.array([0, 1.0, 0])
inset = np.array([0.0, 0.3, -1.4])
floor_light = 1.50 * lit(floor_points + (0, 0.02, 0), UPWARD, np.ones(3), inset)
mesh("cloth left", floor_points, film(floor_light * CLOTH), t["cloth left"], uv_in(LEFT_WINDOW, v), "cloth left")
mesh("cloth right", floor_points, film(floor_light * CLOTH), t["cloth right"], uv_in(RIGHT_WINDOW, v), "cloth right")
mesh("cloth far right", floor_points, film(floor_light * CLOTH), t["cloth far right"], uv_in(LAST_WINDOW, v), "cloth far right")
mesh("boards", floor_points, film(0.98 * floor_light * BOARDS), t["boards"], uv_in(BOARDS_WINDOW, v), "boards")
mesh("far floor", floor_points, film(floor_light * FAR_FLOOR), t["far floor"])
mesh("tape", floor_points, film(0.88 * floor_light * TAPE), t["tape a"])
mesh("tape, folded", floor_points, film(0.58 * floor_light * TAPE), t["tape b"])

# --- The plinth. Its top is under the umbrella, but it's there.
FRONT = Wall(PL_FL, PL_FR)
rows = (0.18, 0.36, 0.50, 0.62, 0.74)
cols = (0.12, 0.25, 0.45, 0.58)
v, t = triangulate({"front": [(0, 0), (FRONT.length, 0)] + [(FRONT.length, y) for y in rows] + [(FRONT.length, PLINTH_TOP), (0, PLINTH_TOP)]
                    + [(0, y) for y in (0.36, 0.62)][::-1]}, points=grid(cols, rows) + [(0, y) for y in rows])
front_points = FRONT.at(v)
mesh("plinth front", front_points, film(lit(front_points, FRONT.normal, PLINTH)), t["front"])
PSIDE = Wall(PL_FL, PL_BL, facing=(-3.0, 0.5))
side_us = [k * PSIDE.length for k in (0, 0.33, 0.66, 1)]
v, t = triangulate({"side": [(u, 0) for u in side_us] + [(PSIDE.length, PLINTH_TOP), (0, PLINTH_TOP)] + [(0, y) for y in rows][::-1]},
                   points=[(side_us[1], 0.4), (side_us[2], 0.4), (side_us[1], 0.65)])
pside_points = PSIDE.at(v)
mesh("plinth side", pside_points, film(1.12 * lit(pside_points, PSIDE.normal, PLINTH)), t["side"])
top = np.array([xyz(p, PLINTH_TOP) for p in (PL_FL, PL_FR, PL_BR, PL_BL)])
mesh("plinth top", top, film(lit(top, UPWARD, PLINTH)), [(0, 1, 2), (0, 2, 3)])

# ---------------------------------------------------------------------------
# 8. THE FILE


def quaternion_x(angle):
    return [math.sin(angle / 2), 0.0, 0.0, math.cos(angle / 2)]


def write_glb(path):
    gltf = {"asset": {"version": "2.0", "generator": "gallery.py"}, "scene": 0,
            "scenes": [{"name": "gallery", "nodes": [], "extras": {"background": "#c4c4c8"}}],
            "nodes": [], "meshes": [], "materials": [], "accessors": [], "bufferViews": [], "buffers": [],
            "cameras": [{"type": "perspective", "perspective": {"yfov": YFOV, "aspectRatio": 1.3333, "znear": 0.5, "zfar": 14.0}}]}
    data = bytearray()

    def view(raw, target=None):
        while len(data) % 4:
            data.append(0)
        v = {"buffer": 0, "byteOffset": len(data), "byteLength": len(raw)}
        if target:
            v["target"] = target
        gltf["bufferViews"].append(v)
        data.extend(raw)
        return len(gltf["bufferViews"]) - 1

    def accessor(array, kind, component, target, bounds=False):
        a = {"bufferView": view(array.tobytes(), target), "componentType": component, "count": len(array), "type": kind}
        if bounds:
            a["min"], a["max"] = array.min(0).tolist(), array.max(0).tolist()
        gltf["accessors"].append(a)
        return len(gltf["accessors"]) - 1

    slots = {}
    if TEXTURES:
        gltf["samplers"] = [{"magFilter": 9729, "minFilter": 9729, "wrapS": 33071, "wrapT": 33071}]
        gltf["images"], gltf["textures"] = [], []
    for name, image in TEXTURES:
        out = io.BytesIO()
        image.save(out, "PNG", bits=4)
        gltf["images"].append({"name": name, "mimeType": "image/png", "bufferView": view(out.getvalue())})
        gltf["textures"].append({"sampler": 0, "source": len(gltf["images"]) - 1, "name": name})
        slots[name] = len(gltf["textures"]) - 1

    gltf["materials"].append({"name": "paint", "doubleSided": True,
                              "pbrMetallicRoughness": {"baseColorFactor": [1, 1, 1, 1], "metallicFactor": 0, "roughnessFactor": 1}})
    of = {None: 0}
    for name, slot in slots.items():
        gltf["materials"].append({"name": name, "doubleSided": True, "pbrMetallicRoughness": {
            "baseColorFactor": [1, 1, 1, 1], "metallicFactor": 0, "roughnessFactor": 1, "baseColorTexture": {"index": slot}}})
        of[name] = len(gltf["materials"]) - 1

    def node(n):
        gltf["nodes"].append(n)
        gltf["scenes"][0]["nodes"].append(len(gltf["nodes"]) - 1)

    for m in MESHES:
        attributes = {"POSITION": accessor(m["positions"].astype("<f4"), "VEC3", 5126, 34962, bounds=True),
                      "COLOR_0": accessor(m["colours"].astype("<f4"), "VEC3", 5126, 34962)}
        if m["uvs"] is not None:
            attributes["TEXCOORD_0"] = accessor(m["uvs"].astype("<f4"), "VEC2", 5126, 34962)
        indices = accessor(np.array(m["triangles"], "<u2").reshape(-1), "SCALAR", 5123, 34963)
        gltf["meshes"].append({"name": m["name"], "primitives": [
            {"attributes": attributes, "indices": indices, "material": of[m["texture"]], "mode": 4}]})
        node({"name": m["name"], "mesh": len(gltf["meshes"]) - 1})
    node({"name": "camera", "camera": 0, "translation": EYE.tolist(), "rotation": quaternion_x(PITCH)})
    node({"name": "umbrella", "translation": UMBRELLA.tolist(), "rotation": quaternion_x(math.radians(UMBRELLA_TILT)),
          "scale": [UMBRELLA_SIZE] * 3})
    while len(data) % 4:
        data.append(0)
    gltf["buffers"].append({"byteLength": len(data)})
    text = json.dumps(gltf, separators=(",", ":")).encode()
    text += b" " * (-len(text) % 4)
    with open(path, "wb") as f:
        f.write(struct.pack("<III", 0x46546C67, 2, 12 + 8 + len(text) + 8 + len(data)))
        f.write(struct.pack("<II", len(text), 0x4E4F534A) + text)
        f.write(struct.pack("<II", len(data), 0x004E4942) + bytes(data))


write_glb(OUT)
print(f"{OUT}: {sum(len(m['triangles']) for m in MESHES)} triangles, {len(TEXTURES)} textures")
for m in MESHES:
    print(f"  {m['name']:16} {len(m['triangles']):4}")
