#!/usr/bin/env python3
"""The mask, a scene for the title screen: writes mask.glb.

    python3 make_mask.py [OUT.glb]

Needs numpy, scipy and Pillow. Lengths are in centimetres until the file is
written (which is in metres), +x to the picture's right, +y up, +z towards
the camera. Colours are thought of in sRGB, 0 to 1, as the TV shows them, and
converted to linear on the way out.

How it goes:
  1. sculpt()     the vacuum-formed face, a height over (x, y)
  2. the paint    outlines traced from the still, straightened (EYE, BROW...)
  3. shade_*()    what each point looks like: paint, or plastic with its
                  alpha, lit by the lamp and the ceiling, and baked
                  as the mask sits at rest
  4. mesh_face()  triangles that follow every outline of the paint, with
                  vertices added where the paint's shading or the plastic's
                  shape bends most
  5. skin()       the plastic's own look, the rouge and the reflections with
                  it, painted in textures with their alpha
  6. the string, the gleam on the lip, and the shadow, which is worked out by
     shining the lamp through the finished mask
  7. the wall, and the .glb
"""

import io
import json
import math
import struct
import sys

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter
from scipy.spatial import Delaunay, cKDTree

# ---------------------------------------------------------------------------
# What to change first

PAINT_VERTICES = 110        # added inside the liner and the brows: more is smoother, and slower
PLASTIC_OFF = 0.13          # cm the plastic's triangles may stray from its true shape
TILT_REST = -13.0           # degrees, clockwise: the still's is 22, the middle of the swing here
YAW_REST = 9.0              # the nose a little to the right, as in the still
PITCH_REST = 2.0
SWING_DEGREES = 13.0        # the head tilt, each way
SWING_SECONDS = 9.0
SWING_AXIS = (0.0, 0.40, 0.92)  # mostly the line of sight (a tilt), partly upright (a turn)
MOUTH = (0.0, -5.5, 4.0)    # what it swings about, so the forehead travels furthest
NECK = 8.7                  # and how far back along that axis its node's origin is: behind
                            # the face, at the neck, where a head would turn

CAMERA = (5.6, 2.3, 68.0)   # looks straight down -z
YFOV = 33.0
WALL_Z = -19.0
SHADOW_Z = -17.0            # the shadow's sheet, 2 cm off the wall
LIGHT = (-56.0, 13.0, 100.0)    # the lamp that throws the shadow
LAMP_SIZE = 2.6             # across: how soft the shadow is


# ---------------------------------------------------------------------------
# Small tools


def smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def bump(x, y, cx, cy, sx, sy, angle=0.0):
    c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
    dx, dy = x - cx, y - cy
    u, v = (c * dx + s * dy) / sx, (-s * dx + c * dy) / sy
    return np.exp(-0.5 * (u * u + v * v))


def spline(points, n_per=16, closed=False):
    """A smooth curve through the points (Catmull-Rom)."""
    p = np.asarray(points, float)
    if closed:
        q = np.vstack([p[-1], p, p[0], p[1]])
    else:
        q = np.vstack([2 * p[0] - p[1], p, 2 * p[-1] - p[-2]])
    out = []
    for i in range(1, len(q) - 2):
        t = np.linspace(0, 1, n_per, endpoint=False)[:, None]
        a, b, c, d = q[i - 1], q[i], q[i + 1], q[i + 2]
        out.append(0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t ** 2
                          + (3 * b - a - 3 * c + d) * t ** 3))
    out = np.vstack(out)
    return out if closed else np.vstack([out, p[-1]])


def resample(curve, step):
    """Points evenly along a curve, its ends kept."""
    d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(curve, axis=0), axis=1))]
    n = max(1, int(round(d[-1] / step)))
    at = np.linspace(0, d[-1], n + 1)
    return np.column_stack([np.interp(at, d, curve[:, k]) for k in range(curve.shape[1])])


def inside(polygon, p):
    """Which of the points p are in the polygon."""
    x, y = p[:, 0], p[:, 1]
    a, b = polygon, np.roll(polygon, -1, axis=0)
    hit = np.zeros(len(p), bool)
    for (x0, y0), (x1, y1) in zip(a, b):
        if y0 == y1:
            continue
        cross = ((y0 > y) != (y1 > y)) & (x < (x1 - x0) * (y - y0) / (y1 - y0) + x0)
        hit ^= cross
    return hit


def distance_to(polyline, p, closed=True):
    a = polyline
    b = np.roll(polyline, -1, axis=0)
    if not closed:
        a, b = a[:-1], b[:-1]
    d = b - a
    best = np.full(len(p), 1e9)
    for (ax, ay), (dx, dy) in zip(a, d):
        t = np.clip(((p[:, 0] - ax) * dx + (p[:, 1] - ay) * dy) / max(dx * dx + dy * dy, 1e-12), 0, 1)
        best = np.minimum(best, np.hypot(p[:, 0] - ax - t * dx, p[:, 1] - ay - t * dy))
    return best


def unit(v):
    v = np.asarray(v, float)
    return v / np.linalg.norm(v, axis=-1, keepdims=True)


def rgb(text):
    return np.array([int(text[i:i + 2], 16) for i in (0, 2, 4)], float) / 255


def turn(axis, degrees):
    x, y, z = unit(axis)
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    k = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
    return np.eye(3) + s * k + (1 - c) * (k @ k)


# ---------------------------------------------------------------------------
# 1. The face

OUTLINE_HALF = [(0, 11.5), (3.3, 10.95), (5.8, 9.4), (7.4, 7.0), (8.15, 4.2), (8.3, 1.4), (8.0, -1.4),
                (7.2, -4.2), (6.0, -6.8), (4.5, -9.1), (2.5, -10.9), (0, -11.5)]
_half = np.array(OUTLINE_HALF, float)
_full = np.vstack([_half, _half[-2:0:-1] * (-1, 1)])
OUTLINE = spline(_full, 24, closed=True)
_angle = np.arctan2(OUTLINE[:, 1], OUTLINE[:, 0])
_order = np.argsort(_angle)
_angle, _radius = _angle[_order], np.linalg.norm(OUTLINE, axis=1)[_order]


def outline_radius(theta):
    return np.interp(theta, _angle, _radius, period=2 * math.pi)


def rho(x, y):
    """How far out a point is, 0 at the middle, 1 at the mask's edge."""
    return np.hypot(x, y) / outline_radius(np.arctan2(y, x))


DEPTH = 6.6


def sculpt(x, y):
    x, y = np.asarray(x, float), np.asarray(y, float)
    ax = np.abs(x)
    r = np.clip(rho(x, y), 0, 1)
    z = DEPTH * np.sqrt(np.clip(1 - r ** 2.5, 0, None))
    fade = 1 - smoothstep(0.80, 1.0, r)         # the features die away towards the edge
    f = 0
    f += 0.45 * bump(ax, y, 3.6, 5.2, 2.6, 1.0, -8)             # brow ridge
    f += -1.15 * bump(ax, y, 3.3, 2.0, 2.2, 1.35, 8)            # eye sockets
    f += 0.75 * bump(ax, y, 3.9, 3.3, 1.7, 0.85)                # the lids
    f += 0.75 * bump(ax, y, 5.0, -1.3, 1.9, 1.7, -25)           # cheekbones
    # The nose: a ridge that rises to its tip, a ball, two wings, cut off below.
    along = smoothstep(5.2, -1.4, y)
    width = 0.72 + 0.42 * along
    under = smoothstep(-3.05, -2.0, y)
    f += (0.45 + 2.0 * along ** 1.35) * np.exp(-0.5 * (x / width) ** 2) * under * smoothstep(6.4, 3.6, y)
    f += 0.75 * bump(x, y, 0, -1.55, 0.95, 0.75) * under
    f += 0.95 * bump(ax, y, 1.35, -2.05, 0.55, 0.55) * under
    # The mouth: a mound, two lips, the parting, and the dip below.
    f += 1.05 * bump(x, y, 0, -5.9, 2.9, 1.9)
    f += 0.55 * bump(x, y, 0, -5.25, 1.9, 0.42)
    f += 0.80 * bump(x, y, 0, -7.05, 1.6, 0.50)
    f += -0.45 * bump(x, y, 0, -6.2, 1.9, 0.22)
    f += -0.55 * bump(x, y, 0, -8.45, 1.9, 0.50)
    f += 1.15 * bump(x, y, 0, -9.75, 1.9, 1.0)                  # chin
    f += -0.22 * bump(ax, y, 3.4, -4.3, 0.75, 1.8, -28)         # the folds beside the mouth
    return z + f * fade


def normals(x, y):
    h = 0.02
    dx = (sculpt(x + h, y) - sculpt(x - h, y)) / (2 * h)
    dy = (sculpt(x, y + h) - sculpt(x, y - h)) / (2 * h)
    return unit(np.column_stack([-dx, -dy, np.ones_like(dx)]))


WARM = rgb("fff3dc")
COOL = rgb("dfe2ff")


# ---------------------------------------------------------------------------
# 2. The paint, traced from the still. x is outwards from the nose; each
# outline is a chain of curves that share their ends, so neighbours share
# every vertex along the line between them.

EYE_TOP = [(5.95, 2.35), (5.2, 2.95), (4.25, 3.15), (3.3, 2.95), (2.45, 2.3), (1.80, 1.45)]
EYE_BOTTOM = [(1.80, 1.45), (2.6, 0.95), (3.6, 0.75), (4.7, 0.98), (5.5, 1.55), (5.95, 2.35)]
LINER_WING = [(7.05, 2.55), (6.45, 2.38), (5.95, 2.35)]
LINER_TIP = [(1.80, 1.45), (1.15, 1.35)]
LINER_OUT = [(7.05, 2.55), (6.6, 3.0), (6.05, 3.38)]
LINER_TOP = [(6.05, 3.38), (5.1, 3.85), (4.05, 3.98), (3.05, 3.65), (2.25, 2.85), (1.65, 2.0), (1.15, 1.35)]
SHADOW_LOBE = [(6.05, 3.38), (6.75, 3.52), (7.25, 4.05), (7.25, 4.7), (6.95, 5.15)]
SHADOW_TOP = [(6.95, 5.15), (6.2, 5.75), (5.2, 6.12), (4.2, 6.15), (3.25, 5.9), (2.45, 5.35), (1.85, 4.70)]
SHADOW_IN = [(1.85, 4.70), (1.30, 3.85), (0.95, 2.95), (0.90, 2.05), (1.15, 1.35)]
BROW_TOP = [(6.95, 5.15), (6.45, 6.0), (5.5, 6.6), (4.4, 6.85), (3.3, 6.65), (2.3, 6.1), (1.5, 5.65), (0.95, 5.5)]
BROW_END = [(0.95, 5.5), (0.80, 5.05), (1.10, 4.72), (1.85, 4.70)]

LIP_TOP = [(-2.75, -5.75), (-1.9, -5.15), (-0.95, -4.58), (-0.45, -4.62), (0, -4.85), (0.45, -4.62), (0.95, -4.58),
           (1.9, -5.15), (2.75, -5.75)]
LIP_BOTTOM = [(2.75, -5.75), (2.2, -6.65), (1.35, -7.45), (0, -7.85), (-1.35, -7.45), (-2.2, -6.65), (-2.75, -5.75)]
GAP_TOP = [(-1.85, -6.0), (-1.0, -5.92), (0, -6.02), (1.0, -5.92), (1.85, -6.0)]
GAP_BOTTOM = [(1.85, -6.0), (1.0, -6.5), (0, -6.68), (-1.0, -6.5), (-1.85, -6.0)]

STEP = 0.62                 # cm between vertices along an outline: about four pixels


# Hard-edged reflections on the clear plastic: the lamp's, over the forehead,
# and the pale curtain's, along the jaw. Each is two curves between the same
# two ends, its colour, and how strong it is at its first end and its last.
REFLECTIONS = {
    "glint_brow": ([(-6.35, 6.95), (-5.75, 8.0), (-4.7, 9.05), (-3.4, 9.85), (-1.9, 10.3), (-1.0, 10.35)],
                   [(-1.0, 10.35), (-1.35, 9.85), (-2.8, 9.35), (-4.2, 8.45), (-5.3, 7.4), (-6.35, 6.95)], WARM, 0.62, 0.92),
    "glint_brow_end": ([(-0.25, 10.0), (0.0, 10.45), (0.75, 10.5), (1.25, 10.35)],
                       [(1.25, 10.35), (1.05, 9.9), (0.4, 9.8), (-0.25, 10.0)], WARM, 0.85, 0.70),
    "glint_jaw": ([(6.75, -3.6), (5.75, -6.0), (4.3, -8.2), (2.7, -9.9)],
                  [(2.7, -9.9), (3.75, -8.0), (5.1, -6.0), (6.75, -3.6)], COOL, 0.42, 0.56),
}


def chain(*curves):
    """Curves end to end, as one closed polygon."""
    return np.vstack([c[:-1] for c in curves])


def paint_outlines():
    """Every curve, sampled, and the regions they close: {name: polygon}."""
    curves, regions = [], {}
    for side, s in (("l", -1), ("r", 1)):
        c = {name: resample(spline(np.array(points) * (s, 1)), STEP * k) for name, points, k in (
            ("eye_top", EYE_TOP, 1.1), ("eye_bottom", EYE_BOTTOM, 1.1), ("wing", LINER_WING, 1.0),
            ("tip", LINER_TIP, 1.2), ("out", LINER_OUT, 1.2), ("top", LINER_TOP, 1.1), ("lobe", SHADOW_LOBE, 1.0),
            ("shadow_top", SHADOW_TOP, 1.1), ("shadow_in", SHADOW_IN, 1.2), ("brow_top", BROW_TOP, 1.15),
            ("brow_end", BROW_END, 1.0))}
        curves += list(c.values())
        regions["hole_eye_" + side] = chain(c["eye_top"], c["eye_bottom"])
        regions["liner_" + side] = chain(c["out"], c["top"], c["tip"][::-1], c["eye_top"][::-1], c["wing"][::-1])
        regions["shadow_" + side] = chain(c["lobe"], c["shadow_top"], c["shadow_in"], c["top"][::-1])
        regions["brow_" + side] = chain(c["brow_top"], c["brow_end"], c["shadow_top"][::-1])
    lip = {name: resample(spline(np.array(points)), STEP * k) for name, points, k in (
        ("top", LIP_TOP, 1.0), ("bottom", LIP_BOTTOM, 1.1), ("gap_top", GAP_TOP, 1.2), ("gap_bottom", GAP_BOTTOM, 1.2))}
    curves += list(lip.values())
    regions["hole_mouth"] = chain(lip["gap_top"], lip["gap_bottom"])
    regions["lips"] = chain(lip["top"], lip["bottom"])
    return curves, regions


# ---------------------------------------------------------------------------
# The pose at rest

REST = turn((0, 0, 1), TILT_REST) @ turn((0, 1, 0), YAW_REST) @ turn((1, 0, 0), -PITCH_REST)


def to_world(p):
    """From the mask's own axes to the scene, at rest."""
    p = np.asarray(p, float)
    return (p - MOUTH) @ REST.T + MOUTH


# ---------------------------------------------------------------------------
# 3. What each point looks like. Colours in sRGB; the plastic has an alpha.


# Towards each light, the colour of its glint, how wide the glint is
# (degrees), how strong, and the same for the sheen round it.
LIGHTS = (
    (unit((-0.50, 0.62, 0.72)), WARM, 8.0, 0.80, 22.0, 0.16),       # the lamp
    (unit((0.10, 0.95, 0.35)), WARM, 9.0, 0.40, 20.0, 0.10),        # the ceiling it bounces off
)


def lighting(x, y, n=None, z=None):
    """The glints at each point, as (colour, amount) a light, and how edge-on
    the surface is."""
    if n is None:
        n = normals(x, y)
    if z is None:
        z = sculpt(x, y)
    n = n @ REST.T
    p = to_world(np.column_stack([x, y, z]))
    v = unit(np.array(CAMERA) - p)
    facing = np.clip(np.sum(n * v, -1), 0, 1)
    glints = []
    for towards, colour, sharp, strong, wide, soft in LIGHTS:
        h = unit(towards + v)
        angle = np.degrees(np.arccos(np.clip(np.sum(n * h, -1), -1, 1)))
        glints.append((colour, strong * np.exp(-(angle / sharp) ** 2) + soft * np.exp(-(angle / wide) ** 2)))
    lamp = np.clip(np.sum(n * unit((-0.45, 0.45, 0.8)), -1), 0, 1)
    return glints, facing, lamp


def over(below, colour, amount):
    """(colour, alpha) with a layer of `amount` of `colour` laid on it."""
    c, a = below
    out = a + amount * (1 - a)
    mixed = (c * (a * (1 - amount))[:, None] + colour * amount[:, None]) / np.maximum(out, 1e-6)[:, None]
    return mixed, out


CHEEK = (5.25, -2.35)
PINK, PINK_DEEP = rgb("ff5f9a"), rgb("f0306a")

# Glints put in by hand, as the still has them: x, y, half-length, half-width,
# slant, how strong.
PLASTIC_GLINTS = (
    (-0.95, 8.3, 2.5, 0.75, 8, 0.55),       # the forehead's, broad
    (-0.10, 0.6, 1.9, 0.24, 90, 0.75),      # down the nose
    (-0.25, -1.35, 0.42, 0.36, 0, 0.95),    # its tip
    (-0.35, -3.95, 0.45, 0.60, 0, 0.45),    # over the lip
    (-3.6, -0.35, 1.3, 0.35, -18, 0.55),    # under the eye
    (-0.55, -9.7, 0.9, 0.4, 0, 0.55),       # chin
)


def rouge(x, y):
    d = np.hypot((np.abs(x) - CHEEK[0]) / 2.05, (y - CHEEK[1]) / 1.85)
    return 0.86 * np.exp(-(d ** 2.4))


def shade_plastic(x, y, z=None, n=None, holes=None):
    glints, facing, _ = lighting(x, y, n, z)
    count = len(x)
    ax = np.abs(x)
    # The plastic itself: a slight milky haze, thicker seen edge-on, and dark
    # just inside its edge, where it bends the light away (not too dark: seen
    # from the side that band is under a pixel wide, and would break into dots).
    edge = np.clip(1 - facing, 0, 1)
    look = np.tile(rgb("f2ead8"), (count, 1)), np.full(count, 0.07)
    look = over(look, rgb("3a3029"), np.minimum(0.62 * edge ** 2.6, 0.24))
    # Rouge, sprayed on: soft all round.
    d = np.hypot((ax - CHEEK[0]) / 2.05, (y - CHEEK[1]) / 1.85)
    deep = np.exp(-(d / 0.75) ** 2)[:, None]
    look = over(look, PINK * (1 - deep) + PINK_DEEP * deep, rouge(x, y))
    # Nostrils, and the shade under the nose and the lower lip.
    look = over(look, rgb("2e1c18"), 0.72 * bump(ax, y, 0.80, -2.75, 0.42, 0.24, -14))
    look = over(look, rgb("5a4030"), 0.30 * bump(x, y, 0, -8.55, 1.5, 0.35))
    look = over(look, rgb("5a4030"), 0.22 * bump(ax, y, 1.35, 1.0, 0.45, 1.6))
    # The cut edge round the holes catches the light.
    if holes is not None:
        p = np.column_stack([x, y])
        near = np.min([distance_to(h, p) for h in holes], axis=0)
        look = over(look, WARM, 0.60 * np.exp(-(near / 0.16)))
    for colour, amount in glints:
        look = over(look, colour, np.clip(amount, 0, 0.95))
    for gx, gy, a, b, slant, strong in PLASTIC_GLINTS:
        look = over(look, WARM, strong * bump(x, y, gx, gy, a * 0.6, b * 0.6, slant))
    return look


def reflect(look, x, y):
    """The hard-edged reflections, over what's there."""
    p = np.column_stack([x, y])
    for one, other, colour, first, last in REFLECTIONS.values():
        a, b = spline(one), spline(other)
        on = inside(np.vstack([a[:-1], b[:-1]]), p)
        way = a[-1] - a[0]
        t = np.clip((p - a[0]) @ way / (way @ way), 0, 1)
        look = over(look, colour, on * (first + (last - first) * t))
    return look


def shade_paint(x, y, base, dark, gloss, touches):
    """Glossy opaque paint: its colour from dark to light with the lamp, then
    the glints, then the touches."""
    glints, facing, lamp = lighting(x, y)
    t = smoothstep(0.15, 0.95, lamp)[:, None]
    c = dark * (1 - t) + base * t
    look = c, np.ones(len(x))
    for colour, amount in glints:
        look = over(look, colour, np.clip(gloss * amount, 0, 0.9))
    for colour, gx, gy, a, b, slant, strong in touches:
        look = over(look, colour, strong * bump(x, y, gx, gy, a * 0.6, b * 0.6, slant))
    return look


SKY = rgb("8fd0e6")
SHADOW_TOUCHES = {
    "l": ((SKY, -4.6, 5.25, 1.5, 0.55, 12, 0.75), (WARM, -4.3, 5.42, 1.25, 0.50, 8, 0.95), (WARM, -3.1, 4.55, 0.7, 0.22, -14, 0.6),
          (rgb("0c3a58"), -1.5, 3.2, 0.5, 1.3, 20, 0.6), (rgb("1a93b4"), -6.6, 4.3, 0.7, 0.7, 0, 0.7)),
    "r": ((SKY, 3.4, 5.1, 1.2, 0.45, -14, 0.55), (WARM, 3.1, 5.25, 0.55, 0.28, -10, 0.6),
          (rgb("0a3350"), 6.5, 4.2, 0.9, 1.0, 0, 0.55), (rgb("0c3a58"), 1.5, 3.2, 0.5, 1.3, -20, 0.5)),
}
LINER_TOUCHES = {
    "l": ((rgb("d8d2c8"), -4.0, 3.62, 0.95, 0.24, -4, 0.80),),
    "r": ((rgb("d8d2c8"), 3.35, 3.45, 0.75, 0.22, 24, 0.75),),
}
BROW_TOUCHES = {
    "l": ((rgb("a09a92"), -1.25, 5.25, 0.5, 0.3, -30, 0.7), (rgb("6a645e"), -3.9, 6.55, 1.2, 0.2, 6, 0.6)),
    "r": ((rgb("6a645e"), 3.2, 6.35, 1.0, 0.2, 24, 0.5),),
}
LIP_TOUCHES = (
    (rgb("8a0a1c"), 0, -5.95, 2.4, 0.35, 0, 0.55),
    (rgb("ff8078"), -0.1, -5.2, 1.9, 0.30, 0, 0.45),
    (WARM, -0.95, -6.98, 0.62, 0.26, -24, 0.95),
    (WARM, 0.45, -7.12, 0.42, 0.20, 12, 0.80),
    (WARM, -0.75, -4.95, 0.42, 0.16, 30, 0.55),
)


def shade(name, x, y, holes):
    side = name[-1]
    if name.startswith("shadow"):
        return shade_paint(x, y, rgb("166f98"), rgb("083452"), 0.35, SHADOW_TOUCHES[side])
    if name.startswith("liner"):
        return shade_paint(x, y, rgb("1c1a1e"), rgb("0a090c"), 0.20, LINER_TOUCHES[side])
    if name.startswith("brow"):
        return shade_paint(x, y, rgb("1e1a1c"), rgb("0c0a0c"), 0.14, BROW_TOUCHES[side])
    if name == "lips":
        return shade_paint(x, y, rgb("e02f3c"), rgb("a01226"), 0.30, LIP_TOUCHES)
    return shade_plastic(x, y, holes=holes)


# ---------------------------------------------------------------------------
# 4. The mesh

RIM = 0.945                 # the outline the face's own mesh stops at; rings carry on from it
RIM_POINTS = 56
NEAREST = 0.36              # cm: no two vertices nearer than this (two pixels)


# Whose look is painted in textures, so whose triangles need only their shape.
IN_TEXTURES = ("plastic", "shadow_l", "shadow_r", "lips")


def on_outline(k, scale):
    """The point k steps round the outline, evenly by length."""
    even = resample(np.vstack([OUTLINE, OUTLINE[:1]]), 0.02)
    p = even[(np.asarray(k) * (len(even) - 1) / RIM_POINTS).astype(int)]
    return p * scale


def mesh_face():
    curves, regions = paint_outlines()
    rim = on_outline(np.arange(RIM_POINTS), RIM)
    holes = [regions[k] for k in regions if k.startswith("hole")]
    curves = curves + [np.vstack([rim, rim[:1]])]

    # The outlines' points, each once, and the edges between them that the
    # triangles must keep.
    points, index, keep = [], {}, []

    def add(p):
        key = (round(p[0], 5), round(p[1], 5))
        if key not in index:
            index[key] = len(points)
            points.append(np.array(p, float))
        return index[key]

    for c in curves:
        ids = [add(p) for p in c]
        keep += list(zip(ids[:-1], ids[1:]))

    # A loose start inside, away from the outlines.
    grid = np.array([(x + (1.2 if j % 2 else 0), y) for j, y in enumerate(np.arange(-10.0, 10.1, 2.3))
                     for x in np.arange(-7.2, 7.3, 2.4)])
    grid = grid[rho(grid[:, 0], grid[:, 1]) < RIM - 0.08]
    far = cKDTree(np.array(points)).query(grid)[0] > 1.3
    points += list(grid[far])

    names = [n for n in regions if not n.startswith("hole")]

    def triangulate():
        nonlocal keep
        while True:
            p = np.array(points)
            tri = Delaunay(p).simplices
            edges = set()
            for a, b, c in tri:
                edges |= {(min(a, b), max(a, b)), (min(b, c), max(b, c)), (min(a, c), max(a, c))}
            lost = [e for e in keep if (min(e), max(e)) not in edges]
            if not lost:
                break
            for a, b in lost:                   # cut a lost edge in half, and try again
                points.append((points[a] + points[b]) / 2)
                m = len(points) - 1
                keep.remove((a, b))
                keep += [(a, m), (m, b)]
        middle = p[tri].mean(1)
        area = np.abs(np.cross(np.c_[p[tri[:, 1]] - p[tri[:, 0]], np.zeros(len(tri))],
                               np.c_[p[tri[:, 2]] - p[tri[:, 0]], np.zeros(len(tri))])[:, 2]) / 2
        region = np.array(["plastic"] * len(tri), dtype=object)
        for n in names:
            region[inside(regions[n], middle)] = n
        drop = ~inside(rim, middle) | (area < 1e-6)
        for n in regions:
            if n.startswith("hole"):
                drop |= inside(regions[n], middle)
        return p, tri[~drop], region[~drop], area[~drop]

    samples = np.array([(1, 1, 1), (2, 2, 0.5), (2, 0.5, 2), (0.5, 2, 2), (3, 1, 1), (1, 3, 1), (1, 1, 3)], float)
    samples /= samples.sum(1, keepdims=True)
    spare = PAINT_VERTICES
    while True:
        p, tri, region, area = triangulate()
        # How wrong each triangle is, where it's worst: for paint, its corners'
        # colours blended across it against what should be there; for what's
        # painted in textures, how far off its shape it is.
        # Both so that 1 is a little too wrong.
        score = np.zeros(len(tri))
        worst = np.zeros((len(tri), 2))
        for n in set(region):
            of = np.nonzero(region == n)[0]
            corners = p[tri[of]]
            zc = sculpt(*corners.reshape(-1, 2).T).reshape(-1, 3)
            if n not in IN_TEXTURES:
                c = shade(n, *corners.reshape(-1, 2).T, holes)[0].reshape(-1, 3, 3)
            for w in samples:
                q = np.einsum("k,nkd->nd", w, corners)
                off = np.abs(sculpt(*q.T) - zc @ w) / PLASTIC_OFF
                if n not in IN_TEXTURES:
                    wrong = np.abs(shade(n, *q.T, holes)[0] - np.einsum("k,nkd->nd", w, c)).max(1)
                    off = np.maximum(wrong * np.sqrt(area[of]) / 0.02, off) if spare > 0 else off * 0
                better = off > score[of]
                score[of[better]] = off[better]
                worst[of[better]] = q[better]
        tree = cKDTree(p)
        new = []
        for k in np.argsort(-score):
            if score[k] < 1 or len(new) >= 30:
                break
            q = worst[k]
            if tree.query(q)[0] < NEAREST:
                q = p[tri[k]].mean(0)
                if tree.query(q)[0] < NEAREST:
                    continue
            if new and min(np.hypot(*(np.array(new) - q).T)) < 1.0:
                continue
            new.append(q)
            spare -= region[k] not in IN_TEXTURES
        if not new:
            break
        points += new

    # One set of vertices for the plastic, one for each patch of paint.
    out = {}
    for n in ["plastic"] + names:
        of = tri[region == n]
        used, idx = np.unique(of, return_inverse=True)
        xy = p[used]
        z = sculpt(xy[:, 0], xy[:, 1])
        c, a = shade(n, xy[:, 0], xy[:, 1], holes)
        out[n] = dict(p=np.column_stack([xy, z]), c=c, a=a, t=idx.reshape(-1, 3), n=normals(*xy.T), dye=rouge(*xy.T))
    return out, rim, holes


def finer(name, m, times):
    """A patch of the face, each triangle cut in four, `times` times over,
    every vertex back on its true shape: what the shadow is cast by."""
    p, t = m["p"][:, :2], m["t"]
    for _ in range(times):
        a, b, c = p[t[:, 0]], p[t[:, 1]], p[t[:, 2]]
        n = len(t)
        p = np.vstack([a, b, c, (a + b) / 2, (b + c) / 2, (c + a) / 2])
        i = [np.arange(n) + k * n for k in range(6)]
        t = np.vstack([np.column_stack(f) for f in ((i[0], i[3], i[5]), (i[3], i[1], i[4]), (i[5], i[4], i[2]),
                                                    (i[3], i[4], i[5]))])
    return dict(p=np.column_stack([p, sculpt(*p.T)]), t=t, n=normals(*p.T), dye=rouge(*p.T),
                c=shade(name, *p.T, None)[0])


# ---------------------------------------------------------------------------
# 5. What's painted in textures, about a texel to a pixel. The plastic's have
# their alpha: colour and alpha at 8 bits each, 32 texels square, all cut
# from one picture of the whole face, in line with its texels, so where two
# meet they agree and no seam shows. The eyeshadow's and the lips' are opaque,
# in 16 bits, one each.

TEXEL = 0.18                # cm
TILE = 32
SKIN_BOX = (-8.2, 11.2, 92, 125)    # its first texel's middle, and how many across and down


def picture_of_skin(holes):
    x0, y0, wide, tall = SKIN_BOX
    fine = (np.arange(4) + 0.5) / 4 - 0.5           # 4 by 4 looks at each texel
    c, a = np.zeros((tall * wide, 3)), np.zeros(tall * wide)
    i, j = (g.ravel() for g in np.meshgrid(np.arange(wide), np.arange(tall)))
    for dx in fine:
        for dy in fine:
            x, y = x0 + (i + dx) * TEXEL, y0 - (j + dy) * TEXEL
            cc, aa = reflect(shade_plastic(x, y, holes=holes), x, y)
            c += cc * aa[:, None] / 16
            a += aa / 16
    c /= np.maximum(a, 1e-6)[:, None]
    look = np.round(np.clip(np.column_stack([c, a]), 0, 1) * 255).astype(np.uint8)
    return look.reshape(tall, wide, 4)


def skin(m, holes):
    """The plastic in pieces, each with the texture that covers it: as few
    pieces as it takes, found by always taking the one that covers most."""
    picture = picture_of_skin(holes)
    x0, y0, wide, tall = SKIN_BOX
    at = np.column_stack([(m["p"][:, 0] - x0) / TEXEL, (y0 - m["p"][:, 1]) / TEXEL])
    low, high = at[m["t"]].min(1), at[m["t"]].max(1)
    assert (high - low).max() < TILE - 2, "a triangle too big for one texture"
    left = np.ones(len(low), bool)
    starts = np.clip(np.floor(low), 0, (wide - TILE, tall - TILE)).astype(int)
    pieces = []
    while left.any():
        best = None
        for ox in np.unique(starts[left, 0]):
            for oy in np.unique(starts[left, 1]):
                o = np.array([ox, oy])
                on = left & (low >= o).all(1) & (high <= o + TILE - 1).all(1)
                if best is None or on.sum() > best[1].sum():
                    best = o, on
        o, on = best
        left &= ~on
        used, t = np.unique(m["t"][on], return_inverse=True)
        pieces.append(dict(p=m["p"][used], c=np.ones((len(used), 3)), a=np.ones(len(used)), t=t.reshape(-1, 3),
                           uv=(at[used] - o + 0.5) / TILE,
                           image=Image.fromarray(picture[o[1]:o[1] + TILE, o[0]:o[0] + TILE].copy())))
    # Back to front, as glass is drawn: the nose last.
    return sorted((back_to_front(p) for p in pieces), key=lambda p: to_world(p["p"])[:, 2].mean())


def dither_555(image):
    """To the cart's five bits a channel, the error passed on (Floyd and
    Steinberg), so soft shading doesn't band."""
    a = np.pad(np.clip(image, 0, 1) * 31.0, ((0, 1), (1, 1), (0, 0)))
    h, w, _ = image.shape
    for y in range(h):
        for x in range(1, w + 1):
            new = np.clip(np.round(a[y, x]), 0, 31)
            e = a[y, x] - new
            a[y, x] = new
            a[y, x + 1] += e * 7 / 16
            a[y + 1, x - 1] += e * 3 / 16
            a[y + 1, x] += e * 5 / 16
            a[y + 1, x + 1] += e * 1 / 16
    return np.round(a[:h, 1:w + 1] / 31 * 255).astype(np.uint8)


def make_up(name, m):
    """A patch of paint, with the texture that covers it."""
    low, high = m["p"][:, :2].min(0), m["p"][:, :2].max(0)
    wide, tall = (next(k for k in (8, 16, 32, 64) if k - 1 >= e / TEXEL) for e in high - low)
    assert wide * tall <= 2048, f"{name}: too big for one texture"
    x0, y0 = (low[0] + high[0] - (wide - 1) * TEXEL) / 2, (low[1] + high[1] + (tall - 1) * TEXEL) / 2
    i, j = (g.ravel() for g in np.meshgrid(np.arange(wide), np.arange(tall)))
    look = shade(name, x0 + i * TEXEL, y0 - j * TEXEL, None)[0].reshape(tall, wide, 3)
    uv = np.column_stack([((m["p"][:, 0] - x0) / TEXEL + 0.5) / wide, ((y0 - m["p"][:, 1]) / TEXEL + 0.5) / tall])
    return dict(p=m["p"], c=np.ones_like(m["c"]), a=m["a"], t=m["t"], uv=uv, image=Image.fromarray(dither_555(look)))


def mesh_edge(rim):
    """From the face's outline round to the back: the side, and the flat lip
    the mask was cut out along."""
    rings = []
    for scale, z, back in ((RIM, None, 0), (0.982, None, 0), (1.0, 0.0, 0), (1.065, -0.25, 1)):
        xy = rim * scale / RIM
        zz = sculpt(xy[:, 0], xy[:, 1]) if z is None else np.full(len(xy), z)
        rings.append(np.column_stack([xy, zz]))
    p = np.vstack(rings)
    n = RIM_POINTS
    out = unit(rim)
    shades, facing = [], []
    for k, ring in enumerate(rings):
        x, y, z = ring.T
        if k == 0:
            c, a = shade_plastic(x, y, z)
        elif k == 1:
            c, a = shade_plastic(x, y, z, unit(np.column_stack([out * 0.93, np.full(n, 0.38)])))
            c, a = over((c, a), WARM, np.full(n, 0.20))     # its outline when it's turned away: keep it light
        elif k == 2:
            c, a = shade_plastic(x, y, z, unit(np.column_stack([out * 0.98, np.full(n, 0.2)])))
            c, a = over((c, a), WARM, np.full(n, 0.38))     # turning into the lip: no dark line between
        else:
            c, a = shade_plastic(x, y, z, unit(np.column_stack([out * 0.25, np.full(n, 0.97)])))
            c, a = over((c, a), WARM, np.full(n, 0.50))
        shades.append((c, a))
        facing.append(normals(x, y) if k == 0 else unit(np.column_stack([out * (0, 0.93, 0.98, 0.6)[k], np.full(n, 0.35)])))
    t = []
    for r in range(len(rings) - 1):
        for k in range(n):
            a, b = r * n + k, r * n + (k + 1) % n
            t += [(a, a + n, b), (b, a + n, b + n)]
    return dict(p=p, c=np.vstack([s[0] for s in shades]), a=np.concatenate([s[1] for s in shades]), t=np.array(t),
                n=np.vstack(facing), dye=rouge(*p[:, :2].T))


# ---------------------------------------------------------------------------
# 6. The string, across the face as in the still: from a knot at one temple,
# under the nose, round in a loop and back to the other.

STRING = [(-8.0, 1.0, 0.7), (-8.55, 1.75, 0.9), (-8.0, 2.35, 1.0), (-7.0, 1.75, 1.0), (-5.5, 0.35, 0.7), (-3.4, -1.25, 0.6),
          (-1.75, -2.05, 0.8), (-0.05, -3.0, 1.5), (1.6, -4.25, 1.2), (3.5, -5.6, 1.4), (5.3, -6.7, 2.2), (7.2, -7.3, 3.4),
          (8.9, -6.9, 4.2), (10.0, -5.3, 4.2), (10.1, -3.2, 3.2), (9.2, -1.0, 1.8), (8.05, 0.35, 0.8)]
STRING_WIDTH = 0.36
STRING_CLEAR = 0.45         # never nearer the face than this, anywhere across it


def mesh_string():
    pts = []
    for x, y, clear in STRING:
        r = float(rho(x, y))
        z = float(sculpt(x, y)) if r < 1 else 0.0
        pts.append((x, y, z + clear))
    curve = resample(spline(pts, 16), 0.95)
    # Held off the face: at each point, as far forward as the highest of the
    # face under it and half-way to its neighbours needs, then eased.
    n = len(curve)
    need = np.zeros(n)
    for k in range(n):
        a, b = curve[max(k - 1, 0)], curve[min(k + 1, n - 1)]
        for t in np.linspace(-1, 1, 9):
            q = curve[k] + (b - curve[k]) * max(t, 0) + (a - curve[k]) * max(-t, 0)
            for w in np.linspace(-1, 1, 5):
                x, y = q[0] + w * 0.75 * STRING_WIDTH, q[1] + w * 0.75 * STRING_WIDTH
                if rho(x, y) < 0.99:
                    need[k] = max(need[k], float(sculpt(x, y)) + STRING_CLEAR - q[2])
    eased = np.convolve(np.pad(need, 2, mode="edge"), (0.1, 0.2, 0.4, 0.2, 0.1), "valid")
    curve[:, 2] += np.maximum(need, eased)
    along = unit(np.gradient(curve, axis=0))
    toward = np.array(CAMERA) @ REST
    view = unit(toward - curve)
    side = unit(np.cross(along, view))
    p = np.vstack([curve - side * STRING_WIDTH / 2, curve + side * STRING_WIDTH / 2])
    # Lit from above and the left; the lower side in shade.
    up = side @ REST.T @ unit((-0.4, 0.9, 0.2))
    lit = 0.5 + 0.5 * np.r_[-up, up]
    c = rgb("b9a78e") * (1 - lit)[:, None] + rgb("fffaf0") * lit[:, None]
    t = []
    for k in range(n - 1):
        t += [(k, k + n, k + 1), (k + 1, k + n, k + n + 1)]
    return dict(p=p, c=c, a=np.ones(2 * n), t=np.array(t))


# The gleam on the lower lip: a four-pointed star that turns edge-on and back
# as the mask swings, so it flashes as the mask passes through its rest.
GLEAM_AT = (-0.95, -6.95)
GLEAM_ARMS = (1.55, 1.25)   # up and down, side to side
GLEAM_WAIST = 0.26
GLEAM_SWING = 270.0         # degrees: three flashes a pass, edge-on at the ends


def mesh_gleam():
    up, across = GLEAM_ARMS
    p = [(0, 0, 0)]
    for k in range(8):
        a = math.radians(45 * k)
        r = GLEAM_WAIST if k % 2 else (across if k % 4 == 0 else up)
        p.append((r * math.cos(a), r * math.sin(a), 0))
    a = np.array([1.0] + [0.55 if k % 2 else 0.0 for k in range(8)])
    return dict(p=np.array(p), c=np.tile(rgb("fffdf4"), (9, 1)), a=a, t=np.array([(0, k + 1, (k + 1) % 8 + 1) for k in range(8)]))


# ---------------------------------------------------------------------------
# The shadow: the light, shone through the finished mask onto the wall

SHADOW_BOX = (-3.5, -20.0, 30.5, 14.5)      # x0, y0, x1, y1 on the shadow's sheet, cm
CAUSTIC = 0.6


def cast(meshes, scale=8):
    """How much light, of each colour, reaches the sheet behind the mask:
    a picture over SHADOW_BOX, `scale` pixels to the centimetre."""
    x0, y0, x1, y1 = SHADOW_BOX
    w, h = int((x1 - x0) * scale), int((y1 - y0) * scale)
    through = np.ones((h, w, 3))
    lamp = np.array(LIGHT)
    for name, m in meshes:
        world = to_world(m["p"])
        t = (SHADOW_Z - lamp[2]) / (world[:, 2] - lamp[2])
        hit = lamp + (world - lamp) * t[:, None]
        px = np.column_stack([(hit[:, 0] - x0) * scale, (y1 - hit[:, 1]) * scale])
        if name == "plastic":
            # Clear, but for its haze, the rouge, and where it's edge-on to the
            # light, which it sends elsewhere.
            facing = np.abs(np.sum(m["n"] @ REST.T * unit(lamp - world), -1))
            tint = (1 - 0.52 * (1 - facing) ** 1.7)[:, None] * 0.93
            tint = tint * (1 - m["dye"][:, None] * (1 - PINK_DEEP))
        else:
            tint = np.clip(m["c"], 0.02, 1) ** 0.75 * (0.95, 0.95, 1.15)
        for a, b, c in m["t"]:
            tri = px[[a, b, c]]
            lo = np.maximum(np.floor(tri.min(0)).astype(int), 0)
            hi = np.minimum(np.ceil(tri.max(0)).astype(int), (w - 1, h - 1))
            if (lo > hi).any():
                continue
            gx, gy = np.meshgrid(np.arange(lo[0], hi[0] + 1) + 0.5, np.arange(lo[1], hi[1] + 1) + 0.5)
            (ax, ay), (bx, by), (cx, cy) = tri
            det = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
            if abs(det) < 1e-9:
                continue
            l0 = ((by - cy) * (gx - cx) + (cx - bx) * (gy - cy)) / det
            l1 = ((cy - ay) * (gx - cx) + (ax - cx) * (gy - cy)) / det
            l2 = 1 - l0 - l1
            on = (l0 >= 0) & (l1 >= 0) & (l2 >= 0)
            if on.any():
                rows, cols = gy[on].astype(int), gx[on].astype(int)
                value = l0[on][:, None] * tint[a] + l1[on][:, None] * tint[b] + l2[on][:, None] * tint[c]
                through[rows, cols] = np.minimum(through[rows, cols], value)
    # The lamp's size blurs it.
    gap = 6.0 - SHADOW_Z
    blur = LAMP_SIZE * gap / (LIGHT[2] - 6.0) / 2.5
    soft = np.stack([gaussian_filter(through[:, :, k], blur * scale, mode="nearest") for k in range(3)], -1)
    # What the edges send elsewhere lands beside them: a brighter line along
    # each dark one, as clear plastic's shadows have.
    wide = gaussian_filter(soft.min(-1), 1.0 * scale, mode="nearest")
    return soft + (CAUSTIC * np.clip(soft.min(-1) - wide, 0, None))[:, :, None]


SHADOW_DEPTH = 0.72         # how dark: the rest is light from the room
SHADOW_TILES = (4, 4)       # across, down: 32 texels square, colour and alpha


def shadow_sheet(meshes):
    """The shadow, a sheet of glass just off the wall. Each texel takes away
    as much of the wall as its darkest colour needs, and puts back what of the
    other colours gets through; where nothing is in the way it's clear."""
    x0, y0, x1, y1 = SHADOW_BOX
    light = cast(meshes)
    light = 1 - SHADOW_DEPTH * (1 - light)
    nx, ny = SHADOW_TILES
    n = TILE - 1                                    # neighbours share the texels along their edge
    wide, tall = nx * n + 1, ny * n + 1
    h, w, _ = light.shape
    cols = np.clip(np.round(np.linspace(0, w - 1, wide)).astype(int), 0, w - 1)
    rows = np.clip(np.round(np.linspace(0, h - 1, tall)).astype(int), 0, h - 1)
    light = gaussian_filter(light, (h / tall / 2.5, w / wide / 2.5, 0))[rows][:, cols]
    u, v = np.meshgrid(np.linspace(0, 1, wide), np.linspace(0, 1, tall))
    k = (WALL_Z - CAMERA[2]) / (SHADOW_Z - CAMERA[2])       # the wall behind it, as the camera sees it
    x, y = x0 + u.ravel() * (x1 - x0), y1 - v.ravel() * (y1 - y0)
    wall = wall_colour(CAMERA[0] + (x - CAMERA[0]) * k, CAMERA[1] + (y - CAMERA[1]) * k).reshape(tall, wide, 3)
    a = np.maximum(1 - light.min(-1), 3 * (light.max(-1) - 1))
    a = np.where(a < 1.5 / 255, 0, np.clip(a, 0, 1))
    c = np.where(a[:, :, None] > 0, wall * (light - 1 + a[:, :, None]) / np.maximum(a, 1e-3)[:, :, None], wall)
    border = np.minimum(np.minimum(u, 1 - u) * (wide - 1), np.minimum(v, 1 - v) * (tall - 1))
    a = a * np.clip(border / 3, 0, 1)
    picture = np.round(np.clip(np.dstack([c, a]), 0, 1) * 255).astype(np.uint8)
    out = []
    for ty in range(ny):
        for tx in range(nx):
            part = picture[ty * n:ty * n + TILE, tx * n:tx * n + TILE]
            if part[:, :, 3].max() < 3:
                continue                            # nothing on it
            gx, gy = np.array([0, 1, 0, 1]), np.array([0, 0, 1, 1])
            out.append(dict(p=np.column_stack([x0 + (tx + gx) / nx * (x1 - x0), y1 - (ty + gy) / ny * (y1 - y0),
                                               np.full(4, SHADOW_Z)]),
                            c=np.ones((4, 3)), a=np.ones(4), t=np.array([(0, 2, 1), (1, 2, 3)]),
                            uv=np.column_stack([(0.5 + gx * n) / TILE, (0.5 + gy * n) / TILE]),
                            image=Image.fromarray(part.copy())))
    return out


# ---------------------------------------------------------------------------
# 7. The wall: a pale bathroom green in the lamp's pool, dusk beyond it. It
# reaches well past the frame, so the scene can be framed again. One grey
# texture holds its light, blending from the dusk to its vertices' colours,
# which change a little across it: what's left once light and dusk are taken
# out is so even that a few vertices carry it.

POOL = (8.5, 4.5)
DUSK = rgb("1e1f2c")
WALL_BOX = (-49.4, -44.7, 60.6, 49.3)
WALL_CELLS = 6


def wall_colour(x, y):
    d = np.hypot((x - POOL[0]) / 38.0, (y - POOL[1]) / 29.0)
    e = np.clip(np.hypot((x - POOL[0]) / 50.0, (y - POOL[1]) / 36.0), 0, 1)[:, None]
    return (0.30 + 0.70 * np.exp(-(d ** 2.2)))[:, None] * (rgb("d2d8a2") * (1 - e) + rgb("66688f") * e)


def mesh_wall():
    x0, y0, x1, y1 = WALL_BOX
    n = WALL_CELLS
    u, v = (g.ravel() for g in np.meshgrid(np.arange(n + 1) / n, np.arange(n + 1) / n))
    t = []
    for j in range(n):
        for i in range(n):
            a = j * (n + 1) + i
            b = a + n + 1
            t += [(a, b, a + 1), (a + 1, b, b + 1)] if (i < n / 2) == (j < n / 2) else [(a, b, b + 1), (a, b + 1, a + 1)]
    t = np.array(t)
    # Which vertices each texel's colour is blended from, and how much of each.
    s, q = (g.ravel() * n for g in np.meshgrid(np.linspace(0, 1, 64), np.linspace(0, 1, 64)))
    blend = np.zeros((64 * 64, (n + 1) ** 2))
    for a, b, c in t:
        (ax, ay), (bx, by), (cx, cy) = ((u[k] * n, v[k] * n) for k in (a, b, c))
        det = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
        l0 = ((by - cy) * (s - cx) + (cx - bx) * (q - cy)) / det
        l1 = ((cy - ay) * (s - cx) + (ax - cx) * (q - cy)) / det
        on = (l0 >= -1e-9) & (l1 >= -1e-9) & (l0 + l1 <= 1 + 1e-9)
        blend[on] = 0
        blend[on, a], blend[on, b], blend[on, c] = l0[on], l1[on], 1 - l0[on] - l1[on]
    # The light and the vertices' colours, each fitted to the other in turn.
    want = wall_colour(x0 + s / n * (x1 - x0), y1 - q / n * (y1 - y0)) - DUSK
    colour = np.tile(rgb("d2d8a2") - DUSK, ((n + 1) ** 2, 1))
    steady = 0.15 * np.eye((n + 1) ** 2)
    for _ in range(40):
        given = blend @ colour
        light = np.clip((want * given).sum(1) / (given * given).sum(1), 0, 1)
        lit = blend * light[:, None]
        colour = np.clip(np.linalg.solve(lit.T @ lit + steady, lit.T @ want + steady @ colour), 0.02, 1 - DUSK)
    grey = np.round(light * 255).astype(np.uint8)
    off = np.abs(grey[:, None] / 255 * (blend @ colour) - want).max() * 255
    print(f"  the wall is within {off:.1f} of 255 of its colours everywhere")
    return dict(p=np.column_stack([x0 + u * (x1 - x0), y1 - v * (y1 - y0), np.full(len(u), WALL_Z)]),
                c=colour + DUSK, a=np.ones(len(u)), t=t,
                uv=np.column_stack([(0.5 + u * 63) / 64, (0.5 + v * 63) / 64]), image=Image.fromarray(grey.reshape(64, 64)),
                shade_colour="".join(f"{int(round(v * 255)):02x}" for v in DUSK))


# ---------------------------------------------------------------------------
# Writing the .glb

CM = 0.01


def linear(c):
    c = np.clip(c, 0, 1)
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


class Glb:
    def __init__(self):
        self.binary = b""
        self.j = {"asset": {"version": "2.0", "generator": "make_mask.py"}, "scene": 0, "scenes": [{"nodes": []}],
                  "nodes": [], "meshes": [], "materials": [], "accessors": [], "bufferViews": [], "buffers": [],
                  "cameras": [], "extensionsUsed": ["KHR_materials_unlit"]}

    def view(self, data, target=None):
        self.binary += b"\0" * (-len(self.binary) % 4)
        v = {"buffer": 0, "byteOffset": len(self.binary), "byteLength": len(data)}
        if target:
            v["target"] = target
        self.binary += data
        self.j["bufferViews"].append(v)
        return len(self.j["bufferViews"]) - 1

    def accessor(self, array, kind):
        array = np.asarray(array)
        whole = array.dtype.kind in "iu"
        array = array.astype("<u2" if whole else "<f4")
        a = {"bufferView": self.view(array.tobytes(), 34963 if whole else 34962), "count": len(array),
             "componentType": 5123 if whole else 5126, "type": kind}
        if kind == "VEC3":
            a["min"], a["max"] = array.min(0).tolist(), array.max(0).tolist()
        self.j["accessors"].append(a)
        return len(self.j["accessors"]) - 1

    def material(self, name, glass=False, image=None, shade_colour=None):
        pbr = {"baseColorFactor": [1.0, 1.0, 1.0, 0.996 if glass else 1.0], "metallicFactor": 0.0, "roughnessFactor": 1.0}
        if image is not None:
            f = io.BytesIO()
            image.save(f, "PNG")
            for key in ("images", "textures", "samplers"):
                self.j.setdefault(key, [])
            if not self.j["samplers"]:
                self.j["samplers"].append({"magFilter": 9729, "minFilter": 9729, "wrapS": 33071, "wrapT": 33071})
            self.j["images"].append({"bufferView": self.view(f.getvalue()), "mimeType": "image/png", "name": name})
            self.j["textures"].append({"source": len(self.j["images"]) - 1, "sampler": 0})
            pbr["baseColorTexture"] = {"index": len(self.j["textures"]) - 1}
        m = {"name": name, "pbrMetallicRoughness": pbr, "doubleSided": True, "extensions": {"KHR_materials_unlit": {}}}
        if glass:
            m["alphaMode"] = "BLEND"
        if shade_colour:
            m["extras"] = {"shade_colour": shade_colour}
        self.j["materials"].append(m)
        return len(self.j["materials"]) - 1

    def mesh(self, name, m, glass=False):
        attributes = {"POSITION": self.accessor(m["p"] * CM, "VEC3"),
                      "COLOR_0": self.accessor(np.column_stack([linear(m["c"]), m["a"]]), "VEC4")}
        if "uv" in m:
            attributes["TEXCOORD_0"] = self.accessor(m["uv"], "VEC2")
        self.j["meshes"].append({"name": name, "primitives": [{
            "attributes": attributes, "indices": self.accessor(np.asarray(m["t"], np.uint32).ravel(), "SCALAR"),
            "material": self.material(name, glass, m.get("image"), m.get("shade_colour")), "mode": 4}]})
        return len(self.j["meshes"]) - 1

    def node(self, parent=None, matrix=None, **fields):
        n = dict(fields)
        if matrix is not None:
            n["matrix"] = np.asarray(matrix, float).T.ravel().tolist()
        self.j["nodes"].append(n)
        k = len(self.j["nodes"]) - 1
        if parent is None:
            self.j["scenes"][0]["nodes"].append(k)
        else:
            self.j["nodes"][parent].setdefault("children", []).append(k)
        return k

    def write(self, path):
        self.binary += b"\0" * (-len(self.binary) % 4)
        self.j["buffers"] = [{"byteLength": len(self.binary)}]
        text = json.dumps(self.j, separators=(",", ":")).encode()
        text += b" " * (-len(text) % 4)
        with open(path, "wb") as f:
            f.write(struct.pack("<III", 0x46546C67, 2, 12 + 8 + len(text) + 8 + len(self.binary)))
            f.write(struct.pack("<II", len(text), 0x4E4F534A) + text)
            f.write(struct.pack("<II", len(self.binary), 0x004E4942) + self.binary)


def rigid(rotation, translation):
    m = np.eye(4)
    m[:3, :3] = rotation
    m[:3, 3] = np.asarray(translation) * CM
    return m


def axes_from_x(axis):
    """A turn that takes the x axis to `axis`."""
    x = unit(axis)
    y = unit(np.array([0, 1, 0]) - x[1] * x) if abs(x[1]) < 0.9 else np.array([0, 0, 1.0])
    return np.column_stack([x, y, np.cross(x, y)])


def join(parts):
    keys = [k for k in ("p", "c", "a", "n", "dye") if all(k in m for m in parts)]
    out = {k: [] for k in keys + ["t"]}
    base = 0
    for m in parts:
        for k in keys:
            out[k].append(m[k])
        out["t"].append(np.asarray(m["t"]) + base)
        base += len(m["p"])
    return {k: np.concatenate(v) for k, v in out.items()}


def back_to_front(m):
    """The triangles in the order they're drawn: glass writes no depth, so
    what's nearer the camera (the nose) comes last."""
    z = to_world(m["p"])[m["t"]][:, :, 2].mean(1)
    m["t"] = m["t"][np.argsort(z, kind="stable")]
    return m


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else "mask.glb"
    face, rim, holes = mesh_face()
    edge = back_to_front(mesh_edge(rim))
    string = mesh_string()
    lines = join([m for n, m in face.items() if n not in IN_TEXTURES])          # the liner and the brows
    paint = {n: make_up(n, face[n]) for n in IN_TEXTURES if n != "plastic"}
    pieces = skin(face["plastic"], holes)
    tiles = shadow_sheet([("plastic", edge), ("string", string)]
                         + [("plastic" if n == "plastic" else "paint", finer(n, m, 2)) for n, m in face.items()])
    wall = mesh_wall()
    gleam = mesh_gleam()

    g = Glb()
    g.node(name="wall", mesh=g.mesh("wall", wall), extras={"background": True})

    # The shadow turns with the mask, about the line of sight.
    lamp, mouth, axis = np.array(LIGHT), np.array(MOUTH), unit(SWING_AXIS)
    centre = lamp + (mouth - lamp) * (SHADOW_Z - lamp[2]) / (mouth[2] - lamp[2])
    square = axes_from_x((0, 0, 1))
    shadow = g.node(name="shadow", matrix=rigid(square, centre), extras={"behaviors": [
        {"kind": "swing", "degrees": SWING_DEGREES * float(axis[2]), "seconds": SWING_SECONDS}]})
    for k, m in enumerate(tiles):
        g.node(shadow, name=f"shadow-{k + 1}", mesh=g.mesh(f"shadow-{k + 1}", m, glass=True),
               matrix=rigid(square.T, -square.T @ centre))

    # The mask, its origin at the neck: x is the axis it swings about (mostly
    # the line of sight), y upright through the neck, z across to the left.
    turned = axes_from_x(axis)
    neck = mouth - NECK * axis
    whole = rigid(turned, neck)
    mask = g.node(name="mask", matrix=whole, extras={"behaviors": [{"kind": "swing", "degrees": SWING_DEGREES, "seconds": SWING_SECONDS}]})
    own = np.linalg.inv(whole) @ rigid(REST, mouth - REST @ mouth)      # the mask's own axes, under it
    painted = g.node(mask, name="paint", matrix=own)
    g.node(painted, name="liner-brows", mesh=g.mesh("liner-brows", lines))
    for n, title in (("shadow_l", "eyeshadow-left"), ("shadow_r", "eyeshadow-right"), ("lips", "lips")):
        g.node(painted, name=title, mesh=g.mesh(title, paint[n]))

    # The string, its origin midway between its two ends, x along the line
    # between them: what it would hang from, if it's ever to sway.
    n = len(string["p"]) // 2
    ends = string["p"][[0, n]].mean(0), string["p"][[n - 1, 2 * n - 1]].mean(0)
    hangs = axes_from_x(ends[1] - ends[0])
    middle = (ends[0] + ends[1]) / 2
    g.node(mask, name="string", mesh=g.mesh("string", dict(string, p=(string["p"] - middle) @ hangs)),
           matrix=own @ rigid(hangs, middle))

    plastic = g.node(mask, name="plastic", matrix=own)
    g.node(plastic, name="rim", mesh=g.mesh("rim", edge, glass=True))
    for k, m in enumerate(pieces):
        g.node(plastic, name=f"plastic-{k + 1}", mesh=g.mesh(f"plastic-{k + 1}", m, glass=True))

    # The gleam is the mask's, and has a swing of its own.
    at = to_world((*GLEAM_AT, float(sculpt(*GLEAM_AT))))
    at = at + 1.6 * unit(np.array(CAMERA) - at)       # just clear of the lip as it turns
    g.node(mask, name="gleam", mesh=g.mesh("gleam", gleam, glass=True),
           matrix=np.linalg.inv(whole) @ rigid(turn((0, 0, 1), TILT_REST / 2), at),
           extras={"behaviors": [{"kind": "swing", "degrees": GLEAM_SWING, "seconds": SWING_SECONDS}]})

    g.j["cameras"].append({"type": "perspective", "perspective": {
        "yfov": math.radians(YFOV), "aspectRatio": 4 / 3, "znear": 0.05, "zfar": 3.0}})
    g.node(name="camera", camera=0, matrix=rigid(np.eye(3), CAMERA))
    g.node(name="focus", matrix=rigid(np.eye(3), (0, 0, 2.0)))
    g.j["scenes"][0]["extras"] = {"background": "1e1f2c"}
    g.write(out)
    for name, m in (("wall", wall), ("shadow", join(tiles)), ("paint", join([lines, *paint.values()])), ("string", string), ("rim", edge),
                    ("plastic", join(pieces)), ("gleam", gleam)):
        print(f"  {name:8} {len(m['t']):5} triangles {len(m['p']):5} vertices")
    print("  textures: wall 1 (64x64 grey), shadow", len(tiles), "and plastic", len(pieces), "(32x32, colour and alpha), paint",
          ", ".join("%dx%d" % m["image"].size for m in paint.values()), "(colour)")


if __name__ == "__main__":
    main()
