#!/usr/bin/env python3
"""The gallery: Alex's rainbow umbrella, and the room round it, for the title
screen.

    python3 gallery.py [gallery.glb] [--quick]

writes the scene as one .glb, in about five minutes on two cores. It reads the
umbrella's canopy from umbrella.glb, beside this script, and needs numpy, numba
and triangle:

    pip install numpy numba triangle

How it goes, in the order of this file:

  1. The room: walls, openings, plinth, camera, and where the sun is.
  2. The drop cloth: its folds, traced from the Vine's frames, as heights.
  3. The light: a path tracer that follows the sun and the sky through the
     openings and between the walls.
  4. The surfaces: each wall and the floor cut into triangles, with an edge
     wherever something needs one, sharing vertices wherever they meet.
  5. The bake: how light each place is, by lamp, and what the screen shows.
  6. The parts: the light over each surface becomes a grey texture, its tint
     the vertices'. Sunlight on the walls is cut into them, as triangles.
  7. The .glb, with the umbrella in it, turning, lit as it turns.

--quick bakes with fewer rays, noisier, for trying things out: under two
minutes, most of it numba compiling.
"""

import json
import math
import struct
import sys
import time
import zlib
from pathlib import Path

import numpy as np
import triangle as triangle_lib
from numba import njit, prange

# ---------------------------------------------------------------------------
# 1. The room. Metres, +Y up; the umbrella hangs over the origin and the
# camera looks towards -Z. Two rooms, really: the one we're in, with the cloth
# on its floor, and a wider hall behind it, past a low partition.

LEFT, RIGHT = -3.2, 2.6             # the near room's side walls
PARTITION_FRONT, PARTITION_BACK = -3.1, -3.3
PARTITION_END = -2.05               # it runs from the left wall to here
PARTITION_TOP = 2.45
RIGHT_WALL_END = -4.2               # where the right wall stops, and the hall opens
FAR = -7.5                          # the hall's far wall
NEAR = 4.6                          # the wall behind the camera
HALL_SIDE = 6.0                     # the hall runs this far to each side, out of sight
HALL_FRONT_RIGHT = -1.9             # and this far forward, beyond the right wall
CEILING = 6.6                       # out of sight too
WALL = 0.35                         # how thick a wall is

# The umbrella: its canopy, an object made elsewhere and used just as it is,
# turning without stopping. It faces the camera, which drifts round it.
UMBRELLA_FILE = Path(__file__).resolve().parent / "umbrella.glb"
UMBRELLA_Y = 1.27
UMBRELLA_SIZE = 1.1                 # the canopy is one unit across
UMBRELLA_SPIN_SECONDS = 2.0
# It's lit as it turns, not baked: each colour times the ambient, plus the
# light's as much as it faces it. The light's direction is the way to it.
UMBRELLA_LIGHT = {"light_direction": [0.4, 1.0, 0.7], "light_colour": "5e5e5e", "ambient": "cccccc"}

CAMERA = (0.34, 1.5, 2.42)
CAMERA_YAW, CAMERA_PITCH = 8.0, 2.2         # degrees: to the left, and down
CAMERA_YFOV = 50.0
SCREEN_W, SCREEN_H = 320, 240

PLINTH_X, PLINTH_Z = -0.045, -0.42
PLINTH_HALF_W, PLINTH_HALF_D = 0.42, 0.27
PLINTH_TOP = 0.84
PLINTH_TURN = -6.0                  # degrees: so its lit side shows

# The sun: the way to it. From the right, behind the camera, and high, as the
# umbrella's own light is.
SUN = np.array((0.45, 0.90, 0.65)) / np.linalg.norm((0.45, 0.90, 0.65))
SUN_LIGHT = (8.6, 7.6, 6.0)
# And the sky, through each set of openings: the near skylight, the far one,
# the windows, and the hall's ceiling lights.
SKY_LIGHTS = np.array([(1.9, 2.75, 3.9), (1.9, 2.75, 3.9), (1.45, 1.9, 2.5), (2.25, 3.2, 4.6)])
LAMPS = len(SKY_LIGHTS)


def panes(x0, x1, z0, z1, across, along, bar):
    """A skylight's panes, (x0, x1, z0, z1) each, with bars between them."""
    wide = (x1 - x0 - bar * (across - 1)) / across
    deep = (z1 - z0 - bar * (along - 1)) / along
    xs = [x0 + i * (wide + bar) for i in range(across)]
    zs = [z0 + j * (deep + bar) for j in range(along)]
    return [(x, x + wide, z, z + deep) for z in zs for x in xs]


# The skylights the sun comes through: one falls on the left wall and the
# partition, the other on the far wall.
NEAR_LIGHT = panes(-1.20, 0.45, 0.00, 1.30, 3, 2, 0.12)
FAR_LIGHT = panes(3.85, 5.45, -4.75, -3.50, 3, 1, 0.14)
SKYLIGHTS = NEAR_LIGHT + FAR_LIGHT
# Windows in the right wall, out of sight beside the camera: z0, z1, y0, y1.
# Their sun falls across the cloth.
WINDOWS = [(-1.05, 0.15, 0.9, 5.2), (0.40, 1.60, 0.9, 5.2)]
# Frosted ceiling lights in the hall: x0, x1, z0, z1.
LAYLIGHTS = [(0.6, 5.0, -6.7, -5.1)]

WHITE = (0.79, 0.79, 0.79)
PLINTH_WHITE = (0.78, 0.78, 0.78)
CLOTH = (0.84, 0.80, 0.755)
WOOD = (0.40, 0.37, 0.32)
UMBRELLA_MEAN = (0.32, 0.20, 0.16)          # its panels' colours, averaged as it spins

# How the bake is shown, to taste.
EXPOSURE = 1.7
WHITE_POINT = 7.0
CONTRAST, CONTRAST_PIVOT = 2.1, 0.8         # darker below the pivot, lighter above
COLOUR = 0.9                                # how much of the light's colour shows: 1 is all of it
SUN_SHOWN = 0.6                             # sunlit places held back, so white things keep their shape
CORNER_DARK, CORNER_REACH = 0.45, 0.11      # extra dark where walls and floor meet, and how wide, in metres
WALL_SOFTNESS = 1.6                         # texels of blur over the walls' bounced light
CLOTH_LIGHT, CLOTH_SUN = 1.28, 0.7          # the cloth in shade lifted, to stay a white sheet; in sun, held back
FOLD_LIGHT = np.array((-0.25, 0.72, -0.65))     # the way to the light behind that shades the folds
FOLD_CONTRAST = 0.9
HEM_WIDTH, HEM_LIGHT = 0.22, 0.38           # the cloth's front edge: less of the folds' shading, and lighter
# The floor's tints, sRGB, times how light each place is. (The cloth's only
# says how light it is: its colours are the two below.)
FLOOR_TINTS = {"cloth": (1.0, 0.978, 0.935), "boards": (1.0, 0.955, 0.87), "hall": (1.0, 0.97, 0.91)}
PINK_TINT = (1.0, 0.15, 0.52)
# The cloth's two colours, sRGB: its darkest shade, cool like the hall, and
# full sun, warm like the walls'. Its textures blend from one to the other.
CLOTH_SHADE_COLOUR, CLOTH_SUN_COLOUR = (0.36, 0.385, 0.43), (1.0, 0.97, 0.905)


def camera_axes():
    yaw, pitch = math.radians(CAMERA_YAW), math.radians(CAMERA_PITCH)
    forward = np.array((-math.sin(yaw) * math.cos(pitch), -math.sin(pitch), -math.cos(yaw) * math.cos(pitch)))
    right = np.array((math.cos(yaw), 0.0, -math.sin(yaw)))
    return right, np.cross(right, forward), forward


def floor_under(px, py):
    """The point on the floor, (x, z), that a pixel of the screen looks at."""
    right, up, forward = camera_axes()
    k = math.tan(math.radians(CAMERA_YFOV) / 2)
    ray = (right * (px / SCREEN_W * 2 - 1) * k * SCREEN_W / SCREEN_H + up * (1 - py / SCREEN_H * 2) * k + forward)
    t = -CAMERA[1] / ray[1]
    return CAMERA[0] + t * ray[0], CAMERA[2] + t * ray[2]


def plinth_corner(sx, sz):
    """A corner of the plinth's footprint: sx, sz are -1 or 1, front is sz = 1."""
    c, s = math.cos(math.radians(PLINTH_TURN)), math.sin(math.radians(PLINTH_TURN))
    lx, lz = sx * PLINTH_HALF_W, sz * PLINTH_HALF_D
    return PLINTH_X + lx * c + lz * s, PLINTH_Z - lx * s + lz * c


PLINTH_FOOT = [plinth_corner(-1, 1), plinth_corner(1, 1), plinth_corner(1, -1), plinth_corner(-1, -1)]


# ---------------------------------------------------------------------------
# 2. The drop cloth. Its folds are traced over the Vine's frame at 2.0 s, in
# that picture's own pixels (480 by 480), then laid on our floor by where
# they'd be on our screen.

def from_vine_left(x, y):
    """The cloth left of the plinth: from the frame's pixels to our floor."""
    return floor_under(x * 0.78, 181 + (y - 362) * 0.5)


def from_vine_right(x, y):
    """And right of it, where our room is wider than the Vine's was."""
    return floor_under(200 + (x - 360) * 1.36, 180 + (y - 366) * 0.52)


def on_our_floor(x, z):
    """For what isn't traced: already where it goes."""
    return x, z


# Each fold: where its crest runs, (x, y, height in cm) along it, then how
# wide it is, in cm, on its near side and its far side. A negative height is a
# crease. "big" folds are in the mesh too, not only in its shading.
FOLDS_LEFT = [
    ("big", 9, 20, [(22, 398, 0), (50, 394.5, 3.5), (80, 392, 6.5), (112, 390.5, 7), (140, 392, 6.5), (166, 394, 5)]),
    ("big", 8, 13, [(24, 400, 0), (55, 401, 3.0), (90, 402, 5.5), (125, 405, 6.5), (145, 405.5, 6), (166, 406, 5.5)]),
    ("big", 11, 17, [(64, 409, 0), (95, 411, 2.5), (128, 416, 4.5), (147, 424, 3.5), (166, 430, 2)]),
    ("small", 9, 14, [(70, 440, 0), (95, 436, 2), (120, 433, 2.6), (150, 430.5, 2.2), (166, 429, 2)]),
    ("small", 7, 10, [(88, 443, 0), (110, 441.5, 1.8), (150, 440, 2.2), (166, 439, 2)]),
    ("small", 12, 16, [(45, 387, 0), (75, 385, 2.4), (100, 383, 2.8), (125, 387, 1)]),
    ("small", 9, 9, [(104, 390, 1), (112, 381, 3.4), (124, 375, 3.6), (134, 370, 2)]),
    ("small", 8, 8, [(122, 389, 1), (133, 384, 3), (143, 377, 2.4), (148, 372, 1)]),
    # The hem, rolled up along the edge over the boards, and the creases in it.
    ("big", 10, 14, [(3, 409.5, 1.0), (18, 411, 1.8), (33, 412.5, 2.5), (47, 419, 3.2), (56, 435, 3.4), (72, 450, 3.4),
                     (92, 464, 3.2), (114, 480, 3), (127, 491, 3)]),
    ("small", 6, 6, [(43, 414, 0), (46.5, 424, -3.0), (48, 436, -1)]),
    ("small", 5, 5, [(49, 420, 0), (55, 432, -2.4), (61, 446, 0)]),
    ("big", 9, 12, [(70, 440, 0), (84, 449, 3.5), (97, 460, 4.5), (112, 472, 4), (126, 486, 3)]),
    # Round the scrap of pink.
    ("small", 7, 8, [(120, 474, 0), (127, 466, 3), (139, 456, 4.0), (150, 450, 2)]),
    ("small", 7, 7, [(124, 482, 2), (136, 474, 4), (150, 472, 3), (166, 473, 2)]),
]
FOLDS_RIGHT = [
    ("big", 10, 26, [(352, 404, 3), (361, 413, 5), (366, 424, 6), (379, 434, 6.5), (395, 443, 6), (414, 453, 4.5),
                     (432, 461, 1)]),
    ("big", 9, 12, [(352, 435, 4), (362, 438.5, 5), (377, 443.5, 4.5), (396, 450, 2.5), (408, 455, 0)]),
    ("big", 10, 13, [(352, 452, 4.5), (364, 454.5, 5), (382, 458, 4), (402, 462, 2), (415, 464, 0)]),
    ("big", 11, 14, [(352, 464, 6), (364, 466, 6.5), (380, 471, 5.5), (402, 476.5, 3), (420, 479, 0)]),
    ("small", 6, 8, [(378, 466, 0), (395, 467, 2), (415, 469.5, 2.4), (434, 472, 0)]),
    ("small", 9, 13, [(352, 385, 3), (366, 382, 3.4), (383, 378.5, 3.2), (395, 375.5, 0.5)]),
    ("small", 12, 14, [(396, 377, 0), (408, 372.5, 2.2), (422, 371.5, 1.4)]),
    ("big", 9, 12, [(404, 435, 0), (416, 435.5, 3.5), (430, 440, 5), (439, 449, 5), (446, 460, 4), (452, 474, 3)]),
    # Puckered along the foot of the right wall.
    ("small", 8, 12, [(409, 393, 0), (425, 390, 3.4), (434, 391.5, 2)]),
    ("small", 6, 8, [(422, 402, 0), (429, 400.5, 2.2), (437, 402, 1.5)]),
    ("small", 9, 12, [(412, 414, 0), (427, 410.5, 3.8), (440, 412, 2.4)]),
    ("small", 8, 14, [(424, 426, 0), (433, 423, 2.8), (444, 423, 2)]),
]
# In front of the plinth, below the screen: not traced, the Vine doesn't show
# it. These are on our floor already, in metres.
FOLDS_FRONT = [
    ("small", 9, 12, [(-0.56, -0.14, 0), (-0.42, 0.02, 2.4), (-0.26, 0.13, 3.0), (0.04, 0.22, 3.0), (0.50, 0.27, 2.8),
                      (1.05, 0.28, 3.0), (1.60, 0.35, 2.8), (2.20, 0.45, 2.6)]),
    ("small", 7, 11, [(-0.36, -0.06, 0), (-0.10, 0.04, 2.6), (0.22, 0.08, 3.4), (0.55, 0.05, 2.4), (0.85, -0.04, 0)]),
    ("small", 8, 13, [(0.46, -0.10, 0), (0.80, 0.08, 3.2), (1.20, 0.13, 3.8), (1.65, 0.10, 2.6), (2.05, 0.02, 0)]),
    ("small", 8, 12, [(1.20, -0.16, 0), (1.55, -0.12, 2.6), (1.95, -0.18, 3.2), (2.40, -0.30, 2.0)]),
]
# The scrap itself, cut into the cloth.
PINK_SCRAP = [(122, 463.5), (133, 460.5), (138, 463), (142.5, 471.5), (138, 472.5), (132, 466)]

FOLD_HEIGHT = 1.25          # how much taller than traced: 240 lines need more than 480 did

FLOOR_FRONT = 0.95          # the floor's front edge, well below the screen
# The grid the cloth's heights are kept on: a corner, its step, its size.
FIELD_X0, FIELD_Z0, FIELD_STEP = -4.6, -7.7, 0.01
FIELD_W, FIELD_H = 940, 880


def cloth_front_edge():
    """Where the cloth stops over the boards: from the left wall's foot round
    the front left, as in the Vine, then on in front of the plinth."""
    points = [(LEFT, -1.50)]
    points += [from_vine_left(x, y) for x, y in
               [(4, 414.5), (20, 415.5), (33, 418.5), (39.5, 428), (46, 440), (58, 451.5), (76, 464), (101, 480),
                (118, 492)]]
    return points + CLOTH_FRONT_BELOW


# The cloth's front edge below the screen, where the Vine's frame ends: ours.
CLOTH_FRONT_BELOW = [(-0.66, -0.15), (-0.54, -0.02), (-0.41, 0.12), (-0.22, 0.24), (0.06, 0.33), (0.50, 0.38),
                     (1.05, 0.39), (1.60, 0.46), (2.10, 0.55), (RIGHT, 0.62)]
CLOTH_BACK_EDGE = [(PARTITION_END, PARTITION_FRONT), (-1.35, -3.20), (-0.6, -3.27), (0.3, -3.28),
                   (1.05, -3.36), (1.8, -3.40), (RIGHT, -3.52)]


def cloth_outline():
    front = cloth_front_edge()
    return [(LEFT, PARTITION_FRONT)] + CLOTH_BACK_EDGE + front[::-1]


def inside(polygon, x, z):
    """Which of the points (x, z) are inside a polygon."""
    x, z = np.asarray(x, float), np.asarray(z, float)
    result = np.zeros(x.shape, bool)
    for (x0, z0), (x1, z1) in zip(polygon, polygon[1:] + polygon[:1]):
        if z0 == z1:
            continue
        crosses = (z0 > z) != (z1 > z)
        result ^= crosses & (x < x0 + (z - z0) / (z1 - z0) * (x1 - x0))
    return result


def distance_to(polyline, x, z):
    """How far each point is from a polyline, and where along it is nearest:
    the segment's number, plus how far along it."""
    best = np.full(x.shape, 1e9)
    along = np.zeros(x.shape)
    for k, ((x0, z0), (x1, z1)) in enumerate(zip(polyline, polyline[1:])):
        dx, dz = x1 - x0, z1 - z0
        t = np.clip(((x - x0) * dx + (z - z0) * dz) / (dx * dx + dz * dz), 0, 1)
        d = np.hypot(x - x0 - t * dx, z - z0 - t * dz)
        nearer = d < best
        best = np.where(nearer, d, best)
        along = np.where(nearer, k + t, along)
    return best, along


def smooth_line(points, per_piece=6):
    """A Catmull-Rom curve through points of any width."""
    p = np.array(points, float)
    p = np.vstack([2 * p[0] - p[1], p, 2 * p[-1] - p[-2]])
    out = []
    for i in range(1, len(p) - 2):
        for t in np.linspace(0, 1, per_piece, endpoint=False):
            out.append(0.5 * (2 * p[i] + (p[i + 1] - p[i - 1]) * t
                              + (2 * p[i - 1] - 5 * p[i] + 4 * p[i + 1] - p[i + 2]) * t ** 2
                              + (3 * p[i] - p[i - 1] - 3 * p[i + 1] + p[i + 2]) * t ** 3))
    out.append(p[-2])
    return np.array(out)


def traced_folds():
    """Every fold on our floor: its kind, its two widths, and its crest as
    rows of (x, z, height), all in metres."""
    out = []
    for lay, folds in ((from_vine_left, FOLDS_LEFT), (from_vine_right, FOLDS_RIGHT), (on_our_floor, FOLDS_FRONT)):
        for kind, near, far, points in folds:
            crest = np.array([(*lay(x, y), h / 100 * FOLD_HEIGHT) for x, y, h in points])
            out.append((kind, near / 100, far / 100, crest))
    return out


def blur(a, sigma):
    r = int(3 * sigma + 1)
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma) ** 2)
    k /= k.sum()
    for axis in (0, 1):
        a = np.apply_along_axis(lambda v: np.convolve(np.pad(v, r, mode="edge"), k, "valid"), axis, a)
    return a


def cloth_heights():
    """The cloth's height over the floor, on a grid of a centimetre."""
    xs = FIELD_X0 + FIELD_STEP * np.arange(FIELD_W)
    zs = FIELD_Z0 + FIELD_STEP * np.arange(FIELD_H)
    x, z = np.meshgrid(xs, zs)
    ridges = np.zeros(x.shape)
    creases = np.zeros(x.shape)
    for kind, near, far, crest in traced_folds():
        line = smooth_line(crest)
        d, along = distance_to([tuple(p[:2]) for p in line], x, z)
        height = np.interp(along, np.arange(len(line)), line[:, 2])
        # The near side is the one towards the camera: the fold's steep side.
        k = np.clip(along.astype(int), 0, len(line) - 2)
        base = line[k, :2] + (along - k)[..., None] * (line[k + 1, :2] - line[k, :2])
        towards = np.stack([CAMERA[0] - base[..., 0], CAMERA[2] - base[..., 1]], -1)
        towards /= np.linalg.norm(towards, axis=-1, keepdims=True)
        side = ((x - base[..., 0]) * towards[..., 0] + (z - base[..., 1]) * towards[..., 1]) / np.maximum(d, 1e-6)
        width = np.where(d < 1e-6, near, near + (far - near) * (0.5 - 0.5 * np.clip(side * 1.6, -1, 1)))
        shape = np.exp(-(d / width) ** 1.35)
        if crest[:, 2].min() < 0:
            creases += height * shape
        else:
            # Folds run into each other: the higher wins, softly.
            h = height * shape
            ridges = np.sqrt(ridges ** 2 + h ** 2) * 0.35 + np.maximum(ridges, h) * 0.65
    # Loose cloth is never flat: slow swells, from a few sines.
    swells = [(0.004, 2.1, 7.3, 0.4), (0.0035, -3.7, 9.1, 2.0), (0.003, 5.3, 4.7, 1.1), (0.002, 8.9, -13.0, 0.3)]
    swell = 0.008 + sum(a * np.sin(x * fx + z * fz + p) for a, fx, fz, p in swells)
    outline = cloth_outline()
    edge, _ = distance_to(outline + outline[:1], x, z)
    edge = np.minimum(edge, 1.2 * distance_to(PLINTH_FOOT + PLINTH_FOOT[:1], x, z)[0])
    rise = np.clip(edge / 0.09, 0, 1)
    rise = np.where(inside(outline, x, z) & ~inside(PLINTH_FOOT, x, z), np.sqrt(rise * (2 - rise)), 0)
    return blur((np.maximum(ridges + creases + swell, 0.0)) * rise, 0.9)


def field_at(field, x, z):
    """The grid's value at points on the floor."""
    u = np.clip((np.asarray(x) - FIELD_X0) / FIELD_STEP, 0, FIELD_W - 1.001)
    v = np.clip((np.asarray(z) - FIELD_Z0) / FIELD_STEP, 0, FIELD_H - 1.001)
    i, j = u.astype(int), v.astype(int)
    a, b = u - i, v - j
    return ((field[j, i] * (1 - a) + field[j, i + 1] * a) * (1 - b)
            + (field[j + 1, i] * (1 - a) + field[j + 1, i + 1] * a) * b)


def wood_grain(x, z):
    """The boards' paint, worn in streaks that run the way they do in the
    Vine, each a few pixels wide on our screen."""
    (x0, z0), (x1, z1) = from_vine_left(10, 431), from_vine_left(60, 455)
    length = math.hypot(x1 - x0, z1 - z0)
    c, s = (x1 - x0) / length, (z1 - z0) / length
    along, across = x * c + z * s, -x * s + z * c
    rng = np.random.default_rng(5)
    grain = np.zeros(np.shape(x))
    for _ in range(30):
        fine = rng.uniform(16, 46) * rng.choice((-1, 1))
        grain = grain + np.sin(along * rng.normal(0, 2.6) + across * fine + rng.uniform(0, 2 * math.pi))
    # Worn through in places, rather than striped evenly.
    worn = 0.55 + 0.45 * np.sin(along * 2.3 + across * 3.1 + 0.8) * np.sin(along * 1.1 - across * 4.3 + 2.0)
    return 1 + 0.075 * np.clip(grain, -4.5, 2.5) * worn


# ---------------------------------------------------------------------------
# 3. The light. A path tracer over boxes, with the plinth (a turned box), the
# umbrella (a disc, its colours averaged) and the cloth (the grid of heights,
# for rays that start on it). Every surface is matt. At each bounce a ray is
# sent to the sun, and one to the sky through one of the openings.


def cut_slab(thin, low, high, holes):
    """A slab with holes in it, as boxes. `thin` is the axis it's thin along;
    a hole is (a0, a1, b0, b1) along the other two, in order."""
    a, b = [k for k in range(3) if k != thin]
    cuts_a = sorted({low[a], high[a], *[min(max(h[k], low[a]), high[a]) for h in holes for k in (0, 1)]})
    cuts_b = sorted({low[b], high[b], *[min(max(h[k], low[b]), high[b]) for h in holes for k in (2, 3)]})
    boxes = []
    for a0, a1 in zip(cuts_a, cuts_a[1:]):
        run = None
        for b0, b1 in zip(cuts_b, cuts_b[1:]):
            middle_a, middle_b = (a0 + a1) / 2, (b0 + b1) / 2
            if any(h[0] < middle_a < h[1] and h[2] < middle_b < h[3] for h in holes):
                run = None
            elif run is not None:
                run[3 + b] = b1
            else:
                run = [*low, *high]
                run[a], run[3 + a], run[b], run[3 + b] = a0, a1, b0, b1
                boxes.append(run)
    return boxes


def light_scene(field):
    """Everything the path tracer needs, as arrays."""
    thin = 0.06
    outside = PARTITION_BACK
    boxes = [[-12, -0.5, -14, 12, 0, 8]]                                            # the floor, always first
    boxes += [[LEFT - WALL, 0, outside, LEFT, CEILING, NEAR]]
    boxes += cut_slab(0, [RIGHT, 0, RIGHT_WALL_END], [RIGHT + WALL, CEILING, NEAR],
                      [(y0, y1, z0, z1) for z0, z1, y0, y1 in WINDOWS])
    boxes += cut_slab(1, [-HALL_SIDE, CEILING, FAR - WALL], [HALL_SIDE, CEILING + thin, HALL_FRONT_RIGHT], SKYLIGHTS)
    boxes += cut_slab(1, [LEFT - WALL, CEILING, HALL_FRONT_RIGHT], [RIGHT + WALL, CEILING + thin, NEAR + WALL],
                      SKYLIGHTS)
    boxes += [[-HALL_SIDE - WALL, 0, FAR - WALL, HALL_SIDE + WALL, CEILING, FAR],
              [-HALL_SIDE - WALL, 0, FAR, -HALL_SIDE, CEILING, outside],
              [HALL_SIDE, 0, FAR, HALL_SIDE + WALL, CEILING, HALL_FRONT_RIGHT],
              [-HALL_SIDE, 0, outside, LEFT - WALL, CEILING, outside + WALL],
              [RIGHT + WALL, 0, HALL_FRONT_RIGHT, HALL_SIDE, CEILING, HALL_FRONT_RIGHT + WALL],
              [LEFT, 0, NEAR, RIGHT, CEILING, NEAR + WALL],
              [LEFT - WALL, 0, PARTITION_BACK, PARTITION_END, PARTITION_TOP, PARTITION_FRONT]]
    # The openings, as the sky's light comes through them: a corner, two
    # edges, the way in, the area, and which of SKY_LIGHTS it is.
    openings = []
    for x0, x1, z0, z1 in SKYLIGHTS:
        lamp = 0 if (x0, x1, z0, z1) in NEAR_LIGHT else 1
        openings.append([x0, CEILING + thin, z0, x1 - x0, 0, 0, 0, 0, z1 - z0, 0, -1, 0, (x1 - x0) * (z1 - z0), lamp])
    for z0, z1, y0, y1 in WINDOWS:
        openings.append([RIGHT + WALL, y0, z0, 0, 0, z1 - z0, 0, y1 - y0, 0, -1, 0, 0, (z1 - z0) * (y1 - y0), 2])
    for x0, x1, z0, z1 in LAYLIGHTS:
        openings.append([x0, CEILING - 0.01, z0, x1 - x0, 0, 0, 0, 0, z1 - z0, 0, -1, 0, (x1 - x0) * (z1 - z0), 3])
    openings = np.array(openings, float)
    openings = np.column_stack([openings, np.cumsum(openings[:, 12])])      # to pick one by its share of the area
    turn = math.radians(PLINTH_TURN)
    plinth = [PLINTH_X, PLINTH_Z, PLINTH_HALF_W, PLINTH_HALF_D, PLINTH_TOP, math.cos(turn), math.sin(turn)]
    facing = np.array(CAMERA) - (0, UMBRELLA_Y, 0)
    facing /= np.linalg.norm(facing)
    umbrella = [0, UMBRELLA_Y, 0, *facing, UMBRELLA_SIZE / 2]
    # The floor's colour, a coarse grid: cloth, or boards.
    xs = FIELD_X0 + FIELD_STEP * 4 * np.arange(FIELD_W // 4)
    zs = FIELD_Z0 + FIELD_STEP * 4 * np.arange(FIELD_H // 4)
    x, z = np.meshgrid(xs, zs)
    floor = np.where(inside(cloth_outline(), x, z)[..., None], np.array(CLOTH), np.array(WOOD))
    return (np.array(boxes, float), np.array(plinth), np.array(umbrella), floor, field, openings, SUN,
            np.array([WHITE, PLINTH_WHITE, UMBRELLA_MEAN], float))


FAST = dict(fastmath=True, inline="always")


@njit(**FAST)
def turned(d):
    return 1.0 / d if abs(d) > 1e-12 else 1e12


@njit(**FAST)
def hit_boxes(ox, oy, oz, dx, dy, dz, boxes, reach, any_hit):
    """The nearest box a ray enters: how far, which, and the face's axis."""
    ix, iy, iz = turned(dx), turned(dy), turned(dz)
    best, which, axis = reach, -1, 0
    for i in range(boxes.shape[0]):
        a, b = (boxes[i, 0] - ox) * ix, (boxes[i, 3] - ox) * ix
        c, d = (boxes[i, 1] - oy) * iy, (boxes[i, 4] - oy) * iy
        e, f = (boxes[i, 2] - oz) * iz, (boxes[i, 5] - oz) * iz
        if a > b: a, b = b, a
        if c > d: c, d = d, c
        if e > f: e, f = f, e
        enter, k = a, 0
        if c > enter: enter, k = c, 1
        if e > enter: enter, k = e, 2
        if enter < min(b, d, f) and 1e-4 < enter < best:
            best, which, axis = enter, i, k
            if any_hit:
                break
    return best, which, axis


@njit(**FAST)
def hit_plinth(ox, oy, oz, dx, dy, dz, p):
    lx, lz = (ox - p[0]) * p[5] - (oz - p[1]) * p[6], (ox - p[0]) * p[6] + (oz - p[1]) * p[5]
    ex, ez = dx * p[5] - dz * p[6], dx * p[6] + dz * p[5]
    ix, iy, iz = turned(ex), turned(dy), turned(ez)
    a, b = (-p[2] - lx) * ix, (p[2] - lx) * ix
    c, d = (-1 - oy) * iy, (p[4] - oy) * iy
    e, f = (-p[3] - lz) * iz, (p[3] - lz) * iz
    if a > b: a, b = b, a
    if c > d: c, d = d, c
    if e > f: e, f = f, e
    enter, k = a, 0
    if c > enter: enter, k = c, 1
    if e > enter: enter, k = e, 2
    if enter < min(b, d, f) and enter > 1e-4:
        return enter, k
    return 1e30, 0


@njit(**FAST)
def hit_umbrella(ox, oy, oz, dx, dy, dz, u):
    facing = dx * u[3] + dy * u[4] + dz * u[5]
    if abs(facing) < 1e-9:
        return 1e30
    t = ((u[0] - ox) * u[3] + (u[1] - oy) * u[4] + (u[2] - oz) * u[5]) / facing
    if t < 1e-4:
        return 1e30
    x, y, z = ox + t * dx - u[0], oy + t * dy - u[1], oz + t * dz - u[2]
    return t if x * x + y * y + z * z < u[6] * u[6] else 1e30


@njit(**FAST)
def height(field, x, z):
    u, v = (x - FIELD_X0) / FIELD_STEP, (z - FIELD_Z0) / FIELD_STEP
    u, v = min(max(u, 0.0), FIELD_W - 1.001), min(max(v, 0.0), FIELD_H - 1.001)
    i, j = int(u), int(v)
    a, b = u - i, v - j
    return ((field[j, i] * (1 - a) + field[j, i + 1] * a) * (1 - b)
            + (field[j + 1, i] * (1 - a) + field[j + 1, i + 1] * a) * b)


@njit(**FAST)
def slope(field, x, z):
    """The cloth's normal."""
    e = 0.012
    nx = height(field, x - e, z) - height(field, x + e, z)
    nz = height(field, x, z - e) - height(field, x, z + e)
    l = math.sqrt(nx * nx + 4 * e * e + nz * nz)
    return nx / l, 2 * e / l, nz / l


@njit(**FAST)
def hit_cloth(ox, oy, oz, dx, dy, dz, field, top):
    """How far a ray that starts on the cloth goes before a fold stops it, or
    -1 if none does."""
    step = 0.008 / max(math.sqrt(dx * dx + dz * dz), 0.1)
    t = 0.0
    for _ in range(110):
        t += step
        step *= 1.03
        y = oy + t * dy
        if y > top:
            return -1.0
        if y < height(field, ox + t * dx, oz + t * dz):
            return t
    return -1.0


@njit(**FAST)
def blocked(ox, oy, oz, dx, dy, dz, boxes, plinth, umbrella, reach):
    return (hit_umbrella(ox, oy, oz, dx, dy, dz, umbrella) < reach
            or hit_plinth(ox, oy, oz, dx, dy, dz, plinth)[0] < reach
            or hit_boxes(ox, oy, oz, dx, dy, dz, boxes, reach, True)[1] >= 0)


@njit(**FAST)
def buried(x, y, z, boxes, plinth):
    """Whether a point is inside a wall, the floor or the plinth."""
    for i in range(boxes.shape[0]):
        b = boxes[i]
        if b[0] < x < b[3] and b[1] < y < b[4] and b[2] < z < b[5]:
            return True
    lx = (x - plinth[0]) * plinth[5] - (z - plinth[1]) * plinth[6]
    lz = (x - plinth[0]) * plinth[6] + (z - plinth[1]) * plinth[5]
    return abs(lx) < plinth[2] and abs(lz) < plinth[3] and y < plinth[4]


@njit(**FAST)
def scatter(nx, ny, nz):
    """A way off a matt surface, likelier the nearer its normal."""
    h, a = 1 - 2 * np.random.random(), 2 * math.pi * np.random.random()
    r = math.sqrt(max(0.0, 1 - h * h))
    x, y, z = nx + r * math.cos(a), ny + r * math.sin(a), nz + h
    l = math.sqrt(x * x + y * y + z * z) + 1e-9
    return x / l, y / l, z / l


@njit(**FAST)
def add_direct(px, py, pz, nx, ny, nz, boxes, plinth, umbrella, field, top, openings, sun, w, sun_out, sky_out, soft):
    """The sun and the sky at a point, times its colour so far, w. On the
    cloth (top > 0), the folds shade it too."""
    sx, sy, sz = sun[0], sun[1], sun[2]
    if soft > 0:        # the sun's disc, a little wide
        sx += soft * (np.random.random() - 0.5)
        sy += soft * (np.random.random() - 0.5)
        sz += soft * (np.random.random() - 0.5)
    c = nx * sx + ny * sy + nz * sz
    if c > 0 and (top <= 0 or hit_cloth(px, py, pz, sx, sy, sz, field, top) < 0):
        if not blocked(px, py, pz, sx, sy, sz, boxes, plinth, umbrella, 1e9):
            for k in range(3):
                sun_out[k] += w[k] * c
    pick, area = np.random.random() * openings[-1, 14], openings[-1, 14]
    j = 0
    while openings[j, 14] < pick:
        j += 1
    q = openings[j]
    a, b = np.random.random(), np.random.random()
    x = q[0] + a * q[3] + b * q[6] - px
    y = q[1] + a * q[4] + b * q[7] - py
    z = q[2] + a * q[5] + b * q[8] - pz
    d2 = x * x + y * y + z * z
    d = math.sqrt(d2)
    x, y, z = x / d, y / d, z / d
    c = nx * x + ny * y + nz * z
    into = -(x * q[9] + y * q[10] + z * q[11])
    if c > 0 and into > 0 and (top <= 0 or hit_cloth(px, py, pz, x, y, z, field, top) < 0):
        if not blocked(px, py, pz, x, y, z, boxes, plinth, umbrella, d - 1e-3):
            amount = area * c * into / (max(d2, 0.4) * math.pi)
            group = int(q[13])
            for k in range(3):
                sky_out[group, k] += w[k] * amount


@njit(**FAST)
def follow(ox, oy, oz, dx, dy, dz, boxes, plinth, umbrella, floor, field, openings, sun, paint, w, sun_out, sky_out):
    """A path between the walls, adding what light it finds."""
    for bounce in range(9):
        t, which, axis = hit_boxes(ox, oy, oz, dx, dy, dz, boxes, 1e9, False)
        kind = 0
        t_plinth, plinth_axis = hit_plinth(ox, oy, oz, dx, dy, dz, plinth)
        if t_plinth < t: t, kind = t_plinth, 1
        t_umbrella = hit_umbrella(ox, oy, oz, dx, dy, dz, umbrella)
        if t_umbrella < t: t, kind = t_umbrella, 2
        if t > 1e8:
            return
        px, py, pz = ox + t * dx, oy + t * dy, oz + t * dz
        nx = ny = nz = 0.0
        if kind == 0:
            if axis == 0: nx = -1.0 if dx > 0 else 1.0
            elif axis == 1: ny = -1.0 if dy > 0 else 1.0
            else: nz = -1.0 if dz > 0 else 1.0
        elif kind == 1:
            if plinth_axis == 0:
                s = -1.0 if dx * plinth[5] - dz * plinth[6] > 0 else 1.0
                nx, nz = s * plinth[5], -s * plinth[6]
            elif plinth_axis == 1: ny = 1.0
            else:
                s = -1.0 if dx * plinth[6] + dz * plinth[5] > 0 else 1.0
                nx, nz = s * plinth[6], s * plinth[5]
        else:
            s = -1.0 if dx * umbrella[3] + dy * umbrella[4] + dz * umbrella[5] > 0 else 1.0
            nx, ny, nz = s * umbrella[3], s * umbrella[4], s * umbrella[5]
        if kind == 0 and which == 0:
            i = min(max(int((px - FIELD_X0) / (4 * FIELD_STEP)), 0), floor.shape[1] - 1)
            j = min(max(int((pz - FIELD_Z0) / (4 * FIELD_STEP)), 0), floor.shape[0] - 1)
            for k in range(3): w[k] *= floor[j, i, k]
        else:
            for k in range(3): w[k] *= paint[kind, k]
        ox, oy, oz = px + nx * 1e-3, py + ny * 1e-3, pz + nz * 1e-3
        add_direct(ox, oy, oz, nx, ny, nz, boxes, plinth, umbrella, field, 0.0, openings, sun, w, sun_out, sky_out, 0.0)
        if bounce > 3:
            keep = max(w[0], w[1], w[2])
            if np.random.random() > keep:
                return
            for k in range(3): w[k] /= keep
        dx, dy, dz = scatter(nx, ny, nz)


@njit(parallel=True, fastmath=True, cache=True)
def light_walls(points, normal, spread_a, spread_b, samples, with_sun,
                boxes, plinth, umbrella, floor, field, openings, sun, paint):
    """The light on a flat surface at each point, by lamp (the sun, then each
    set of openings), each a lamp of 1: what comes straight, then what comes
    off other surfaces. The sun's straight light is left out unless with_sun."""
    n = points.shape[0]
    out = np.zeros((n, 2, 1 + LAMPS, 3))
    for i in prange(n):
        w = np.empty(3)
        straight, bounced, nothing = np.zeros((1 + LAMPS, 3)), np.zeros((1 + LAMPS, 3)), np.zeros(3)
        for _ in range(samples):
            x = y = z = 0.0
            for attempt in range(12):
                a, b = np.random.random() - 0.5, np.random.random() - 0.5
                x = points[i, 0] + a * spread_a[0] + b * spread_b[0] + normal[0] * 1e-3
                y = points[i, 1] + a * spread_a[1] + b * spread_b[1] + normal[1] * 1e-3
                z = points[i, 2] + a * spread_a[2] + b * spread_b[2] + normal[2] * 1e-3
                if not buried(x, y, z, boxes, plinth):
                    break
            w[:] = 1.0
            add_direct(x, y, z, normal[0], normal[1], normal[2], boxes, plinth, umbrella, field, 0.0, openings, sun, w,
                       straight[0] if with_sun else nothing, straight[1:], 0.012)
            dx, dy, dz = scatter(normal[0], normal[1], normal[2])
            follow(x, y, z, dx, dy, dz, boxes, plinth, umbrella, floor, field, openings, sun, paint, w,
                   bounced[0], bounced[1:])
        out[i, 0], out[i, 1] = straight / samples, bounced / samples
    return out


@njit(parallel=True, fastmath=True, cache=True)
def light_floor(points, spread_x, spread_z, samples, colour,
                boxes, plinth, umbrella, floor, field, openings, sun, paint):
    """The same on the floor, over the cloth's folds."""
    n = points.shape[0]
    out = np.zeros((n, 2, 1 + LAMPS, 3))
    top = field.max() + 0.002
    for i in prange(n):
        w = np.empty(3)
        straight, bounced = np.zeros((1 + LAMPS, 3)), np.zeros((1 + LAMPS, 3))
        for _ in range(samples):
            x = y = z = 0.0
            for attempt in range(12):
                x = points[i, 0] + (np.random.random() - 0.5) * spread_x
                z = points[i, 1] + (np.random.random() - 0.5) * spread_z
                y = height(field, x, z) + 0.0015
                if not buried(x, y, z, boxes, plinth):
                    break
            w[:] = 1.0
            for bounce in range(5):
                nx, ny, nz = slope(field, x, z)
                x, y, z = x + nx * 1e-3, y + ny * 1e-3, z + nz * 1e-3
                found = straight if bounce == 0 else bounced
                add_direct(x, y, z, nx, ny, nz, boxes, plinth, umbrella, field, top, openings, sun, w,
                           found[0], found[1:], 0.012)
                dx, dy, dz = scatter(nx, ny, nz)
                t = hit_cloth(x, y, z, dx, dy, dz, field, top)
                if t < 0:
                    follow(x, y, z, dx, dy, dz, boxes, plinth, umbrella, floor, field, openings, sun, paint, w,
                           bounced[0], bounced[1:])
                    break
                x, z = x + t * dx, z + t * dz
                y = height(field, x, z) + 0.0015
                for k in range(3): w[k] *= colour[k]
        out[i, 0], out[i, 1] = straight / samples, bounced / samples
    return out


# ---------------------------------------------------------------------------
# 4. The surfaces. Each is flat (the cloth's heights are added after), drawn
# as an outline with lines across it, in two coordinates of its own; every
# line becomes triangles' edges. Where two surfaces touch, each gets the
# other's vertices along the edge they share, so no crack can open.

SNAP = 1e-5
PENUMBRA = 0.028        # metres, at the skylight: how soft the sunlight's edges are


class Surface:
    """`place` takes (a, b) to the room; `part_of` takes (a, b), a triangle's
    middle, to the name of the part it goes in, or None to leave it out."""

    def __init__(self, name, place, normal, outline, part_of, paint, lines=(), sunlit=()):
        self.name, self.place, self.normal = name, place, np.array(normal, float)
        self.outline = [tuple(p) for p in outline]
        self.lines = [[tuple(p) for p in line] for line in lines]
        self.part_of, self.paint, self.sunlit = part_of, paint, list(sunlit)
        self.tiles = []

    def tile(self, name, a0, a1, b0, b1, width, height):
        self.tiles.append(Tile(self, name, a0, a1, b0, b1, width, height))
        return self


class Tile:
    """A texture's rectangle on a surface. Its first and last texels sit right
    on the rectangle's edges, so tiles side by side agree along them."""

    def __init__(self, surface, name, a0, a1, b0, b1, width, height):
        self.surface, self.name = surface, name
        self.a0, self.a1, self.b0, self.b1, self.width, self.height = a0, a1, b0, b1, width, height

    def grid(self):
        return np.meshgrid(np.linspace(self.a0, self.a1, self.width), np.linspace(self.b1, self.b0, self.height))

    def uv(self, a, b):
        return ((0.5 + (a - self.a0) / (self.a1 - self.a0) * (self.width - 1)) / self.width,
                (0.5 + (self.b1 - b) / (self.b1 - self.b0) * (self.height - 1)) / self.height)

    def look_up(self, image, a, b):
        """The image's value (rows of texels) at points of the surface."""
        u = np.clip((np.asarray(a) - self.a0) / (self.a1 - self.a0) * (self.width - 1), 0, self.width - 1.0001)
        v = np.clip((self.b1 - np.asarray(b)) / (self.b1 - self.b0) * (self.height - 1), 0, self.height - 1.0001)
        i, j = u.astype(int), v.astype(int)
        s, t = (u - i)[..., None], (v - j)[..., None]
        return ((image[j, i] * (1 - s) + image[j, i + 1] * s) * (1 - t)
                + (image[j + 1, i] * (1 - s) + image[j + 1, i + 1] * s) * t)

    def covers(self, a, b):
        return self.a0 - 1e-6 <= a <= self.a1 + 1e-6 and self.b0 - 1e-6 <= b <= self.b1 + 1e-6


def sunlight_at(p, skylights):
    """How much of the sun reaches a point of a wall through some panes: 1, or
    0, or between at the edge of the light."""
    t = (CEILING - p[1]) / SUN[1]
    x, z = p[0] + t * SUN[0], p[2] + t * SUN[2]
    inward = max(min(x - x0, x1 - x, z - z0, z1 - z) for x0, x1, z0, z1 in skylights)
    return min(max((inward + PENUMBRA) / (2 * PENUMBRA), 0.0), 1.0)


def sunlight_lines(skylights, axis, at, flat, low, high):
    """The outlines of the light the panes throw on a wall (the plane where
    `axis` is `at`), each twice, just inside its soft edge and just outside,
    with the corners joined; cut off at the rectangle low..high."""
    lines = []
    for x0, x1, z0, z1 in skylights:
        rings = []
        for grow in (PENUMBRA, -PENUMBRA):
            corners = [(x0 - grow, z0 - grow), (x1 + grow, z0 - grow), (x1 + grow, z1 + grow), (x0 - grow, z1 + grow)]
            ring = []
            for x, z in corners:
                c = np.array((x, CEILING, z))
                ring.append(flat(c - SUN * (c[axis] - at) / SUN[axis]))
            rings.append(ring)
            lines += [[ring[k], ring[(k + 1) % 4]] for k in range(4)]
        lines += [[rings[0][k], rings[1][k]] for k in range(4)]
    return [cut for cut in (clip_to_box(a, b, low, high) for a, b in lines) if cut]


def clip_to_box(p, q, low, high):
    t0, t1 = 0.0, 1.0
    for k in (0, 1):
        d = q[k] - p[k]
        if abs(d) < 1e-12:
            if not low[k] <= p[k] <= high[k]:
                return None
            continue
        a, b = sorted(((low[k] - p[k]) / d, (high[k] - p[k]) / d))
        t0, t1 = max(t0, a), min(t1, b)
    if t1 - t0 < 1e-9:
        return None
    return [tuple(p[k] + t * (q[k] - p[k]) for k in (0, 1)) for t in (t0, t1)]


def clip_to_polygon(line, polygon, holes=()):
    """The parts of a line of points that are inside a polygon, and not in
    any hole: a list of lines."""
    walls = list(zip(polygon, polygon[1:] + polygon[:1]))
    for hole in holes:
        walls += zip(hole, hole[1:] + hole[:1])
    pieces = []
    for p, q in zip(line, line[1:]):
        cuts = [0.0, 1.0]
        for a, b in walls:
            hit = crossing(p, q, a, b)
            if hit:
                cuts.append(hit[0])
        cuts = sorted(cuts)
        for t0, t1 in zip(cuts, cuts[1:]):
            if t1 - t0 < 1e-7:
                continue
            m = (t0 + t1) / 2
            x, z = p[0] + m * (q[0] - p[0]), p[1] + m * (q[1] - p[1])
            if inside(polygon, x, z) and not any(inside(hole, x, z) for hole in holes):
                pieces.append([tuple(p[k] + t * (q[k] - p[k]) for k in (0, 1)) for t in (t0, t1)])
    return pieces


def crossing(p, q, a, b):
    """Where the segment pq crosses ab: how far along each, or None."""
    dx, dy, ex, ey = q[0] - p[0], q[1] - p[1], b[0] - a[0], b[1] - a[1]
    det = dx * ey - dy * ex
    if abs(det) < 1e-12:
        return None
    t = ((a[0] - p[0]) * ey - (a[1] - p[1]) * ex) / det
    s = ((a[0] - p[0]) * dy - (a[1] - p[1]) * dx) / det
    return (t, s) if -1e-9 <= t <= 1 + 1e-9 and -1e-9 <= s <= 1 + 1e-9 else None


def on_segment(p, a, b):
    """How far along ab the point p is, if it's on it and not at its ends."""
    a, b, p = np.asarray(a, float), np.asarray(b, float), np.asarray(p, float)
    d = b - a
    length2 = d @ d
    if length2 < 1e-12:
        return None
    t = (p - a) @ d / length2
    if t * math.sqrt(length2) < 2 * SNAP or (1 - t) * math.sqrt(length2) < 2 * SNAP:
        return None
    return t if np.linalg.norm(p - a - t * d) < 2 * SNAP else None


def split_at_crossings(segments):
    """Segments cut wherever they cross or touch, their ends snapped together:
    the vertices, and pairs of them."""
    pieces = []
    for i, (p, q) in enumerate(segments):
        cuts = [0.0, 1.0]
        for j, (a, b) in enumerate(segments):
            if i == j:
                continue
            hit = crossing(p, q, a, b)
            if hit:
                cuts.append(hit[0])
            for end in (a, b):
                t = on_segment(end, p, q)
                if t is not None:
                    cuts.append(t)
        cuts = sorted(min(max(t, 0.0), 1.0) for t in cuts)
        points = [(p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1])) for t in cuts]
        pieces += zip(points, points[1:])
    vertices, index, pairs = [], {}, set()

    def number(p):
        cx, cy = round(p[0] / (4 * SNAP)), round(p[1] / (4 * SNAP))
        for gx in (cx, cx - 1, cx + 1):
            for gy in (cy, cy - 1, cy + 1):
                k = index.get((gx, gy))
                if k is not None and math.dist(vertices[k], p) < 4 * SNAP:
                    return k
        index[cx, cy] = len(vertices)
        vertices.append(p)
        return len(vertices) - 1

    for p, q in pieces:
        a, b = number(p), number(q)
        if a != b:
            pairs.add((min(a, b), max(a, b)))
    return vertices, sorted(pairs)


def cut_into_triangles(surface):
    """The surface's vertices, in its two coordinates, and its triangles, each
    with the part it's in."""
    outline = surface.outline
    segments = list(zip(outline, outline[1:] + outline[:1]))
    for line in surface.lines:
        segments += zip(line, line[1:])
    vertices, pairs = split_at_crossings(segments)
    made = triangle_lib.triangulate({"vertices": np.array(vertices), "segments": np.array(pairs)}, "p")
    points = made["vertices"]
    parts = {}
    for t in made["triangles"]:
        middle = points[t].mean(0)
        if not inside(outline, middle[0], middle[1]):
            continue
        part = surface.part_of(*middle)
        if part is None:
            continue
        a, b, c = np.array([surface.place(*points[k]) for k in t])
        if np.cross(b - a, c - a) @ surface.normal < 0:
            t = t[::-1]
        parts.setdefault(part, []).append(tuple(int(k) for k in t))
    return points, parts


def weld(surfaces):
    """Gives every surface the vertices others have along its outline, till
    none is missing."""
    while True:
        cut = [cut_into_triangles(s) for s in surfaces]
        places = [np.array([s.place(*p) for p in points]) for s, (points, _) in zip(surfaces, cut)]
        added = 0
        for i, surface in enumerate(surfaces):
            others = np.vstack([p for j, p in enumerate(places) if j != i])
            outline = []
            for p, q in zip(surface.outline, surface.outline[1:] + surface.outline[:1]):
                a, b = np.array(surface.place(*p)), np.array(surface.place(*q))
                found = []
                for o in others:
                    t = on_segment(o, a, b)
                    if t is not None and all(abs(t - u) * np.linalg.norm(b - a) > 2 * SNAP for u in found):
                        found.append(t)
                outline.append(p)
                outline += [(p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1])) for t in sorted(found)]
                have = [np.linalg.norm(places[i] - (a + t * (b - a)), axis=1).min() < 4 * SNAP for t in found]
                added += have.count(False)
            surface.outline = outline
        if not added:
            return cut


# The surfaces of this scene. The walls and the hall's floor are background:
# the cart draws them first, in this order, without its depth buffer, which
# costs far less. So each comes after whatever it can hide. What stands in
# front, the plinth, the cloth and the boards, is drawn after, nearest first.
BACKGROUND = ("far-wall", "sunlight-far", "hall-floor", "right-wall", "left-wall-top", "left-wall-foot",
              "partition", "partition-end", "sunlight-near")

# How far the set is built: past the frame, so the scene can be framed again
# without being made again. It fills the screen with the picture moved 24
# pixels any way (or two at once) and the camera 10% further back, at every
# moment of the drift. The side walls come towards the camera, and need less
# height the nearer they are. Each wall is cut across just above the screen's
# top, so what's drawn never reaches far enough off the screen for the cart to
# clip it, framed as it is or moved.
LEFT_WALL_FRONT, RIGHT_WALL_FRONT = -0.45, -0.80
WALLS_UP, WALLS_UP_FRONT = 5.25, 3.70                   # their tops, at the back and at the front
FAR_LEFT, FAR_RIGHT, FAR_UP = -5.98, 4.5, 7.7
LEFT_WALL_CUT = [(PARTITION_BACK, 4.10), (LEFT_WALL_FRONT, 3.00)]
RIGHT_WALL_CUT = [(RIGHT_WALL_END, 4.35), (RIGHT_WALL_FRONT, 2.90)]
FAR_WALL_CUT = [(FAR_LEFT, 5.90), (FAR_RIGHT, 5.90)]


def in_box(a, b, a0, a1, b0, b1):
    return a0 < a < a1 and b0 < b < b1


def tile_or_sun(surface_name, place, skylights, split=None):
    """Which part of a wall a triangle is in: the sunlight, or a tile (two,
    where the wall is split across at a height)."""
    def part_of(a, b):
        if sunlight_at(place(a, b), skylights) > 0:
            return "sunlight"
        return surface_name if split is None else f"{surface_name}-{'top' if b > split else 'foot'}"
    return part_of


def make_walls():
    walls = []

    # The plinth: its front, and the side that shows. Its top is behind the
    # umbrella but for the corners.
    left, right, back = plinth_corner(-1, 1), plinth_corner(1, 1), plinth_corner(1, -1)
    c, s = math.cos(math.radians(PLINTH_TURN)), math.sin(math.radians(PLINTH_TURN))

    def along(p, q):
        d = math.dist(p, q)
        return lambda a, b: (p[0] + a / d * (q[0] - p[0]), b, p[1] + a / d * (q[1] - p[1]))

    wide, deep = 2 * PLINTH_HALF_W, 2 * PLINTH_HALF_D
    walls.append(Surface("plinth", along(left, right), (s, 0, c),
                         [(0, 0), (wide, 0), (wide, PLINTH_TOP), (0, PLINTH_TOP)],
                         lambda a, b: "plinth", PLINTH_WHITE).tile("plinth", 0, wide, 0, PLINTH_TOP, 32, 64))
    walls.append(Surface("plinth-side", along(right, back), (c, 0, -s),
                         [(0, 0), (deep, 0), (deep, PLINTH_TOP), (0, PLINTH_TOP)],
                         lambda a, b: "plinth-side", PLINTH_WHITE, lines=[[(0, 0.45), (deep, 0.45)]]))
    place = lambda a, b: (PLINTH_X + a * c - b * s, PLINTH_TOP, PLINTH_Z - a * s - b * c)
    walls.append(Surface("plinth-top", place, (0, 1, 0),
                         [(-wide / 2, -deep / 2), (wide / 2, -deep / 2), (wide / 2, deep / 2), (-wide / 2, deep / 2)],
                         lambda a, b: "plinth-top", PLINTH_WHITE))

    # The partition: its front, and its end, which catches the light.
    place = lambda a, b: (a, b, PARTITION_FRONT)
    low, high = (LEFT, 0), (PARTITION_END, PARTITION_TOP)
    walls.append(Surface("partition", place, (0, 0, 1), [low, (PARTITION_END, 0), high, (LEFT, PARTITION_TOP)],
                         tile_or_sun("partition", place, NEAR_LIGHT), WHITE,
                         lines=sunlight_lines(NEAR_LIGHT, 2, PARTITION_FRONT, lambda p: (p[0], p[1]), low, high),
                         sunlit=NEAR_LIGHT).tile("partition", LEFT, PARTITION_END, 0, PARTITION_TOP, 32, 64))
    place = lambda a, b: (PARTITION_END, b, a)
    low, high = (PARTITION_BACK, 0), (PARTITION_FRONT, PARTITION_TOP)
    walls.append(Surface("partition-end", place, (1, 0, 0),
                         [low, (PARTITION_FRONT, 0), high, (PARTITION_BACK, PARTITION_TOP)],
                         tile_or_sun("partition-end", place, NEAR_LIGHT), WHITE,
                         lines=sunlight_lines(NEAR_LIGHT, 0, PARTITION_END, lambda p: (p[2], p[1]), low, high)
                         + [[(PARTITION_BACK, 0.35), (PARTITION_FRONT, 0.35)]], sunlit=NEAR_LIGHT))

    # The left wall, as far as the partition; above it, on to the wall's end.
    place = lambda a, b: (LEFT, b, a)
    low, high = (PARTITION_FRONT, 0), (LEFT_WALL_FRONT, WALLS_UP)
    walls.append(Surface("left-wall", place, (1, 0, 0),
                         [low, (LEFT_WALL_FRONT, 0), (LEFT_WALL_FRONT, WALLS_UP_FRONT), (PARTITION_BACK, WALLS_UP),
                          (PARTITION_BACK, PARTITION_TOP), (PARTITION_FRONT, PARTITION_TOP)],
                         tile_or_sun("left-wall", place, NEAR_LIGHT, PARTITION_TOP), WHITE,
                         lines=sunlight_lines(NEAR_LIGHT, 0, LEFT, lambda p: (p[2], p[1]), low, high)
                         + [[(PARTITION_FRONT, PARTITION_TOP), (LEFT_WALL_FRONT, PARTITION_TOP)], LEFT_WALL_CUT],
                         sunlit=NEAR_LIGHT)
                 .tile("left-wall-foot", PARTITION_FRONT, LEFT_WALL_FRONT, 0, PARTITION_TOP, 64, 64)
                 .tile("left-wall-top", PARTITION_BACK, LEFT_WALL_FRONT, PARTITION_TOP, WALLS_UP, 64, 32))

    # The right wall, in shade. Its last quarter metre is where the first window
    # really starts: drawn as wall, since only a reframing would ever show it.
    walls.append(Surface("right-wall", lambda a, b: (RIGHT, b, a), (-1, 0, 0),
                         [(RIGHT_WALL_END, 0), (RIGHT_WALL_FRONT, 0),
                          (RIGHT_WALL_FRONT, WALLS_UP_FRONT), (RIGHT_WALL_END, WALLS_UP)],
                         lambda a, b: "right-wall", WHITE, lines=[RIGHT_WALL_CUT])
                 .tile("right-wall", RIGHT_WALL_END, RIGHT_WALL_FRONT, 0, WALLS_UP, 64, 64))

    # The hall's far wall, with the other skylight's sun on it.
    place = lambda a, b: (a, b, FAR)
    low, high = (FAR_LEFT, 0), (FAR_RIGHT, FAR_UP)
    walls.append(Surface("far-wall", place, (0, 0, 1), [low, (FAR_RIGHT, 0), high, (FAR_LEFT, FAR_UP)],
                         tile_or_sun("far-wall", place, FAR_LIGHT), WHITE,
                         lines=sunlight_lines(FAR_LIGHT, 2, FAR, lambda p: (p[0], p[1]), low, high) + [FAR_WALL_CUT],
                         sunlit=FAR_LIGHT)
                 .tile("far-wall", FAR_LEFT, FAR_RIGHT, 0, FAR_UP, 64, 64))
    return walls


# The floor's tiles: x0, x1, z0, z1, texels across and down. The cloth's are
# small, to hold its folds; near the camera there's more to see, so finer.
CLOTH_TILES = [
    (LEFT, -1.85, -3.60, -2.35, 64, 32), (-1.85, -0.60, -3.60, -2.35, 64, 32),
    (LEFT, -1.85, -2.35, -1.25, 64, 32), (-1.85, -0.60, -2.35, -1.25, 64, 32),
    (-2.70, -1.45, -1.25, 0.10, 64, 64), (-1.45, -0.20, -1.25, 0.10, 64, 64),
    (-0.60, 0.40, -3.60, -1.25, 32, 64),
    (0.40, 1.50, -3.60, -2.35, 64, 32), (1.50, RIGHT, -3.60, -2.35, 64, 32),
    (0.40, 1.50, -2.35, -1.25, 64, 32), (1.50, RIGHT, -2.35, -1.25, 64, 32),
    (-0.20, 1.10, -1.25, 0.10, 64, 64), (1.10, RIGHT, -1.25, 0.10, 64, 64),
    (-0.60, 0.95, 0.10, 0.65, 64, 32), (0.95, 2.50, 0.10, 0.65, 64, 32),
]
# The boards': what the screen shows, then the strip in front of the cloth.
BOARDS_TILES = [(LEFT, -1.00, -1.90, 0.10, 64, 64), (-2.70, -0.25, -0.36, FLOOR_FRONT, 64, 32),
                (-0.25, 2.20, -0.36, FLOOR_FRONT, 64, 32)]
HALL_TILE = (-4.6, 4.6, FAR, -3.05, 64, 32)


def make_floor():
    cloth = cloth_outline()
    plinth = PLINTH_FOOT
    scrap = [from_vine_left(x, y) for x, y in PINK_SCRAP]
    outline = [(LEFT, LEFT_WALL_FRONT), (LEFT, PARTITION_FRONT), (PARTITION_END, PARTITION_FRONT),
               (PARTITION_END, PARTITION_BACK), (-2.35, PARTITION_BACK), (-4.4, FAR), (4.4, FAR), (3.0, RIGHT_WALL_END),
               (RIGHT, RIGHT_WALL_END), (RIGHT, RIGHT_WALL_FRONT), (1.78, FLOOR_FRONT), (-1.90, FLOOR_FRONT)]
    lines = [CLOTH_BACK_EDGE, plinth + plinth[:1], scrap + scrap[:1]]
    # The tall folds: along each crest, and along its foot on the near side,
    # where they're clear of the cloth's edges and the plinth.
    edges = (cloth + cloth[:1], plinth + plinth[:1])

    def clear(p):
        gap = min(distance_to(edge, p[0:1], p[1:2])[0][0] for edge in edges)
        return gap > 0.03 and inside(cloth, *p) and not inside(plinth, *p) and p[1] < -0.1

    for kind, near, _, crest in traced_folds():
        if kind != "big":
            continue
        foot = crest[:, :2] + near * 1.25 * towards_camera(crest[:, :2])
        for line in (crest[:, :2], foot):
            line = [tuple(p) for p in line if clear(p)]
            if len(line) > 1:
                lines.append(line)
    for x0, x1, z0, z1, _, _ in CLOTH_TILES:
        for line in ([(x0, z0), (x1, z0)], [(x0, z0), (x0, z1)], [(x1, z0), (x1, z1)]):
            lines += clip_to_polygon(line, cloth, [plinth, scrap])
    lines += clip_to_polygon(cloth_front_edge(), outline)
    x_split, (x_front, _, z_front, _, _, _) = BOARDS_TILES[0][1], BOARDS_TILES[2]
    for line in ([(LEFT, 0.10), (x_split, 0.10)], [(x_split, z_front), (x_split, 0.10)],
                 [(x_front, 0.10), (x_front, FLOOR_FRONT)]):
        lines += clip_to_polygon(line, outline, [cloth])

    def part_of(x, z):
        if inside(plinth, x, z):
            return None
        if inside(scrap, x, z):
            return "scrap"
        if not inside(cloth, x, z):
            if z < -2.5:
                return "hall-floor"
            return next(f"boards-{k}" for k, t in enumerate(BOARDS_TILES) if in_box(x, z, *t[:4]))
        return next(f"cloth-{k}" for k, t in enumerate(CLOTH_TILES) if in_box(x, z, *t[:4]))

    floor = Surface("floor", lambda x, z: (x, 0.0, z), (0, 1, 0), outline, part_of, CLOTH, lines)
    for k, (x0, x1, z0, z1, w, h) in enumerate(CLOTH_TILES):
        floor.tile(f"cloth-{k}", x0, x1, z1, z0, w, h)
    for k, (x0, x1, z0, z1, w, h) in enumerate(BOARDS_TILES):
        floor.tile(f"boards-{k}", x0, x1, z1, z0, w, h)
    x0, x1, z0, z1, w, h = HALL_TILE
    floor.tile("hall-floor", x0, x1, z1, z0, w, h)
    return floor


def towards_camera(points):
    d = np.array((CAMERA[0], CAMERA[2])) - points
    return d / np.linalg.norm(d, axis=1, keepdims=True)


# ---------------------------------------------------------------------------
# 5. The bake.


def to_screen(light):
    """Light, linear, to what the screen shows, 0 to 1 in sRGB: exposed,
    rolled off towards white, with some contrast. Done to the strongest of
    red, green and blue, and the others kept in step, so what's bright stays
    warm or cool instead of clipping to white."""
    light = np.maximum(np.asarray(light, float), 1e-6)
    strongest = light.max(-1, keepdims=True)
    x = strongest * EXPOSURE
    x = x * (1 + x / WHITE_POINT ** 2) / (1 + x)
    y = np.where(x <= 0.0031308, 12.92 * x, 1.055 * x ** (1 / 2.4) - 0.055)
    # An S: darker below the pivot, lighter above it, easing in to white.
    below = CONTRAST_PIVOT * (y / CONTRAST_PIVOT) ** CONTRAST
    above = 1 - (1 - CONTRAST_PIVOT) * np.clip((1 - y) / (1 - CONTRAST_PIVOT), 0, 1) ** CONTRAST
    y = np.where(y < CONTRAST_PIVOT, below, above)
    return y * (light / strongest) ** (COLOUR / 2.4)


def to_linear(v):
    v = np.asarray(v)
    return np.where(v <= 0.04045, v / 12.92, ((v + 0.055) / 1.055) ** 2.4)


def brightness(c):
    return c @ np.array((0.299, 0.587, 0.114))


def soften(image, sigma):
    """A little blur over the bake's noise."""
    return np.dstack([blur(image[..., k], sigma) for k in range(image.shape[2])])


def bake_tile(tile, scene, samples):
    """The light on a tile's texels, by lamp, straight and bounced."""
    surface = tile.surface
    a, b = tile.grid()
    step_a, step_b = (tile.a1 - tile.a0) / (tile.width - 1), (tile.b1 - tile.b0) / (tile.height - 1)
    if surface.name == "floor":
        points = np.stack([a.ravel(), b.ravel()], -1)
        out = light_floor(points, abs(step_a) * 1.1, abs(step_b) * 1.1, samples, np.array(CLOTH), *scene)
    else:
        points = np.array([surface.place(p, q) for p, q in zip(a.ravel(), b.ravel())])
        # The far wall is drawn on up past the ceiling, lit as it is just below.
        points[:, 1] = np.minimum(points[:, 1], CEILING - 0.05)
        spread_a = np.array(surface.place(step_a, 0)) - np.array(surface.place(0, 0))
        spread_b = np.array(surface.place(0, step_b)) - np.array(surface.place(0, 0))
        out = light_walls(points, surface.normal, spread_a * 1.2, spread_b * 1.2, samples, not surface.sunlit, *scene)
    return out.reshape(*a.shape, 2, 1 + LAMPS, 3)


def paint_on(tile):
    """The colour of the surface itself, at each of a tile's texels."""
    a, b = tile.grid()
    if not tile.name.startswith(("boards", "hall-floor")):
        return np.broadcast_to(tile.surface.paint, a.shape + (3,))
    fine = np.linspace(-0.5, 0.5, 5)
    step_a, step_b = (tile.a1 - tile.a0) / (tile.width - 1), (tile.b1 - tile.b0) / (tile.height - 1)
    grain = np.mean([wood_grain(a + i * step_a, b + j * step_b) for i in fine for j in fine], 0)
    return np.array(WOOD) * grain[..., None]


def add_up(tile, light, field):
    """All the lamps at their strengths: a tile's light, before its colour."""
    strengths = np.array([SUN_LIGHT, *SKY_LIGHTS])
    straight, bounced = light[..., 0, :, :] * strengths, light[..., 1, :, :] * strengths
    straight[..., 0, :] *= SUN_SHOWN
    if tile.surface.name != "floor":
        # Walls are smooth, so what's left of the bake's noise can be blurred.
        return soften(straight.sum(-2), 0.7) + soften(bounced.sum(-2), WALL_SOFTNESS)
    if not tile.name.startswith("cloth"):
        return straight.sum(-2) + soften(bounced.sum(-2), 1.0)
    # The cloth. In a white room light comes from everywhere, and flattens the
    # folds. So how light a place is comes from the bake; the folds are drawn
    # as the hall's light, from behind, would show them, as it does in the
    # Vine. The hem is left bright, so its edge is clear against the boards.
    sun, sky = straight[..., 0, :], straight[..., 1:, :].sum(-2) + soften(bounced.sum(-2), 1.0)
    baked = brightness(straight[..., 1:, :].sum(-2)) + 1e-4
    hollows = np.clip(blur(baked, 0.5) / blur(baked, 5.0), 0.4, 1.5)
    from_hem = distance_to(cloth_front_edge(), *tile.grid())[0]
    folds = 1 + (hollows * fold_shading(tile, field) - 1) * np.clip(from_hem / HEM_WIDTH, 0.15, 1)
    hem = 1 + HEM_LIGHT * np.clip(1 - from_hem / HEM_WIDTH, 0, 1)
    return (sky * CLOTH_LIGHT + sun * CLOTH_SUN) * (folds * hem)[..., None]


def fold_shading(tile, field):
    """How the light from behind falls on the cloth's folds, 1 where it's
    flat, over each texel of a tile."""
    a, b = tile.grid()
    step_a, step_b = (tile.a1 - tile.a0) / (tile.width - 1), (tile.b1 - tile.b0) / (tile.height - 1)
    e = 0.012
    total = np.zeros(a.shape)
    fine = (np.arange(4) + 0.5) / 4 - 0.5
    for i in fine:
        for j in fine:
            x, z = a + i * step_a, b + j * step_b
            nx = (field_at(field, x - e, z) - field_at(field, x + e, z)) / (2 * e)
            nz = (field_at(field, x, z - e) - field_at(field, x, z + e)) / (2 * e)
            facing = (nx * FOLD_LIGHT[0] + FOLD_LIGHT[1] + nz * FOLD_LIGHT[2]) / np.sqrt(nx * nx + 1 + nz * nz)
            total += np.maximum(facing, 0) / FOLD_LIGHT[1]
    return np.clip(total / 16, 0, 1.6) ** FOLD_CONTRAST



def corner_shade(tile):
    """A little more dark where walls and floor meet than the light alone
    gives, wide enough to be a few pixels: in the Vine there's a gap there."""
    surface = tile.surface
    a, b = tile.grid()
    if surface.name == "floor":
        feet = [[(LEFT, NEAR), (LEFT, PARTITION_FRONT), (PARTITION_END, PARTITION_FRONT),
                 (PARTITION_END, PARTITION_BACK)],
                [(RIGHT, NEAR), (RIGHT, RIGHT_WALL_END)], [(-9, FAR), (9, FAR)]]
        gap = np.min([distance_to(foot, a, b)[0] for foot in feet], 0)
    elif surface.name.startswith("plinth"):
        return np.ones(a.shape)
    else:
        gap = b
        if surface.name == "left-wall":
            gap = np.minimum(gap, np.where(b < PARTITION_TOP + 1e-6, a - PARTITION_FRONT, 9))
        elif surface.name == "partition":
            gap = np.minimum(gap, a - LEFT)
    return 1 - CORNER_DARK * np.exp(-np.maximum(gap, 0) / CORNER_REACH)


def agree_along_edges(tiles, images):
    """Tiles side by side, the same size, get the same texels where they meet."""
    for i, s in enumerate(tiles):
        for j, t in enumerate(tiles):
            if s.surface is not t.surface or (s.name.split("-")[0], s.height) != (t.name.split("-")[0], t.height):
                continue
            if s.a1 == t.a0 and (s.b0, s.b1) == (t.b0, t.b1):
                images[i][:, -1] = images[j][:, 0] = (images[i][:, -1] + images[j][:, 0]) / 2


def bake(surfaces, cut, samples):
    """Everything's light: for each tile an image of it, and for the vertices
    of the parts with no texture, one each."""
    field = cloth_heights()
    scene = light_scene(field)
    tiles = [t for s in surfaces for t in s.tiles]
    light = {}
    for tile in tiles:
        start = time.time()
        light[tile.name] = bake_tile(tile, scene, samples)
        print(f"  {tile.name}: {tile.width}x{tile.height}, {time.time() - start:.1f} s", flush=True)
    for surface, (points, parts) in zip(surfaces, cut):
        for part, triangles in parts.items():
            if part == "scrap" or not surface.tiles:
                used = sorted({k for t in triangles for k in t})
                # A little in from the edges, where the light is the surface's own.
                middle = np.mean(points[used], 0)
                at = points[used] + (middle - points[used]) * 0.06
                if surface.name == "floor":
                    out = light_floor(at.copy(), 0.03, 0.03, samples * 8, np.array(CLOTH), *scene)
                else:
                    where = np.array([surface.place(*p) for p in at])
                    nudge_a = np.array(surface.place(0.04, 0)) - np.array(surface.place(0, 0))
                    nudge_b = np.array(surface.place(0, 0.04)) - np.array(surface.place(0, 0))
                    out = light_walls(where, surface.normal, nudge_a, nudge_b, samples * 8, not surface.sunlit, *scene)
                light[f"{surface.name}/{part}"] = out
    light["field"] = field
    return light


# ---------------------------------------------------------------------------
# 6. The parts, coloured.


def make_parts(surfaces, cut, light):
    """Each part of the scene, ready to write: its name, positions, colours
    (sRGB, 0 to 1), texture coordinates and texture, if it has one, and its
    triangles. The background's parts, in order, then the rest."""
    tiles = {t.name: t for s in surfaces for t in s.tiles}
    names = list(tiles)
    lit = [add_up(tiles[n], light[n], light["field"]) * paint_on(tiles[n]) for n in names]
    agree_along_edges([tiles[n] for n in names], lit)
    lit = dict(zip(names, lit))
    shown = {n: to_screen(lit[n] * corner_shade(tiles[n])[..., None]) for n in names}
    # The brightest each surface's textures go to: a white texel is that.
    top = {}
    for n in names:
        group = n.split("-")[0] + tiles[n].surface.name
        top[group] = max(top.get(group, 0), float(shown[n].max()))

    parts = []
    # The sunlight on the walls: what's on the far wall, and what's nearer.
    sunlight = {name: {"name": name, "positions": [], "colours": [], "uv": None, "texture": None, "shade_colour": None,
                       "triangles": []} for name in ("sunlight-far", "sunlight-near")}
    for surface, (points, pieces) in zip(surfaces, cut):
        for part, triangles in pieces.items():
            used = sorted({k for t in triangles for k in t})
            number = {k: i for i, k in enumerate(used)}
            a, b = points[used, 0], points[used, 1]
            positions = np.array([surface.place(*p) for p in points[used]])
            if surface.name == "floor":
                positions[:, 1] = field_at(light["field"], a, b)
                edge = np.minimum(distance_to(surface.outline + surface.outline[:1], a, b)[0],
                                  distance_to(PLINTH_FOOT + PLINTH_FOOT[:1], a, b)[0]) < 1e-6
                positions[edge, 1] = 0.0
            uv = texture = shade_colour = None
            if part in tiles:
                tile = tiles[part]
                high = top[part.split("-")[0] + surface.name]
                texture = np.round(shown[part].max(-1) / high * 255).astype(np.uint8)
                hue = tile.look_up(soften(shown[part], 1.2), a, b)
                if surface.name == "floor":
                    # Its sunlight falls across the triangles, so one tint for
                    # all of it: a vertex of another here and there would show.
                    hue = np.tile(FLOOR_TINTS[part.split("-")[0]], (len(a), 1))
                colours = hue / hue.max(-1, keepdims=True) * high
                if part.startswith("cloth"):
                    shade_colour = CLOTH_SHADE_COLOUR
                    colours = np.tile(np.array(CLOTH_SUN_COLOUR) * high, (len(a), 1))
                    wanted = shown[part].max(-1) * brightness(np.array(FLOOR_TINTS["cloth"]))
                    dark, light_end = brightness(np.array(shade_colour)), brightness(colours[0])
                    blend = np.clip((wanted - dark) / (light_end - dark), 0, 1)
                    texture = np.round(blend * 255).astype(np.uint8)
                uv = np.stack(tile.uv(a, b), -1)
            else:
                key = f"{surface.name}/{part}"
                if key in light:
                    shade = (light[key] * np.array([SUN_LIGHT, *SKY_LIGHTS])).sum((-3, -2))
                    shade = shade * np.array(surface.paint)
                else:
                    shade = np.array([next(t.look_up(lit[t.name], p, q) for t in surface.tiles if t.covers(p, q))
                                      for p, q in zip(a, b)])
                if surface.sunlit:
                    sun = np.array([sunlight_at(p, surface.sunlit) for p in positions])
                    straight = SUN_SHOWN * np.array(SUN_LIGHT) * max(0.0, float(SUN @ surface.normal))
                    shade = shade + sun[:, None] * straight * np.array(surface.paint)
                colours = to_screen(shade)
                if part == "scrap":
                    colours[:] = 1.15 * colours.max() * np.array(PINK_TINT)
            made = [tuple(number[k] for k in t) for t in triangles]
            if part == "sunlight":
                patch = sunlight["sunlight-far" if surface.name == "far-wall" else "sunlight-near"]
                offset = len(patch["positions"])
                patch["positions"] += list(positions)
                patch["colours"] += list(colours)
                patch["triangles"] += [tuple(k + offset for k in t) for t in made]
                continue
            parts.append({"name": part, "positions": positions, "colours": colours, "uv": uv,
                          "texture": texture, "shade_colour": shade_colour, "triangles": made})
    parts += sunlight.values()
    behind = {p["name"]: p for p in parts if p["name"] in BACKGROUND}
    return [behind[name] for name in BACKGROUND], [p for p in parts if p["name"] not in BACKGROUND]


# ---------------------------------------------------------------------------
# 7. The .glb.


def grey_png(texels):
    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
    height, width = texels.shape
    rows = b"".join(b"\0" + row.tobytes() for row in texels)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows, 9)) + chunk(b"IEND", b""))


def turned_and_tipped(yaw, pitch):
    """A rotation as glTF has it (x, y, z, w): about X by pitch, then about Y by yaw."""
    sy, cy, sp, cp = math.sin(yaw / 2), math.cos(yaw / 2), math.sin(pitch / 2), math.cos(pitch / 2)
    return [sp * cy, cp * sy, -sp * sy, cp * cy]


def read_canopy():
    """The canopy's vertices from umbrella.glb: for each attribute, its bytes
    as they are there (three floats a vertex)."""
    data = UMBRELLA_FILE.read_bytes()
    length, = struct.unpack_from("<I", data, 12)
    gltf, binary = json.loads(data[20:20 + length]), data[20 + length + 8:]
    primitive, = gltf["meshes"][0]["primitives"]
    canopy = {}
    for name in ("POSITION", "NORMAL", "COLOR_0"):
        accessor = gltf["accessors"][primitive["attributes"][name]]
        start = gltf["bufferViews"][accessor["bufferView"]]["byteOffset"]
        canopy[name] = np.frombuffer(binary, np.float32, 3 * accessor["count"], start).reshape(-1, 3)
    return canopy


def write_glb(background, parts, canopy, path):
    blob = bytearray()
    gltf = {"asset": {"version": "2.0", "generator": "gallery.py"}, "scene": 0,
            "scenes": [{"name": "gallery", "nodes": [], "extras": {"background": "8c8f94", **UMBRELLA_LIGHT}}],
            "nodes": [], "meshes": [], "materials": [], "accessors": [], "bufferViews": [],
            "textures": [], "images": [],
            "samplers": [{"magFilter": 9729, "minFilter": 9729, "wrapS": 33071, "wrapT": 33071}]}

    def view(data, target=None):
        while len(blob) % 4:
            blob.append(0)
        entry = {"buffer": 0, "byteOffset": len(blob), "byteLength": len(data)}
        if target:
            entry["target"] = target
        blob.extend(data)
        gltf["bufferViews"].append(entry)
        return len(gltf["bufferViews"]) - 1

    def accessor(array, kind, component, target):
        entry = {"bufferView": view(array.tobytes(), target), "componentType": component,
                 "count": len(array), "type": kind}
        if kind == "VEC3" and target == 34962:
            entry["min"], entry["max"] = array.min(0).tolist(), array.max(0).tolist()
        gltf["accessors"].append(entry)
        return len(gltf["accessors"]) - 1

    def node(entry, parent=None):
        gltf["nodes"].append(entry)
        siblings = gltf["scenes"][0]["nodes"] if parent is None else parent["children"]
        siblings.append(len(gltf["nodes"]) - 1)
        return entry

    room = node({"name": "room", "extras": {"background": True}, "children": []})
    plain = None
    for part in background + parts:
        attributes = {"POSITION": accessor(np.array(part["positions"], np.float32), "VEC3", 5126, 34962),
                      "COLOR_0": accessor(to_linear(np.array(part["colours"])).astype(np.float32), "VEC3", 5126, 34962)}
        if part["texture"] is not None:
            attributes["TEXCOORD_0"] = accessor(np.array(part["uv"], np.float32), "VEC2", 5126, 34962)
            image = view(grey_png(part["texture"]))
            gltf["images"].append({"name": part["name"], "mimeType": "image/png", "bufferView": image})
            gltf["textures"].append({"source": len(gltf["images"]) - 1, "sampler": 0})
            gltf["materials"].append({"name": part["name"], "pbrMetallicRoughness": {
                "baseColorTexture": {"index": len(gltf["textures"]) - 1}, "metallicFactor": 0, "roughnessFactor": 1}})
            if part["shade_colour"] is not None:
                shade = "".join(f"{round(c * 255):02x}" for c in part["shade_colour"])
                gltf["materials"][-1]["extras"] = {"shade_colour": shade}
            material = len(gltf["materials"]) - 1
        else:
            if plain is None:
                gltf["materials"].append({"name": "plain", "pbrMetallicRoughness": {
                    "metallicFactor": 0, "roughnessFactor": 1}})
                plain = len(gltf["materials"]) - 1
            material = plain
        indices = accessor(np.array(part["triangles"], np.uint16).ravel(), "SCALAR", 5123, 34963)
        gltf["meshes"].append({"name": part["name"], "primitives": [
            {"attributes": attributes, "indices": indices, "material": material, "mode": 4}]})
        node({"name": part["name"], "mesh": len(gltf["meshes"]) - 1}, room if part["name"] in BACKGROUND else None)

    gltf["cameras"] = [{"type": "perspective", "perspective": {
        "yfov": math.radians(CAMERA_YFOV), "aspectRatio": 1.3333, "znear": 0.3, "zfar": 20.0}}]
    node({"name": "camera", "camera": 0, "translation": list(CAMERA),
          "rotation": turned_and_tipped(math.radians(CAMERA_YAW), -math.radians(CAMERA_PITCH))})
    # The umbrella: a node that faces the camera and turns about its own Z, and
    # the canopy under it, lit. The camera drifts round the same place.
    centre = [0, UMBRELLA_Y, 0]
    x, y, z = np.array(CAMERA) - centre
    spin = node({"name": "canopy-spin", "translation": centre,
                 "rotation": turned_and_tipped(math.atan2(x, z), -math.atan2(y, math.hypot(x, z))),
                 "extras": {"behaviors": [{"kind": "spin", "seconds": UMBRELLA_SPIN_SECONDS}]}, "children": []})
    attributes = {name: accessor(values, "VEC3", 5126, 34962) for name, values in canopy.items()}
    in_order = accessor(np.arange(len(canopy["POSITION"]), dtype=np.uint16), "SCALAR", 5123, 34963)
    gltf["meshes"].append({"name": "canopy", "primitives": [
        {"attributes": attributes, "indices": in_order, "material": plain, "mode": 4}]})
    node({"name": "canopy", "mesh": len(gltf["meshes"]) - 1, "scale": [UMBRELLA_SIZE] * 3,
          "extras": {"lit": True}}, spin)
    node({"name": "focus", "translation": centre})

    while len(blob) % 4:
        blob.append(0)
    gltf["buffers"] = [{"byteLength": len(blob)}]
    text = json.dumps(gltf, separators=(",", ":")).encode()
    text += b" " * (-len(text) % 4)
    with open(path, "wb") as f:
        f.write(struct.pack("<III", 0x46546C67, 2, 12 + 8 + len(text) + 8 + len(blob)))
        f.write(struct.pack("<II", len(text), 0x4E4F534A) + text)
        f.write(struct.pack("<II", len(blob), 0x004E4942) + bytes(blob))


def main():
    names = [a for a in sys.argv[1:] if not a.startswith("--")]
    out = names[0] if names else "gallery.glb"
    samples = 192 if "--quick" in sys.argv else 2048
    canopy = read_canopy()
    surfaces = make_walls()
    surfaces.insert(5, make_floor())
    cut = weld(surfaces)
    count = sum(len(t) for _, parts in cut for t in parts.values()) + len(canopy["POSITION"]) // 3
    print(f"gallery: {count} triangles; baking with {samples} samples a texel")
    light = bake(surfaces, cut, samples)
    background, parts = make_parts(surfaces, cut, light)
    write_glb(background, parts, canopy, out)
    print(f"gallery: wrote {out}: {len(background + parts)} parts and the umbrella, "
          f"{sum(p['texture'] is not None for p in background + parts)} textures")


if __name__ == "__main__":
    main()
