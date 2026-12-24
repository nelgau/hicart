#!/usr/bin/env python3
"""The gallery: the room around the umbrella, for the title screen.

    python3 gallery.py [OUT.glb]

writes the scene (gallery.glb by default). Needs numpy and Pillow, as the
converter's preview does; nothing else. It takes under half a minute, most of
it the light.

How it goes, top to bottom:

  1. THE CAMERA    and two helpers that go between the floor and the screen,
                   so things on the floor can be placed by screen pixel.
  2. THE ROOM      the plan: where the walls stand. Metres.
  3. THE LIGHT     sun through skylights, with soft-edged shadows; the glow of
                   the ceiling and of the doorway in the corner; and what the
                   white walls hand back and forth between them.
  4. THE MESHER    a constrained Delaunay triangulation, so every surface is one
                   sheet, meeting its neighbours vertex to vertex.
  5. THE CLOTH     the drop cloth's folds, as a height at each place.
  6. THE WALLS     each a grey texture of its light, tinted by its vertices.
  7. THE FLOOR     cloth, boards and tape in one set of textures, drawn as the
                   camera sees them, so no edge on the floor is a hard one.
  8. THE PLINTH
  9. THE FILE      a .glb writer.

To change a colour, look for PAINT. To change the layout, THE ROOM. To move the
sun or what it falls on, SUN and PANES.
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
# Standing where the phone was, but with a wider lens, close to the umbrella:
# the umbrella stays the size it was and the room behind it opens out.

W, H = 320, 240
YFOV = math.radians(52)
FOCAL = (H / 2) / math.tan(YFOV / 2)        # pixels
EYE = np.array([0.0, 1.55, 1.95])
PITCH = math.radians(-7.0)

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


def floor_xz(st):
    return on_floor(st)[..., [0, 2]]


# ---------------------------------------------------------------------------
# 2. THE ROOM: corners as (x, z), looking down from above. The camera's at +z.

UMBRELLA = np.array([0.0, 1.20, 0.0])       # its centre
UMBRELLA_SIZE = 1.1
UMBRELLA_TILT = -4.0                        # degrees back, to face the camera

SEAM = np.array([-2.84, -3.45])             # the left wall meets the standing panel
LEFT_END = np.array([-2.95, -1.60])         # the left wall, out of the frame
PANEL_END = np.array([-0.47, -3.40])        # the panel's free edge
PANEL_BACK = np.array([-0.34, -4.05])       # that edge's far side, on the back wall
BACK_END = np.array([2.92, -4.05])          # the back wall stops short of the corner...
CORNER = np.array([3.02, -3.60])            # ...and the right wall starts here: a doorway of light
RIGHT_END = np.array([2.90, -1.60])         # the right wall, out of the frame
WALL_TOP = 4.3                              # over the top of the frame

PLINTH_W, PLINTH_D, PLINTH_TOP = 0.69, 0.66, 0.95
PLINTH_TURN = math.radians(-17)             # so its lit side comes and goes as the camera drifts
PLINTH_FRONT = np.array([0.0, -0.26])       # the middle of its front, on the floor


def turned(p):
    c, s = math.cos(PLINTH_TURN), math.sin(PLINTH_TURN)
    return PLINTH_FRONT + np.array([c * p[0] + s * p[1], -s * p[0] + c * p[1]])


PL_FL, PL_FR = turned((-PLINTH_W / 2, 0)), turned((PLINTH_W / 2, 0))
PL_BL, PL_BR = turned((-PLINTH_W / 2, -PLINTH_D)), turned((PLINTH_W / 2, -PLINTH_D))


def xyz(p, y=0.0):
    return np.array([p[0], y, p[1]])


# ---------------------------------------------------------------------------
# PAINT: what each thing would look like fully lit. White paint, all of it, each
# wall's a little different, as the phone saw them.

LEFT_WALL = paint(250, 243, 236)
PANEL = paint(245, 249, 254)
PANEL_EDGE = paint(255, 255, 255)
BACK_WALL = paint(246, 245, 248)
RIGHT_WALL = paint(240, 236, 238)
PLINTH = paint(238, 241, 238)
CLOTH = paint(253, 250, 241)
BOARDS = paint(198, 188, 166)
TAPE = paint(255, 58, 150)

# ---------------------------------------------------------------------------
# 3. THE LIGHT
#
# In the Vine the panel's edge and the corner by the right wall are blown out
# white, and the back wall is darkest just behind the panel: so the light comes
# from the right and above. Here it's sun through skylights in a high ceiling,
# and a doorway of daylight where the Vine has its bright line. All the rest is
# the white walls lighting each other.

SUN = np.array([0.44, 0.87, 0.215])         # toward it
SUN /= np.linalg.norm(SUN)
SUN_SOFT = 0.021                            # how far its edges blur: radians
SUN_LIGHT = 0.92 * np.array([1.07, 1.00, 0.88])
CEILING = 5.4

# The skylights, as the patches of sun they'd throw on a bare floor (x0, x1, z0,
# z1), with no walls in the way. What a wall catches is that patch folded up it.
PANES = [
    (-3.22, -1.42, -3.82, -2.30),           # on the panel, round the corner onto the left wall
    (-0.95, 2.60, -4.52, -2.30),            # on the back wall, behind the umbrella
    (-2.30, -0.60, -1.85, -0.66),            # on the near floor, left
    (0.10, 2.60, -1.85, -0.66),              # and right
]

RAYS = 700


def shape(o, a, b, colour, disc=False, glow=None):
    o, a, b = (np.asarray(v, np.float32) for v in (o, a, b))
    n = np.cross(a, b)
    return {"o": o, "a": a, "b": b, "n": n / np.linalg.norm(n), "colour": np.asarray(colour), "disc": disc,
            "glow": None if glow is None else np.asarray(glow, float)}


def upright(p, q, colour, y0=0.0, y1=WALL_TOP, **kw):
    return shape(xyz(p, y0), xyz(q - p, 0.0), (0, y1 - y0, 0), colour, **kw)


UMBRELLA_MEAN = paint(120, 90, 80)          # all its colours at once, spinning
DOORWAY = 2.0 * np.array([0.98, 1.0, 1.04]) # the daylight in the corner
_t = math.radians(UMBRELLA_TILT)
SHAPES = [
    upright(LEFT_END + 1.2 * (LEFT_END - SEAM), SEAM, LEFT_WALL),
    upright(SEAM, PANEL_END, PANEL),
    upright(PANEL_END, PANEL_BACK, PANEL_EDGE),
    upright(PANEL_BACK, BACK_END, BACK_WALL),
    upright(BACK_END, CORNER, PANEL, glow=DOORWAY),
    upright(CORNER, RIGHT_END + 1.2 * (RIGHT_END - CORNER), RIGHT_WALL, y1=3.6),
    upright(PL_FL, PL_FR, PLINTH, 0, PLINTH_TOP),
    upright(PL_BL, PL_FL, PLINTH, 0, PLINTH_TOP),
    upright(PL_FR, PL_BR, PLINTH, 0, PLINTH_TOP),
    upright(PL_BR, PL_BL, PLINTH, 0, PLINTH_TOP),
    shape(xyz(PL_FL, PLINTH_TOP), xyz(PL_FR - PL_FL), xyz(PL_BL - PL_FL), PLINTH),
    shape((-6, 0, -5), (12, 0, 0), (0, 0, 9), 0.9 * CLOTH),
    shape(UMBRELLA, (UMBRELLA_SIZE / 2, 0, 0),
          (0, UMBRELLA_SIZE / 2 * math.cos(_t), UMBRELLA_SIZE / 2 * math.sin(_t)), UMBRELLA_MEAN, disc=True),
]


def meet(sh, p, d):
    """Where rays meet a shape: how far along, and where on it."""
    dn = d @ sh["n"]
    dn = np.where(np.abs(dn) < 1e-7, 1e-7, dn)
    t = ((sh["o"] - p) @ sh["n"]) / dn
    hit = p + t[..., None] * d - sh["o"]
    u, v = hit @ (sh["a"] / (sh["a"] @ sh["a"])), hit @ (sh["b"] / (sh["b"] @ sh["b"]))
    inside = (u * u + v * v <= 1) if sh["disc"] else (u >= 0) & (u <= 1) & (v >= 0) & (v <= 1)
    return t, u, v, inside & (t > 1e-3)


# What the sun can't get through: all but the floor. The doorway counts as
# shut, which keeps the corner round it in the shade.
IN_THE_WAY = [sh for sh in SHAPES if sh["n"][1] == 0 or sh["disc"] or sh["o"][1] > 0]
# The sun's disc, as a few directions spread over it.
_a = np.cross(SUN, (0, 1, 0))
_a /= np.linalg.norm(_a)
_b = np.cross(SUN, _a)
_r, _f = np.sqrt((np.arange(14) + 0.5) / 14) * SUN_SOFT, np.arange(14) * 2.39996
SUN_DIRS = (SUN + (_r * np.cos(_f))[:, None] * _a + (_r * np.sin(_f))[:, None] * _b).astype(np.float32)


def sunlit(points):
    """How much of the sun each point sees, 0 to 1."""
    points = np.asarray(points, np.float32).reshape(-1, 3)
    out = np.zeros(len(points))
    for d in SUN_DIRS:
        up = (CEILING - points[:, 1]) / d[1]
        at = points + up[:, None] * d - SUN * (CEILING / SUN[1])        # the skylight, let down the sun's line to the floor
        seen = np.zeros(len(points), bool)
        for x0, x1, z0, z1 in PANES:
            seen |= (at[:, 0] > x0) & (at[:, 0] < x1) & (at[:, 2] > z0) & (at[:, 2] < z1)
        for sh in IN_THE_WAY:
            if seen.any():
                t, _, _, inside = meet(sh, points, d)
                seen &= ~inside
        out += seen
    return out / len(SUN_DIRS)


def sun_on(points, normal):
    """The sun's light on a surface. It's kinder than the real one to walls it
    only grazes, or nothing but the floor would be bright."""
    slope = float(np.dot(normal, SUN))
    if slope <= 0:
        return np.zeros((len(points), 3))
    return sunlit(np.asarray(points) + 0.004 * np.asarray(normal))[:, None] * SUN_LIGHT * (0.62 + 0.38 * slope)


def half_world(n, count):
    """Directions about a normal, thick where the light counts most."""
    k = np.arange(count)
    r1 = (k + 0.5) / count
    r2 = (k * 0.6180339887498949) % 1.0
    r, phi = np.sqrt(r1), 2 * np.pi * r2
    n = np.asarray(n, float) / np.linalg.norm(n)
    a = np.cross(n, (0, 1, 0) if abs(n[1]) < 0.9 else (1, 0, 0))
    a /= np.linalg.norm(a)
    b = np.cross(n, a)
    return ((r * np.cos(phi))[:, None] * a + (r * np.sin(phi))[:, None] * b + np.sqrt(1 - r1)[:, None] * n).astype(np.float32)


SKY = 1.4 * np.array([0.86, 0.97, 1.18])    # the sky in the skylights
CEILING_GLOW = np.array([0.19, 0.198, 0.232])
BEHIND = np.array([0.31, 0.316, 0.35])     # the gallery behind the camera


def outside(p, d):
    """The light coming from where a ray leaves the room."""
    up = d[..., 1] > 0.02
    k = np.where(up, (CEILING - p[..., 1]) / np.where(up, d[..., 1], 1), 0)
    x, z = p[..., 0] + k * d[..., 0], p[..., 2] + k * d[..., 2]
    shift = SUN * (CEILING / SUN[1])
    pane = np.zeros(x.shape, bool)
    for x0, x1, z0, z1 in PANES:
        pane |= (x - shift[0] > x0) & (x - shift[0] < x1) & (z - shift[2] > z0) & (z - shift[2] < z1)
    ceiling = np.where(pane[..., None], SKY, CEILING_GLOW * np.where(np.hypot(x, z + 1) < 7, 1, 0.7)[..., None])
    return np.where(up[..., None], ceiling, BEHIND)


def gather(points, normal, bounce, rays=RAYS):
    """The light arriving at each point (they share a normal), but for the sun's own."""
    points = np.asarray(points, np.float32).reshape(-1, 3)
    dirs = half_world(normal, rays)
    out = np.zeros((len(points), 3))
    for start in range(0, len(points), 64):
        p = points[start:start + 64][:, None, :]
        nearest = np.full((p.shape[0], len(dirs)), np.inf, np.float32)
        light = outside(p, np.broadcast_to(dirs, (p.shape[0],) + dirs.shape))
        for k, sh in enumerate(SHAPES):
            t, u, v, inside = meet(sh, p, dirs)
            closer = inside & (t < nearest)
            if not closer.any():
                continue
            nearest = np.where(closer, t, nearest)
            if sh["glow"] is not None:
                value = sh["glow"]
            elif bounce is None:
                value = sh["colour"] * 0.3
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
        nu, nv = (3, 3) if sh["disc"] else (14, 12)
        u, v = np.meshgrid((np.arange(nu) + 0.5) / nu, (np.arange(nv) + 0.5) / nv)
        if sh["disc"]:
            u, v = (u * 2 - 1) * 0.8, (v * 2 - 1) * 0.8
        p = (sh["o"] + u[..., None] * sh["a"] + v[..., None] * sh["b"]).reshape(-1, 3)
        n = sh["n"] if (middle - p.mean(0)) @ sh["n"] > 0 else -sh["n"]
        if sh["disc"]:
            n = np.array([0, 0, -1.0])      # the side the wall and the plinth see
        e = gather(p + 0.01 * n, n, previous, 260) + sun_on(p, n)
        out.append((e * sh["colour"]).reshape(nv, nu, 3))
    return out


BOUNCE = None
for _ in range(4):
    BOUNCE = bounce_pass(BOUNCE)

EXPOSURE = 1.02


def film(c):
    """How bright light looks: whites roll off softly, so sun on white isn't
    just blank, and shade is let go darker than it would, for the contrast."""
    s = linear_to_srgb(EXPOSURE * c)
    s = np.where(s < 0.84, 0.84 * (s / 0.84) ** 1.4, s)
    return np.where(s > 0.84, 0.84 + 0.155 * (1 - np.exp(-(s - 0.84) / 0.155)), s)


def spread(n):
    """0 to 1, closer together at both ends, where walls meet and light turns."""
    return 0.5 - 0.5 * np.cos(np.pi * np.linspace(0, 1, n))


def lit_grid(place, normal, us, vs):
    """The light (sun apart) over a flat surface, worked out at a few places
    (us by vs), as a function that can be asked for it anywhere."""
    uu, vv = np.meshgrid(us, vs)
    e = gather(place(uu.reshape(-1), vv.reshape(-1)) + 0.012 * np.asarray(normal), normal, BOUNCE).reshape(len(vs), len(us), 3)

    def at(u, v):
        fu = np.interp(u, us, np.arange(len(us)))
        fv = np.interp(v, vs, np.arange(len(vs)))
        i, j = np.clip(fu.astype(int), 0, len(us) - 2), np.clip(fv.astype(int), 0, len(vs) - 2)
        a, b = (fu - i)[:, None], (fv - j)[:, None]
        a, b = a * a * (3 - 2 * a) * 0.5 + a * 0.5, b * b * (3 - 2 * b) * 0.5 + b * 0.5
        return (e[j, i] * (1 - a) + e[j, i + 1] * a) * (1 - b) + (e[j + 1, i] * (1 - a) + e[j + 1, i + 1] * a) * b
    return at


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
# 5. THE CLOTH
#
# The drop cloth, over nearly all of the floor. Its folds are the ones traced
# from the Vine for the first version of this room, in the pixels of that
# version's screen (s across, t down); the floor's taller on the screen now, so
# they're drawn out to match, and keep their shape.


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



def stretched(points):
    """From the first version's screen to this one's: taller, and on the right
    wider too, so the sweeps still run out to the wall."""
    p = np.asarray(points, float).copy()
    k = np.interp(p[..., 0], (130, 190), (1.40, 1.275))
    p[..., 1] = 240 - (240 - p[..., 1]) * k
    p[..., 0] += 0.45 * np.clip(p[..., 0] - 230, 0, None)
    return p


GROWN = 1.42        # and in metres: the same pixels are more of the floor

S_SEAM, S_LEFT = to_screen(xyz(SEAM)), to_screen(xyz(LEFT_END))


def left_foot(s):
    """The point on the left wall's foot seen at column s."""
    k = (s - S_LEFT[0]) / (S_SEAM[0] - S_LEFT[0])
    return S_LEFT + k * (S_SEAM - S_LEFT)


BOTTOM = 262.0              # how far down the floor goes: past the frame, for when the camera dips
# The cloth's hem: from the left wall, in one long easy curve across the boards,
# and out of the bottom of the frame.
HEM = curve([left_foot(-14.0), left_foot(-2.0) + (0, 1.5), (13, 183), (26, 192), (38, 204), (49, 218), (60, 233), (70, 247), (80, 262), (88, 274)])

# Folds: a line, the height at its highest and its two widths in metres (the side
# toward the camera, which hangs steep, then the side away, which slopes), and
# how it grows: "pinch" starts sharp at its first point and opens out along its
# length, "both" fades out at both ends.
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
    (((186, 184.0), (212, 189.5), (232, 199.0), (248, 208.0), (264, 215.0), (290, 221.0), (312, 225.0)), 0.074, 0.055, 0.260, "both"),
    (((186, 203.0), (212, 208.0), (232, 213.0), (256, 219.5), (276, 224.5), (304, 230.0)), 0.040, 0.050, 0.120, "both"),
    (((186, 218.0), (214, 220.0), (240, 224.6), (264, 229.0), (296, 231.0)), 0.056, 0.055, 0.130, "both"),
    (((186, 229.0), (216, 231.0), (244, 236.0), (272, 242.0), (300, 246.0)), 0.060, 0.060, 0.130, "both"),
    (((264, 176.0), (270, 186.0), (279, 198.0), (291, 210.0), (308, 221.0)), 0.026, 0.085, 0.120, "both"),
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
    st = stretched(curve(line, 1.5))
    tall, wide = along_fold(len(st), kind)
    FOLD_LINES.append((floor_xz(st), GROWN * height * tall, GROWN * front * wide, GROWN * back * wide))
HEM_XZ = floor_xz(HEM)
FEET_XZ = np.array([LEFT_END, SEAM, PANEL_END, PANEL_BACK, BACK_END])
PLINTH_XZ = np.array([PL_FL, PL_BL, PL_BR, PL_FR, PL_FL])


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
        if 116 < s < 200 or s > 272:
            continue
        slope = 0.04 + 0.0038 * (t - 190) if s < 160 else 0.10 + 0.10 * math.sin(s / 17)
        slope += rng.normal(0, 0.12)
        half = rng.uniform(5, 15)
        bend = rng.uniform(-1.2, 1.2)
        st = stretched(curve([(s - half, t - half * slope), (s, t + bend), (s + half, t + half * slope)], 2.0))
        out.append((floor_xz(st), GROWN * rng.uniform(0.005, 0.013), GROWN * rng.uniform(0.022, 0.034)))
    return out


CREASES = creases()
# And a few long waves in no particular place.
WAVES = [(rng.uniform(2.2, 6.5), rng.uniform(-0.5, 0.5), rng.uniform(0, 6.28), rng.uniform(0.5, 1)) for _ in range(9)]
PINCH_XZ = floor_xz(left_foot(9.0))


def off_the_cloth(xz):
    """Whether each place is on the boards, outside the hem."""
    corner = np.array([HEM_XZ[0], (-8.0, HEM_XZ[0][1]), (-8.0, 3.0), (HEM_XZ[-1][0], 3.0)])
    outline = np.vstack([HEM_XZ[::-1], corner])
    inside = np.zeros(len(xz), bool)
    for (x0, z0), (x1, z1) in zip(outline, np.roll(outline, 1, 0)):
        if z0 != z1:
            inside ^= ((z0 > xz[:, 1]) != (z1 > xz[:, 1])) & (xz[:, 0] < (x1 - x0) * (xz[:, 1] - z0) / (z1 - z0) + x0)
    return inside


def cloth_height_at(xz):
    """The cloth's height over the floor, in metres."""
    xz = np.asarray(xz, float).reshape(-1, 2)
    h = np.full(len(xz), 0.012)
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
        fan = np.sin(freq * 2.8 * angle + slant * 2 * radius + phase) * smoothstep(0.05, 0.5, radius) * 0.0042
        across = np.sin(freq * 1.5 * (xz[:, 1] + slant * 0.5 * xz[:, 0]) + 0.8 * np.sin(1.7 * xz[:, 0] + phase) + phase) * 0.0042
        h += amp * (left * fan + (1 - left) * across)
    # The hem: turned under, a soft roll as wide as a hand, smooth all along.
    d, _, _ = to_line(xz, HEM_XZ)
    calm = smoothstep(0.10, 0.34, d)
    h = h * calm + 0.012 * (1 - calm) + 0.045 * np.exp(-((d - 0.10) / 0.075) ** 2)
    h *= smoothstep(-0.01, 0.07, d)
    h *= ~off_the_cloth(xz)
    # Flat to the walls' feet and the plinth's.
    for line, close in ((FEET_XZ, 0.16), (PLINTH_XZ, 0.12)):
        d, _, _ = to_line(xz, line)
        h *= smoothstep(-0.02, close, d)
    return h


# Worked out once, on a grid 8 mm apart, and read from there.
MAP_X, MAP_Z, MAP_STEP = np.arange(-3.4, 3.4, 0.008), np.arange(-4.3, 0.1, 0.008), 0.008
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


# How a fold takes the light, beside a flat sheet: what each place sees of the
# room over the folds round it, brightest from behind and the left, where the
# sunlit walls are, so a fold's near side is in its own shade.
CLOTH_KEY = (-0.75, -0.66)


def cloth_light_map():
    gz, gx = np.gradient(HEIGHT_MAP, MAP_STEP)
    norm = np.sqrt(1 + gx * gx + gz * gz)
    total, flat = np.zeros_like(HEIGHT_MAP), 0.0
    key = math.atan2(CLOTH_KEY[1], CLOTH_KEY[0])
    for az in np.arange(16) * math.pi / 8:
        dx, dz = math.cos(az), math.sin(az)
        horizon = np.zeros_like(HEIGHT_MAP)
        for r in (0.016, 0.034, 0.060, 0.10, 0.17, 0.26):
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
# The meshes, as they're made: name -> positions, linear colours, texture
# coordinates or None, triangles, and which texture.

MESHES = []
TEXTURES = []       # (name, Pillow image: grey, or with a palette)


def mesh(name, positions, colours, triangles, uvs=None, texture=None):
    """Keeps the vertices the triangles use, once each. Colours as they look
    (0 to 1), and turned to linear light here, as glTF has them."""
    used = sorted({k for t in triangles for k in t})
    if not used:
        return
    at = {k: i for i, k in enumerate(used)}
    MESHES.append({
        "name": name, "positions": np.asarray(positions, float)[used],
        "colours": srgb_to_linear(np.clip(np.asarray(colours, float)[used], 0, 1)),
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

    def place(self, u, y):
        return self.at(np.stack([u, y], -1))

    def at_column(self, s):
        """How far along its foot is seen at screen column s."""
        k = (s - W / 2) / FOCAL
        p, a = xyz(self.p) - EYE, xyz(self.along)
        return float((k * (p @ FORWARD) - p[0]) / (a[0] - k * (a @ FORWARD)))


def grid(us, ys):
    return [(u, y) for u in us for y in ys]


def blur(a, sigma):
    r = np.arange(-int(3 * sigma), int(3 * sigma) + 1)
    k = np.exp(-(r / sigma) ** 2 / 2)
    k /= k.sum()
    pad = np.pad(a, [(len(r) // 2,) * 2, (len(r) // 2,) * 2, (0, 0)], mode="edge")
    pad = np.apply_along_axis(lambda m: np.convolve(m, k, "valid"), 0, pad)
    return np.apply_along_axis(lambda m: np.convolve(m, k, "valid"), 1, pad)


# ---------------------------------------------------------------------------
# 6. THE WALLS
#
# Each is a few triangles with its light as a 64 by 64 grey texture: the sun's
# edges come out soft, filtered, with no hard line for the screen to break up.
# The vertices carry the light's colour, warm in the sun and cool in the shade.
# There's nothing drawn where walls meet: each is simply lighter or darker than
# the next.

TEXELS = 64


def wall(name, w, colour, window, us, ys, foot=()):
    """window: (u0, u1, y0, y1), the part of it that's ever seen, which the
    texture covers. us, ys: where its vertices are; foot: more of them, along
    its foot, for the floor to share."""
    u0, u1, y0, y1 = window
    over = 4
    n = TEXELS * over
    light = lit_grid(w.place, w.normal, u0 + (u1 - u0) * spread(15), y0 + (y1 - y0) * spread(15))
    u, y = np.meshgrid(u0 + (np.arange(n) + 0.5) / n * (u1 - u0), y1 + (np.arange(n) + 0.5) / n * (y0 - y1))
    u, y = u.reshape(-1), y.reshape(-1)
    e = light(u, y) + sun_on(w.place(u, y), w.normal)
    seen = film(e * colour).reshape(TEXELS, over, TEXELS, over, 3).mean((1, 3))
    # Split it: brightness to the texture, colour to the vertices.
    around = blur(seen, 2.2)
    top = float(seen.max())

    def tint(uv):
        i = np.clip(((uv[:, 0] - u0) / (u1 - u0) * TEXELS).astype(int), 0, TEXELS - 1)
        j = np.clip(((uv[:, 1] - y1) / (y0 - y1) * TEXELS).astype(int), 0, TEXELS - 1)
        c = around[j, i]
        return c / c.max(1, keepdims=True) * top

    grey = np.clip(np.round(seen.max(2) / top * 255), 0, 255).astype(np.uint8)
    TEXTURES.append((name, Image.fromarray(grey, "L")))
    bottom = sorted(set([0.0, w.length] + [round(f, 6) for f in foot]))
    inner = [q for q in ys if 0 < q < WALL_TOP]
    regions = {"wall": [(q, 0.0) for q in bottom] + [(w.length, q) for q in inner] + [(w.length, WALL_TOP), (0.0, WALL_TOP)]
               + [(0.0, q) for q in inner][::-1]}
    v, t = triangulate(regions, points=[(a, b) for a in us for b in inner] + [(a, WALL_TOP) for a in us])
    uv = np.stack([(v[:, 0] - u0) / (u1 - u0), (v[:, 1] - y1) / (y0 - y1)], -1)
    mesh(name, w.at(v), tint(v), t["wall"], uv, name)


LEVELS = (0.35, 0.8, 1.3, 1.8, 2.3, 2.9, 3.6)
TILE_COLUMNS = (60.0, 128.0, 192.0, 260.0)      # where the floor's textures meet: see THE FLOOR
LEFT = Wall(SEAM, LEFT_END)
STAND = Wall(SEAM, PANEL_END)
EDGE = Wall(PANEL_END, PANEL_BACK, facing=(1.5, 2.6))
BACK = Wall(PANEL_BACK, BACK_END)
SIDE = Wall(CORNER, RIGHT_END)
STAND_FOOT = [STAND.at_column(s) for s in TILE_COLUMNS[:2]]
BACK_FOOT = [BACK.at_column(s) for s in TILE_COLUMNS[2:]]
wall("left wall", LEFT, LEFT_WALL, (0, 1.45, 0, 3.7), (0.2, 0.5, 0.9, 1.4), LEVELS)
wall("panel", STAND, PANEL, (0, STAND.length, 0, 3.7), (0.35, 0.8, 1.3, 1.8), LEVELS, STAND_FOOT)
wall("back wall", BACK, BACK_WALL, (0, BACK.length, 0, 4.0), (0.3, 0.9, 1.5, 2.1, 2.7), LEVELS, BACK_FOOT)
wall("right wall", SIDE, RIGHT_WALL, (0, 1.55, 0, 3.7), (0.2, 0.5, 0.9, 1.4), LEVELS)


def by_vertex(w, uv, colour, gain=1.0):
    p = w.at(uv)
    return film(gain * (gather(p + 0.012 * w.normal, w.normal, BOUNCE) + sun_on(p, w.normal)) * colour)


# The panel's own edge, a hand's width of it, blown out white as in the Vine.
v, t = triangulate({"edge": [(0, 0), (EDGE.length, 0)] + [(EDGE.length, y) for y in LEVELS] + [(EDGE.length, WALL_TOP), (0, WALL_TOP)]
                    + [(0, y) for y in LEVELS][::-1]})
mesh("panel edge", EDGE.at(v), by_vertex(EDGE, v, PANEL_EDGE, 2.4), t["edge"])

# Through the doorway in the corner: more gallery, full of light.
BEYOND_Z = -7.5
FAR = Wall((2.6, BEYOND_Z), (7.2, BEYOND_Z))
v, t = triangulate({"far": [(0, 0), (FAR.length, 0), (FAR.length, 1.2), (FAR.length, 5.2), (0, 5.2), (0, 1.2)]})
k = smoothstep(0, 2.5, v[:, 1])[:, None]
mesh("far wall", FAR.at(v), (1 - k) * np.array([232, 234, 236]) / 255 + k * np.array([252, 253, 253]) / 255, t["far"])
door = np.array([xyz(BACK_END), xyz(CORNER), xyz((7.2, BEYOND_Z)), xyz((2.6, BEYOND_Z))])
mesh("far floor", door, np.array([[250, 249, 244], [250, 249, 244], [214, 210, 200], [214, 210, 200]]) / 255, [(0, 1, 2), (0, 2, 3)])

# ---------------------------------------------------------------------------
# 7. THE FLOOR
#
# Eight textures, 64 by 32, each with its own palette of up to 256 colours,
# drawn as the camera sees them: about a pixel to a texel, so there's nothing
# finer than a pixel, and no mipmaps to miss. The cloth's hem, the boards and
# the tape are all in them. None of those edges is an edge of a triangle, so the
# cart's filter smooths every one.

TILE_ROWS = (150.0, 201.0, 252.0)
TILES = {}          # name -> s0, t0, s1, t1: the pixels each covers
for side, columns in (("left", (-8.0,) + TILE_COLUMNS[:2]), ("right", TILE_COLUMNS[2:] + (328.0,))):
    for i, (s0, s1) in enumerate(zip(columns, columns[1:])):
        for j, (t0, t1) in enumerate(zip(TILE_ROWS, TILE_ROWS[1:])):
            TILES[f"floor {side} {'far' if j == 0 else 'near'} {i + 1}"] = (s0, t0 - 9 * j, s1, t1)
TILE_W, TILE_H = 64, 32

# The boards: old, whitewashed, wide.
BOARD_WIDTH = 0.26
BOARD_ANGLE = math.radians(27)


def boards_tone(p):
    """How light each place on the boards is, about 1."""
    along = np.array([math.cos(BOARD_ANGLE), math.sin(BOARD_ANGLE)])
    u, v = p @ along, p @ np.array([-along[1], along[0]])
    k = np.floor(v / BOARD_WIDTH).astype(int)
    across = v / BOARD_WIDTH - k
    tones = np.random.default_rng(7).uniform(-1, 1, 64)
    shade = 1.0 + 0.10 * tones[k % 64]
    for f, g, a in ((29, 2.1, 0.035), (47, 3.7, 0.03)):
        shade += a * np.sin(f * v + 2.2 * np.sin(g * u + k * 1.7) + k * 2.9) * (0.5 + 0.5 * np.sin(g * 1.9 * u + k))
    edge = np.minimum(across, 1 - across) * BOARD_WIDTH
    return shade - 0.34 * np.exp(-(edge / 0.020) ** 2)


# The tape: a scrap of hot pink on the cloth, folded over on itself. In pixels.
TAPE_AT = np.array([84.0, 214.0])
TAPE_FLAT = TAPE_AT + np.array([(-7.6, 0.6), (-0.8, -4.6), (3.4, -3.4), (0.2, 1.4)])
TAPE_FOLD = TAPE_AT + np.array([(3.4, -3.4), (8.2, 3.8), (5.6, 6.0), (0.2, 1.4)])


def inside_polygon(p, poly):
    inside = np.zeros(len(p), bool)
    for (x0, y0), (x1, y1) in zip(poly, np.roll(poly, 1, 0)):
        if y0 != y1:
            inside ^= ((y0 > p[:, 1]) != (y1 > p[:, 1])) & (p[:, 0] < (x1 - x0) * (p[:, 1] - y0) / (y1 - y0) + x0)
    return inside


FLOOR_LIGHT = lit_grid(lambda x, z: np.stack([x, np.full_like(x, 0.02), z], -1), np.array([0, 1.0, 0]),
                       -3.0 + 6.05 * spread(34), -4.05 + 3.95 * spread(26))
CLOTH_CONTRAST = 0.92       # how strongly the folds show: as in the first version


def floor_seen(st):
    """What the camera sees through each point of the screen: down each ray to
    the first of the cloth it meets, folds in front of folds and all."""
    hit = np.full(len(st), -1.0)
    top_y = 0.18
    before, last = top_y, None
    for y in np.linspace(top_y, 0.0, 110):
        gap = cloth_height(on_floor(st, y)[:, [0, 2]]) - y
        new = (hit < 0) & (gap >= 0)
        k = 1.0 if last is None else np.clip(-last / np.maximum(gap - last, 1e-9), 0, 1)
        hit = np.where(new, before + k * (y - before), hit)
        before, last = y, gap
    hit = np.maximum(hit, 0)
    base, top = on_floor(st, 0.0), on_floor(st, 0.1)
    p = base + (top - base) * (hit / 0.1)[:, None]
    xz = p[:, [0, 2]]
    light = FLOOR_LIGHT(xz[:, 0], xz[:, 1]) + sun_on(p + (0, 0.01, 0), np.array([0, 1.0, 0]))
    relief = np.clip(1 + CLOTH_CONTRAST * (read_map(LIGHT_MAP, xz) - 1), 0.3, 1.12)
    cloth = film(light * CLOTH) * relief[:, None]
    # The boards, in the soft shadow of the hem.
    d, _, _ = to_line(xz, HEM_XZ)
    wood = light * BOARDS * (np.clip(boards_tone(xz), 0.2, 1.3) * (1 - 0.55 * np.exp(-(d / 0.11) ** 2)))[:, None]
    out = np.where(off_the_cloth(xz)[:, None], film(wood), cloth)
    for outline, tone in ((TAPE_FLAT, 1.0), (TAPE_FOLD, 0.62)):
        on = inside_polygon(st, outline)
        out[on] = film(light * TAPE * tone)[on]
    return np.clip(out, 0, 1)


def to_palette(rgb):
    """A picture in the cart's 5 bits a channel, the rounding spread about
    (Floyd and Steinberg's way), saved with a palette of what it uses."""
    h, w = rgb.shape[:2]
    want, five = rgb * 31, np.zeros((h, w, 3), int)
    for y in range(h):
        for x in range(w):
            five[y, x] = np.clip(np.round(want[y, x]), 0, 31)
            error = np.clip(want[y, x] - five[y, x], -0.5, 0.5) * 0.8
            for dx, dy, part in ((1, 0, 7), (-1, 1, 3), (0, 1, 5), (1, 1, 1)):
                if 0 <= x + dx < w and y + dy < h:
                    want[y + dy, x + dx] += error * part / 16
    colours, index = np.unique(five.reshape(-1, 3), axis=0, return_inverse=True)
    if len(colours) > 256:      # never yet
        raise RuntimeError(f"{len(colours)} colours, too many for a palette")
    image = Image.fromarray(index.reshape(h, w).astype(np.uint8), "P")
    image.putpalette(np.round(colours * 255 / 31).astype(np.uint8).reshape(-1).tolist())
    return image


for name, (s0, t0, s1, t1) in TILES.items():
    over = 4
    s, t = np.meshgrid(s0 + (np.arange(TILE_W * over) + 0.5) / (TILE_W * over) * (s1 - s0),
                       t0 + (np.arange(TILE_H * over) + 0.5) / (TILE_H * over) * (t1 - t0))
    seen = floor_seen(np.stack([s, t], -1).reshape(-1, 2)).reshape(TILE_H, over, TILE_W, over, 3).mean((1, 3))
    TEXTURES.append((name, to_palette(seen)))


# One sheet of triangles for all of it, in screen pixels, cut where the textures
# meet. It has the folds' rise and fall as well as their picture.
def key3(st):
    return (round(float(st[0]), 3), round(float(st[1]), 3))


fixed = {}      # a floor vertex on some other surface's edge: exactly where that surface has it


def boundary(places):
    """Points in the world, as the floor's vertices: where each one is on the screen."""
    out = []
    for p in places:
        key = key3(to_screen(p))
        fixed[key] = np.array(p, float)
        out.append(key)
    return out


def foot_line(w, us):
    return boundary(w.at([(u, 0.0) for u in us]))


left_line = foot_line(LEFT, (LEFT.length, 0.0))                 # from out of the frame, in to the corner
panel_line = foot_line(STAND, [0.0] + [round(u, 6) for u in STAND_FOOT] + [STAND.length])
back_line = foot_line(BACK, [0.0] + [round(u, 6) for u in BACK_FOOT] + [BACK.length])
side_line = foot_line(SIDE, (0.0, SIDE.length))
PLINTH_SIDES = (0.0, 0.5, 1.0)
plinth_left = boundary([xyz(PL_BL + k * (PL_FL - PL_BL)) for k in PLINTH_SIDES])
plinth_right = boundary([xyz(PL_FR + k * (PL_BR - PL_FR)) for k in PLINTH_SIDES])

left_edge, right_edge = left_line[0][0], side_line[-1][0]
outline = (left_line + panel_line[1:] + back_line + side_line + [(right_edge, BOTTOM), (TILE_COLUMNS[3], BOTTOM), (204.0, BOTTOM)] + plinth_right
           + plinth_left + [(122.0, BOTTOM), (TILE_COLUMNS[0], BOTTOM), (left_edge, BOTTOM)])
row = TILE_ROWS[1]
# Rows of vertices, close enough that the textures, drawn flat to the screen,
# aren't bent by the floor's depth.
ROWS = (166.0, 174.0, 183.0, 192.0, row, 211.0, 222.0, 234.0)
cuts = [[(left_edge, row), (TILE_COLUMNS[0], row), (TILE_COLUMNS[1], row), plinth_left[0]],
        [(right_edge, row), (TILE_COLUMNS[3], row), (TILE_COLUMNS[2], row), plinth_right[-1]],
        [panel_line[1]] + [(TILE_COLUMNS[0], r) for r in ROWS] + [(TILE_COLUMNS[0], BOTTOM)],
        [panel_line[2]] + [(TILE_COLUMNS[1], r) for r in ROWS if r <= row],
        [back_line[1]] + [(TILE_COLUMNS[2], r) for r in ROWS if r <= row],
        [back_line[2]] + [(TILE_COLUMNS[3], r) for r in ROWS] + [(TILE_COLUMNS[3], BOTTOM)]]
outline_with_cuts = []
for a, b in zip(outline, outline[1:] + outline[:1]):       # the cuts' ends, where they meet the outline
    outline_with_cuts.append(a)
    for p in sorted({cuts[0][0], cuts[1][0], cuts[2][-1], cuts[5][-1]}, key=lambda q: math.hypot(q[0] - a[0], q[1] - a[1])):
        if a != p != b and abs(cross2(a, b, p)) < 1e-6 * math.hypot(b[0] - a[0], b[1] - a[1]) + 1e-9 \
                and min(a[0], b[0]) - 1e-9 <= p[0] <= max(a[0], b[0]) + 1e-9 and min(a[1], b[1]) - 1e-9 <= p[1] <= max(a[1], b[1]) + 1e-9:
            outline_with_cuts.append(p)

# Vertices along the folds' crests and at their feet, and a few between.
points = [(s, r) for r in ROWS for s in (-20, 0, 18, 40, 82, 104, 212, 236, 284, 308, 332)]
taken = outline_with_cuts + [p for c in cuts for p in c]
for line, height, front, back, kind in FOLDS:
    if height < 0.035:
        continue
    pts = stretched(curve(line, 1.0))
    crest = pts[np.linspace(0, len(pts) - 1, 9 if height > 0.045 else 6).astype(int)[1:-1]]
    foot = to_screen(on_floor(crest) + (0, 0, 1.25 * GROWN * front))
    points += [tuple(p) for p in np.vstack([crest, foot])]
for d in (0.10, 0.26):      # and along the hem's roll
    side = np.gradient(HEM_XZ, axis=0)
    side = np.stack([side[:, 1], -side[:, 0]], -1) / np.linalg.norm(side, axis=1, keepdims=True)
    points += [tuple(to_screen(xyz(p))) for p in (HEM_XZ + d * side)[10:-14:9]]
allowed = []
for p in points:
    if in_polygon(p, outline) and not (133 < p[0] < 188):
        apart = min(math.hypot(p[0] - q[0], p[1] - q[1]) for q in taken + allowed)
        from_cut = min(abs(p[0] - c) for c in TILE_COLUMNS)
        if apart > 3.5 and from_cut > 1.5 and (p[1] == row or abs(p[1] - row) > 1.5):
            allowed.append((float(p[0]), float(p[1])))
v, t = triangulate({"floor": outline_with_cuts}, lines=cuts, points=allowed, merge=1e-3)
floor_points = on_floor(v)
floor_points[:, 1] = cloth_height(floor_points[:, [0, 2]])
for i, p in enumerate(v):
    if key3(p) in fixed:
        floor_points[i] = fixed[key3(p)]
drawn_at = to_screen(floor_points)          # as it's seen, folds and all: what the textures are drawn from
tiles = {}
for tri in t["floor"]:
    s, r = v[list(tri)].mean(0)
    name = "floor behind"                   # under the umbrella and behind the plinth: never seen
    for tile, (s0, t0, s1, t1) in TILES.items():
        if (s0 < s < s1 or (s0 < 0 and s < s0) or (s1 > 320 and s > s1)) and ("far" in tile) == (r < TILE_ROWS[1]):
            name = tile
    tiles.setdefault(name, []).append(tri)
for name, triangles in tiles.items():
    if name in TILES:
        s0, t0, s1, t1 = TILES[name]
        uv = np.stack([(drawn_at[:, 0] - s0) / (s1 - s0), (drawn_at[:, 1] - t0) / (t1 - t0)], -1)
        mesh(name, floor_points, np.ones((len(v), 3)), triangles, uv, name)
    else:
        mesh(name, floor_points, floor_seen(drawn_at), triangles)
# The sliver of floor in front of the plinth, for when the camera dips.
front = floor_points[[int(np.hypot(*(v - p).T).argmin()) for p in (plinth_left[-1], (122.0, BOTTOM), (204.0, BOTTOM), plinth_right[0])]]
mesh("floor in front", front, floor_seen(to_screen(front)), [(0, 1, 2), (0, 2, 3)])

# ---------------------------------------------------------------------------
# 8. THE PLINTH. Its top is under the umbrella, but it's there.

FRONT = Wall(PL_FL, PL_FR)
rows = (0.16, 0.32, 0.46, 0.60, 0.76)
v, t = triangulate({"front": [(0, 0), (FRONT.length, 0)] + [(FRONT.length, y) for y in rows] + [(FRONT.length, PLINTH_TOP), (0, PLINTH_TOP)]
                    + [(0, y) for y in rows][::-1]}, points=grid((0.10, 0.24, 0.47, 0.61), rows))
mesh("plinth front", FRONT.at(v), by_vertex(FRONT, v, PLINTH, 2.8), t["front"])
for name, a, b, facing, ks in (("plinth right side", PL_FR, PL_BR, (3.0, 0.5), PLINTH_SIDES),
                               ("plinth left side", PL_FL, PL_BL, (-3.0, 0.5), PLINTH_SIDES)):
    w = Wall(a, b, facing=facing)
    v, t = triangulate({"side": [(k * w.length, 0) for k in ks] + [(w.length, PLINTH_TOP), (0, PLINTH_TOP)] + [(0, y) for y in rows][::-1]})
    mesh(name, w.at(v), by_vertex(w, v, PLINTH), t["side"])
top = np.array([xyz(p, PLINTH_TOP) for p in (PL_FL, PL_FR, PL_BR, PL_BL)])
up = np.array([0, 1.0, 0])
mesh("plinth top", top, film((gather(top + 0.01 * up, up, BOUNCE) + sun_on(top, up)) * PLINTH), [(0, 1, 2), (0, 2, 3)])

# ---------------------------------------------------------------------------
# 9. THE FILE


def quaternion_x(angle):
    return [math.sin(angle / 2), 0.0, 0.0, math.cos(angle / 2)]


def write_glb(path):
    gltf = {"asset": {"version": "2.0", "generator": "gallery.py"}, "scene": 0,
            "scenes": [{"name": "gallery", "nodes": [], "extras": {"background": "#c8c8cc"}}],
            "nodes": [], "meshes": [], "materials": [], "accessors": [], "bufferViews": [], "buffers": [],
            "cameras": [{"type": "perspective", "perspective": {"yfov": YFOV, "aspectRatio": 1.3333, "znear": 0.5, "zfar": 20.0}}]}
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
        image.save(out, "PNG")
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
