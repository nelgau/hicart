#!/usr/bin/env python3
"""The jacket head: writes scene.glb, a scene for the N64 title screen.

    python3 jacket.py [OUT.glb] [--keep-hidden]

A wide-eyed bald head inside a patterned hooded jacket, both fists pulling
the collar open, lit from the front by a red screen in the dark, his shadow
thrown up the wall behind him. Everything is made here, from numbers: the
head's points were placed by hand over the photo, the cloth is one grid a
side with the sleeves grown out of it, the textures are painted, and the
light is baked into the vertex colours (and, on the wall, a texture).

What the camera can never see is thrown away at the end, since the cart
draws (and pays for) every triangle in the file, whichever way it faces.
--keep-hidden keeps it all, for looking at him from behind.

Units: 1 is 100 pixels of the photo. They go into the file as metres. +Y is
up, +Z is out of his face. "side" is +1 for his left (the right of the
picture) and -1 for his right.

Needs: pip install numpy scipy opencv-python-headless pillow
Same numbers in, same file out."""

import io
import json
import math
import struct
import sys

import cv2
import numpy as np
from PIL import Image
from scipy.interpolate import CubicSpline, PchipInterpolator
from scipy.sparse import lil_matrix
from scipy.sparse.linalg import splu
from scipy.spatial import Delaunay

# ---------------------------------------------------------------------------
# The numbers most worth changing

CHECK = 0.235                   # one diamond of the print, corner to corner

# The camera: as the first viewer opened.
CAMERA_YAW, CAMERA_PITCH = 0.35, 0.05       # radians
CAMERA_DISTANCE = 14.4
CAMERA_TARGET = np.array([0.0, -0.35, 0.0])  # and what the title's drift turns round
CAMERA_FOV = 34.0                           # degrees, top to bottom

# The drawstring's sway, from side to side as the camera sees it.
SWAY_DEGREES, SWAY_SECONDS = 5.7, 3.3

# Looking around, as the first viewer did (NOTE.md, "For when the eyes
# move"; added by the title's Claude, 2026-12-27): somewhere new every 3.4 s
# (1.7 until 2026-12-28: the speed of a look was right, but he looked
# somewhere new too often, Nelson),
# got to quickly (the viewer covered 35% of what was left each frame, at 30
# a second: two thirds of the way in 0.08 s), then held; the eyes about 11
# degrees from side to side and 9 up and down; the head the same way, about
# 4, and slower, turning after them. The same seed, so they look together;
# the eyes sit in the head, so they add to its turn.
EYES_LOOK = {"kind": "look", "across": 11.0, "up": 9.0, "seconds": 3.4, "ease": 0.08, "seed": 1}
HEAD_LOOK = {"kind": "look", "across": 4.0, "up": 3.0, "seconds": 3.4, "ease": 0.25, "seed": 1}

BACKGROUND = "0d0a0f"


# ---------------------------------------------------------------------------
# Small maths


def vec(*v):
    return np.array(v, float)


def unit(v):
    return v / np.linalg.norm(v)


def mix(a, b, t):
    return a + (b - a) * t


def ramp(start, end, x):
    """0 at start, 1 at end, eased at both (start may be the larger)."""
    t = np.clip((np.asarray(x, float) - start) / (end - start), 0, 1)
    return t * t * (3 - 2 * t)


def without(v, axis):
    """v, less the part of it that runs along axis (a unit vector)."""
    return v - axis * (v @ axis)


# ---------------------------------------------------------------------------
# A surface being built


class Mesh:
    """Points, each with a colour (sRGB, 0 to 1) and a texture coordinate,
    and triangles between them."""

    def __init__(self, material):
        self.material = material
        self.points = []
        self.colours = []
        self.uvs = []
        self.triangles = []

    def add(self, point, colour, uv=(0.0, 0.0)):
        self.points.append(np.asarray(point, float))
        self.colours.append(np.clip(np.asarray(colour, float), 0, 1))
        self.uvs.append((float(uv[0]), float(uv[1])))
        return len(self.points) - 1

    def corners(self, triangle):
        return [self.points[i] for i in triangle]


def facing(points, triangle):
    """The way a triangle faces, as long as twice its area."""
    a, b, c = (points[i] for i in triangle)
    return np.cross(b - a, c - a)


def turned_to_face(points, triangle, direction):
    """The triangle, its corners put in the order that makes it face direction."""
    return triangle if facing(points, triangle) @ direction > 0 else triangle[::-1]


def smooth_normals(points, triangles):
    """A normal at each point, blended over the triangles that meet there
    (points in the same place count as one)."""
    points, triangles = np.array(points), np.array(triangles)
    _, place = np.unique(np.round(points / 1e-4).astype(int), axis=0, return_inverse=True)
    place = place.ravel()
    a, b, c = (points[triangles[:, k]] for k in range(3))
    face = np.cross(b - a, c - a)
    total = np.zeros((place.max() + 1, 3))
    for k in range(3):
        np.add.at(total, place[triangles[:, k]], face)
    normals = total[place]
    return normals / np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-9)


# ---------------------------------------------------------------------------
# The light: a red screen's glow, just below the lens, dying away toward his
# crown and the back of the jacket.


def glow_on_skin(point, normal):
    x, y, z = point
    from_screen = unit(vec(0.10, -0.22, 1.0))
    facing_it = max(0, normal @ from_screen)
    amount = 0.16 + 0.95 * facing_it ** 1.25
    amount *= mix(1, 0.20, ramp(0.55, 2.05, y))                             # toward the crown
    amount *= mix(1, 0.62 if x > 0 else 0.22, ramp(0.95, 1.6, abs(x)))      # toward the temples
    amount *= mix(1, 0.25, ramp(0.6, -0.4, z))                              # round the back

    shadow, lit, hot = vec(0.30, 0.085, 0.125), vec(0.73, 0.31, 0.37), vec(0.98, 0.62, 0.66)
    colour = mix(shadow, lit, np.clip(amount, 0, 1)) * np.clip(0.30 + amount, 0, 1.05)
    colour = mix(colour, hot, 0.75 * ramp(0.86, 1.0, normal @ from_screen) * ramp(0.1, -0.65, y))
    colour = colour + vec(0.05, 0.03, 0.10) * ramp(0.5, 1.5, -x) * facing_it    # a cool edge
    colour = colour + vec(0.10, 0.06, 0.05) * ramp(0.5, 1.5, x) * facing_it     # a warm one
    return np.clip(colour, 0, 1)


def glow_on_cloth(point, normal, fold):
    x, y, z = point
    facing_it = max(0, normal @ unit(vec(0.05, 0.25, 1.0)))
    amount = 0.30 + 0.72 * facing_it + fold * 2.4
    amount *= mix(1, 0.62, ramp(-2.3, -3.0, y))     # toward the hem
    amount *= mix(1, 0.45, ramp(0.3, -1.2, z))      # round the back
    amount *= mix(1, 0.72, ramp(1.2, 2.8, y))       # toward the top of the hood
    amount = np.clip(amount, 0.10, 1) * 0.85 + 0.15
    cool = vec(0.02, 0.0, 0.05) * (x < 0) * (1 - facing_it)
    return np.clip(vec(0.90, 0.97, 1.0) * amount + cool, 0, 1)


def glow_on_fist(normal, side):
    amount = 0.22 + 0.80 * max(0, normal @ unit(vec(-0.45 * side, -0.05, 0.9)))
    colour = mix(vec(0.30, 0.085, 0.125), vec(0.86, 0.40, 0.43), np.clip(amount, 0, 1))
    return colour * np.clip(0.40 + amount, 0, 1)


def glow_on_zipper(point, normal):
    return np.clip(vec(1, 0.95, 1) * mix(0.55, 1, max(0, normal[2])) * mix(1, 0.45, ramp(1.0, 2.6, point[1])), 0, 1)


# ---------------------------------------------------------------------------
# The head
#
# Its left half, placed by hand over the photo; the right mirrors it. x and y
# are the photo's, from the middle of his face at the height of his eyes.

HEAD_OFFSET = vec(0, 0.10, 0.16)        # where the head sits in the hood

EYE = (0.64, 0.0)                       # the middle of the eye
LID_CURVE_R, LID_CURVE_Z = 0.44, 1.07   # the ball the lids are shaped over
LID_LIFT = 0.035                        # and how far off it they stand

# Round the eye's opening, from its inner corner over the top, from its middle.
LID = [(-0.355, -0.050), (-0.250, 0.138), (-0.092, 0.240), (0.092, 0.244), (0.256, 0.156),
       (0.362, 0.000), (0.248, -0.150), (0.092, -0.226), (-0.092, -0.228), (-0.248, -0.158)]
LID_CREASE = [(-0.430, -0.085), (-0.312, 0.180), (-0.110, 0.305), (0.110, 0.311), (0.325, 0.212),
              (0.450, 0.005), (0.315, -0.208), (0.110, -0.298), (-0.110, -0.301), (-0.315, -0.223)]

# x, y, and how far it stands off the skull.
SOCKET = [(0.205, 0.22, -0.07), (0.40, 0.375, 0.05), (0.70, 0.425, 0.09), (1.02, 0.36, 0.05), (1.20, 0.05, -0.02),
          (1.09, -0.26, 0.02), (0.82, -0.42, 0.06), (0.55, -0.46, 0.04), (0.33, -0.32, -0.06)]
FACE = [(0.0, 0.66, 0.03), (0.42, 0.72, 0.03), (0.90, 0.74, 0.0), (1.30, 0.48, -0.02),
        (0.64, -0.66, 0.10), (1.04, -0.58, 0.12), (1.34, -0.28, 0.04),
        (0.62, -1.00, 0.12), (1.02, -0.98, 0.08), (0.0, -1.38, 0.30), (0.40, -1.40, 0.24), (0.85, -1.42, 0.08)]

# x, y, z; and where to place it when joining points up into triangles (the
# nose overhangs the lip, so there its underside is laid out flat).
NOSE = {
    "between the brows": (0, 0.27, 1.69, 0, 0.27),
    "bridge, top": (0, 0.03, 1.64, 0, 0.03),
    "bridge, middle": (0, -0.26, 1.83, 0, -0.26),
    "bridge, low": (0, -0.56, 1.99, 0, -0.56),
    "tip, top": (0, -0.80, 2.17, 0, -0.80),
    "tip": (0, -0.985, 2.19, 0, -0.96),
    "between the nostrils": (0, -1.095, 1.84, 0, -1.12),
    "lip": (0, -1.20, 1.68, 0, -1.24),
    "ridge, top": (0.120, 0.03, 1.58, 0.120, 0.03),
    "ridge, middle": (0.145, -0.26, 1.76, 0.145, -0.26),
    "ridge, low": (0.140, -0.56, 1.91, 0.140, -0.56),
    "tip's side, top": (0.200, -0.82, 2.06, 0.200, -0.82),
    "tip's side": (0.175, -1.01, 2.08, 0.175, -0.97),
    "side, by the eye": (0.235, -0.04, 1.38, 0.235, -0.04),
    "side, middle": (0.29, -0.32, 1.49, 0.29, -0.32),
    "side, low": (0.33, -0.60, 1.56, 0.33, -0.60),
    "wing, top": (0.37, -0.73, 1.70, 0.37, -0.75),
    "wing": (0.475, -0.90, 1.62, 0.475, -0.90),
    "wing, front": (0.345, -0.89, 1.88, 0.32, -0.89),
    "wing, under": (0.375, -1.06, 1.66, 0.39, -1.06),
    "nostril": (0.20, -1.075, 1.82, 0.20, -1.07),
    "lip's side": (0.26, -1.20, 1.60, 0.26, -1.24),
}

# How much light reaches the hollows (under 1) and what stands proud (over).
HOLLOWS = {
    "side, by the eye": 0.52, "side, middle": 0.50, "side, low": 0.66, "ridge, top": 0.66,
    "wing, under": 0.60, "lip's side": 0.60, "nostril": 0.38, "between the nostrils": 0.38,
    "wing": 0.84, "lip": 0.78,
    "tip, top": 1.22, "tip's side, top": 1.22, "tip": 1.18, "tip's side": 1.18,
}

SKULL_Y, SKULL_DEPTH, SKULL_UP, SKULL_DOWN = 0.35, 1.62, 2.0, 2.3


def skull_width(y):
    return np.interp(y, [-2.2, -1.7, -1.2, -0.6, 0, 0.5, 3], [0.80, 1.10, 1.38, 1.62, 1.72, 1.76, 1.76])


def skull_height(y):
    return SKULL_UP if y > SKULL_Y else SKULL_DOWN


def skull_z(x, y):
    """How far forward the skull is, seen straight on at (x, y)."""
    out = (x / skull_width(y)) ** 2 + ((y - SKULL_Y) / skull_height(y)) ** 2
    return SKULL_DEPTH * max(1 - out, 0) ** 0.425


def skull_point(angle, around):
    """The skull's point so far round from straight ahead, that way."""
    dx, dy, dz = math.sin(angle) * math.cos(around), math.sin(angle) * math.sin(around), math.cos(angle)
    y = SKULL_Y + (SKULL_UP if dy > 0 else SKULL_DOWN) * dy
    if dy > 0:      # a rounder, fuller crown
        dx = np.sign(dx) * min(abs(dx) * (1 + 0.16 * dy * dy * (1 - abs(dx))), 1)
    return vec(skull_width(y) * dx, y, SKULL_DEPTH * np.sign(dz) * abs(dz) ** 0.85)


def laid_flat(x, y):
    """Where a point of the face goes when the skull is laid out flat."""
    dx, dy = x / skull_width(y), (y - SKULL_Y) / skull_height(y)
    out = math.hypot(dx, dy)
    angle = math.asin(min(out, 1))
    return (angle * dx / out, angle * dy / out) if out > 1e-6 else (0, 0)


def lid_curve_z(x, y):
    return LID_CURVE_Z + math.sqrt(max(LID_CURVE_R ** 2 - (x - EYE[0]) ** 2 - (y - EYE[1]) ** 2, 0))


def is_inside(point, outline):
    inside, j = False, len(outline) - 1
    for i in range(len(outline)):
        (xi, yi), (xj, yj) = outline[i], outline[j]
        if (yi > point[1]) != (yj > point[1]) and point[0] < (xj - xi) * (point[1] - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


def half_a_head():
    """The left half: its points, what each is, its triangles, and which
    points go round the eye's opening."""
    points, flat, what = [], [], []

    def place(point, laid, name):
        points.append(tuple(map(float, point)))
        flat.append(tuple(map(float, laid)))
        what.append(name)
        return len(points) - 1

    opening = []
    for dx, dy in LID:
        x, y = EYE[0] + dx, EYE[1] + dy
        opening.append(place((x, y, lid_curve_z(x, y) + LID_LIFT), laid_flat(x, y), "lid"))
    for dx, dy in LID_CREASE:
        x, y = EYE[0] + dx, EYE[1] + dy
        z = max(skull_z(x, y) - 0.02, 0)
        z = min(z, 1.50) if dy > 0 else min(z + 0.01, 1.50)
        if dx < -0.2:
            z -= 0.05
        place((x, y, z), laid_flat(x, y), "crease")
    for x, y, off in SOCKET:
        place((x, y, skull_z(x, y) + off), laid_flat(x, y), "socket")
    for x, y, off in FACE:
        place((x, y, skull_z(x, y) + off), laid_flat(x, y), "face")
    for name, (x, y, z, flat_x, flat_y) in NOSE.items():
        place((x, y, z), laid_flat(flat_x, flat_y), name)
    # The rest of the skull in rings, to well round the side of the hood.
    for angle, ways in ((0.62, (62, 90)), (0.98, (22, 45, 68, 90)),
                        (1.38, (-62, -38, -14, 10, 34, 62, 90)), (1.95, (-62, -38, -14, 10, 34, 62, 90))):
        for degrees in ways:
            around = math.radians(degrees)
            place(skull_point(angle, around), (angle * math.cos(around), angle * math.sin(around)), "skull")
    place(skull_point(1.38, -math.pi / 2) * vec(0, 1, 1) + vec(0, 0, 0.25), (0, -1.38), "chin")
    place((0, -1.9, -0.3), (0, -1.95), "under the chin")

    points, flat = np.array(points), np.array(flat)
    triangles = []
    for t in Delaunay(flat).simplices:
        a, b, c = flat[t]
        area = (b - a)[0] * (c - a)[1] - (b - a)[1] * (c - a)[0]
        if abs(area) < 2e-4 or is_inside(flat[t].mean(0), flat[opening]):
            continue
        triangles.append(tuple(t if area > 0 else t[::-1]))
    return points, what, triangles, opening


def hollow(name, point):
    """How much of the light reaches this point of the face."""
    x, y, _ = point
    light = HOLLOWS.get(name, 1.0)
    if name == "crease":
        light *= 0.70 if y > 0 else 0.86
        light *= 0.72 if abs(x) < 0.40 else 1
    if name == "lid":
        light *= 0.62 if y > 0 else 0.92
    if name == "socket" and abs(x) < 0.4:
        light *= 0.72
    return light * mix(1, 0.35, ramp(-1.22, -1.75, y))      # down into the collar


def skin_uv(x, y):
    """The face's texture is one half of it, used for both."""
    return abs(x) / 1.45, (0.78 - y) / 2.10


def make_head():
    half, what, half_triangles, opening = half_a_head()
    points, names, index = [], [], {}
    for side in (1, -1):
        for i, p in enumerate(half):
            if side == -1 and abs(p[0]) < 1e-6:
                index[i, side] = index[i, 1]        # the middle line is shared
                continue
            index[i, side] = len(points)
            points.append(p * vec(side, 1, 1))
            names.append(what[i])
    triangles = []
    for side in (1, -1):
        for t in half_triangles:
            corners = tuple(index[i, side] for i in t)
            triangles.append(corners if side == 1 else corners[::-1])

    head = Mesh("skin")
    for point, name, normal in zip(points, names, smooth_normals(points, triangles)):
        head.add(point + HEAD_OFFSET, glow_on_skin(point, normal) * hollow(name, point), skin_uv(point[0], point[1]))
    head.triangles = triangles
    return head, [half[i] for i in opening]


# ---------------------------------------------------------------------------
# The eyes: each a whole ball behind its lids, turning about its own centre.

BALL_R, BALL_Z = 0.60, 0.8146       # its front sits just behind the lids' edges
BALL_RINGS = (13, 23, 42, 90)       # degrees round from the front, between its two poles
BALL_SIDES = 10
IRIS_SPAN = 0.78                    # how much of the ball the texture covers, across
LASH_INSET = 0.93                   # the lids' inner edge, against their outer


def make_lashes(opening, side):
    """The edge of the lids, turned in toward the ball: dark lashes above,
    a pink rim below. It ends just short of the ball."""
    lashes = Mesh("skin")
    mirror = vec(side, 1, 1)
    outer, inner = [], []
    for x, y, z in opening:
        above = y > EYE[1] + 0.02
        edge, rim = ((0.12, 0.035, 0.05), (0.04, 0.012, 0.02)) if above else ((0.66, 0.27, 0.31), (0.60, 0.30, 0.33))
        ix, iy = EYE[0] + (x - EYE[0]) * LASH_INSET, EYE[1] + (y - EYE[1]) * LASH_INSET
        outer.append(lashes.add(vec(x, y, z) * mirror + HEAD_OFFSET, edge, (0.30, 0.985)))
        inner.append(lashes.add(vec(ix, iy, lid_curve_z(ix, iy) - 0.012) * mirror + HEAD_OFFSET, rim, (0.30, 0.985)))
    for i in range(len(opening)):
        j = (i + 1) % len(opening)
        for t in ((outer[i], inner[i], outer[j]), (outer[j], inner[i], inner[j])):
            lashes.triangles.append(t if side == 1 else t[::-1])
    return lashes


def eye_centre(side):
    return vec(EYE[0] * side, EYE[1], BALL_Z) + HEAD_OFFSET


def make_eye(side):
    """A ball, its points from its own centre. The upper lid's shadow falls
    across the top of it."""
    eye = Mesh("eye")

    def place(x, y, z):
        light = mix(1.0, 0.50, ramp(0.03, 0.25, y)) * mix(1, 0.78, ramp(0.14, 0.38, math.hypot(x, y)))
        return eye.add((x, y, z), vec(1, 0.94, 0.955) * light, (0.5 + x / IRIS_SPAN, 0.5 - y / IRIS_SPAN))

    front = place(0, 0, BALL_R)
    rings = []
    for degrees in BALL_RINGS:
        out, ahead = BALL_R * math.sin(math.radians(degrees)), BALL_R * math.cos(math.radians(degrees))
        turns = [2 * math.pi * (k + 0.5) / BALL_SIDES for k in range(BALL_SIDES)]
        rings.append([place(out * math.cos(a), out * math.sin(a), ahead) for a in turns])
    back = place(0, 0, -BALL_R)

    for k in range(BALL_SIDES):
        n = (k + 1) % BALL_SIDES
        eye.triangles.append((front, rings[0][k], rings[0][n]))
        for near, far in zip(rings[:-1], rings[1:]):
            eye.triangles += [(near[k], far[k], far[n]), (near[k], far[n], near[n])]
        eye.triangles.append((back, rings[-1][n], rings[-1][k]))
    return eye


# ---------------------------------------------------------------------------
# The jacket's cloth
#
# Each half is one grid. Its rows run from the zipper's edge and the rim of
# the hood (0) to the hem (1); its columns from the front (0) round to the
# middle of the back (1).

HALF_ZIPPER = 0.115

# At these columns, the cloth's line from the rim to the hem, through four
# points; between them it's a smooth curve.
SHAPE_COLUMNS = [0, 0.10, 0.22, 0.36, 0.50, 0.66, 0.82, 1.0]
SHAPE_ROWS = [0, 0.27, 0.60, 1.0]
SHAPE = np.array([
    [(HALF_ZIPPER, -1.60, 2.20), (HALF_ZIPPER, -2.00, 2.02), (HALF_ZIPPER, -2.40, 1.74), (HALF_ZIPPER, -2.84, 1.42)],
    [(0.46, -1.28, 2.18), (0.55, -1.78, 2.04), (0.52, -2.30, 1.74), (0.44, -2.86, 1.38)],
    [(1.00, -0.76, 2.02), (1.14, -1.36, 1.88), (1.00, -2.05, 1.55), (0.80, -2.86, 1.18)],
    [(1.70, -0.06, 1.48), (1.80, -0.62, 1.32), (1.62, -1.62, 1.12), (1.17, -2.90, 0.78)],
    [(2.20, 0.62, 0.84), (2.30, -0.16, 0.44), (1.92, -1.42, 0.38), (1.36, -2.92, 0.22)],
    [(2.00, 1.68, 0.76), (2.34, 1.02, -0.16), (1.84, -1.10, -0.55), (1.22, -2.92, -0.38)],
    [(1.24, 2.48, 0.84), (1.80, 2.30, -0.52), (1.42, -0.36, -1.50), (0.78, -2.92, -0.86)],
    [(0, 2.76, 0.90), (0, 3.06, -0.60), (0, 0.10, -1.96), (0, -2.92, -1.06)],
], float)

ROWS = [0, 0.13, 0.28, 0.44, 0.60, 0.74, 0.88, 1.0]
COLUMNS = [0, 0.075, 0.16, 0.25, 0.34, 0.43, 0.52, 0.61, 0.70, 0.80, 0.90, 1.0]

# Where the fists hold it, and how far they pull it: up and out.
GRIP = COLUMNS.index(0.52)
PULL = vec(0.44, 0.28, 0.12)

# The patch of the grid left open for the arm: rows and columns, from, to.
ARMHOLE_ROWS, ARMHOLE_COLUMNS = (2, 4), (5, 7)

# The print's tilt on each half: the photo has the rows level on one side
# and steep on the other.
PRINT_TILT = {1: 8, -1: -62}
TILE_ACROSS, TILE_DOWN = 8, 4       # diamonds in the texture


def cloth_point(row, column):
    """The left half of the cloth, before its folds."""
    line = CubicSpline(SHAPE_ROWS, SHAPE, axis=1)(row)
    x = HALF_ZIPPER if column == 0 else PchipInterpolator(SHAPE_COLUMNS, line[:, 0])(column)
    y = PchipInterpolator(SHAPE_COLUMNS, line[:, 1])(column)
    z = CubicSpline(SHAPE_COLUMNS, line[:, 2], bc_type="natural")(column)
    held = 0.0
    if 0 < column < 1:
        held = np.exp(-((column - COLUMNS[GRIP]) / 0.115) ** 2) * (1 - ramp(-0.05, 0.50, row))
    return vec(x, y, z) + PULL * held


def fold_height(i, j, side):
    """How far a fold lifts the cloth at a point of the grid. The two halves
    fold differently."""
    if j in (0, len(COLUMNS) - 1):
        return 0.0
    row, column = ROWS[i], COLUMNS[j] + (0.13 if side < 0 else 0)
    amount = ramp(0, 0.2, row) * (1 - 0.35 * ramp(0.75, 1, column)) * (0.5 + 0.8 * row)
    return amount * (0.050 * math.sin(column * 21 + row * 5.5) + 0.035 * math.sin(column * 37 - row * 9 + 1.3))


def hang(point):
    """The jacket hangs unevenly: the hem droops to one side, and one wing
    of the collar sits higher."""
    x, y, z = point
    y = y - ramp(-1.9, -2.9, y) * (0.16 * np.tanh(1.4 * x) + 0.05 * np.sin(5 * x) * (abs(x) > 0.2))
    y = y + 0.09 * ramp(0.6, 2.2, x) * ramp(-0.6, 0.6, y)
    return vec(x, y, z)


def flat_grid():
    """The left half's points before folds. The corners of the armhole are
    drawn in, so it's round."""
    rows, columns = np.meshgrid(ROWS, COLUMNS, indexing="ij")
    (top, bottom), (front, back) = ARMHOLE_ROWS, ARMHOLE_COLUMNS
    for i, j, down, along in ((top, front, 0.085, 0.045), (top, back, 0.085, -0.045),
                              (bottom, front, -0.085, 0.045), (bottom, back, -0.085, -0.045),
                              (top, front + 1, 0.02, 0), (bottom, front + 1, -0.02, 0)):
        rows[i, j] += down
        columns[i, j] += along
    return np.array([[cloth_point(r, c) for r, c in zip(rs, cs)] for rs, cs in zip(rows, columns)])


def folded_grid(flat, side):
    normals = np.cross(np.gradient(flat, axis=0), np.gradient(flat, axis=1))
    normals /= np.linalg.norm(normals, axis=2, keepdims=True)
    grid = np.zeros_like(flat)
    for i in range(len(ROWS)):
        for j in range(len(COLUMNS)):
            grid[i, j] = hang((flat[i, j] + normals[i, j] * fold_height(i, j, side)) * vec(side, 1, 1))
    return grid


def unwrap(flat):
    """The cloth laid flat with as little stretch as it allows, so the print
    keeps one size all over it. As-rigid-as-possible (Liu et al., 2008): turn
    each triangle to fit best, then place the points to suit them all, over
    and over."""
    rows, columns = flat.shape[:2]
    points = flat.reshape(-1, 3)
    triangles = []
    for i in range(rows - 1):
        for j in range(columns - 1):
            a, b = i * columns + j, (i + 1) * columns + j
            triangles += [(a, b, b + 1), (a, b + 1, a + 1)]
    triangles = np.array(triangles)

    # Each triangle in its own plane, and the cotangent of each of its corners.
    shapes, cotangents = [], []
    for t in triangles:
        corners = points[t] - points[t[0]]
        along = unit(corners[1])
        across = np.cross(unit(np.cross(corners[1], corners[2])), along)
        shape = corners @ np.array([along, across]).T
        shapes.append(shape)
        row = []
        for k in range(3):
            u, v = shape[(k + 1) % 3] - shape[k], shape[(k + 2) % 3] - shape[k]
            row.append(np.clip((u @ v) / abs(u[0] * v[1] - u[1] * v[0]), 0.05, 20))
        cotangents.append(row)

    system = lil_matrix((len(points), len(points)))
    for t, cot in zip(triangles, cotangents):
        for k in range(3):
            i, j = t[(k + 1) % 3], t[(k + 2) % 3]
            system[i, i] += cot[k]
            system[j, j] += cot[k]
            system[i, j] -= cot[k]
            system[j, i] -= cot[k]
    system[0, 0] += 1       # one point held still
    solve = splu(system.tocsc()).solve

    lengths = np.linalg.norm(np.diff(flat[rows // 2], axis=0), axis=1)
    along = np.r_[0, np.cumsum(lengths)]
    laid = np.array([(along[j], -ROWS[i] * 3.2) for i in range(rows) for j in range(columns)])
    for _ in range(300):
        wanted = np.zeros((len(points), 2))
        for t, shape, cot in zip(triangles, shapes, cotangents):
            spread = np.zeros((2, 2))
            for k in range(3):
                i, j = (k + 1) % 3, (k + 2) % 3
                spread += cot[k] * np.outer(laid[t[i]] - laid[t[j]], shape[i] - shape[j])
            u, _, v = np.linalg.svd(spread)
            turn = u @ np.diag([1, np.sign(np.linalg.det(u @ v))]) @ v
            for k in range(3):
                i, j = (k + 1) % 3, (k + 2) % 3
                edge = cot[k] * turn @ (shape[i] - shape[j])
                wanted[t[i]] += edge
                wanted[t[j]] -= edge
        laid = np.c_[solve(wanted[:, 0]), solve(wanted[:, 1])]
    return laid.reshape(rows, columns, 2)


def print_uv(laid, side):
    """The print's coordinates: its rows squared up with the zipper, then
    tilted."""
    laid = laid - laid[0, 0]
    zipper = laid[-1, 0] - laid[0, 0]
    turn = -math.pi / 2 - math.atan2(zipper[1], zipper[0]) + math.radians(PRINT_TILT[side])
    c, s = math.cos(turn), math.sin(turn)
    laid = laid @ np.array([[c, -s], [s, c]]).T
    return np.stack([laid[..., 0] * side / CHECK / TILE_ACROSS, -laid[..., 1] / CHECK / TILE_DOWN], -1)


class Half:
    """One half of the jacket: its grid of points, the way each faces, and
    where its arm comes out."""

    def __init__(self, flat, laid, side):
        self.side = side
        self.grid = folded_grid(flat, side)
        rows, columns = len(ROWS), len(COLUMNS)

        def at(i, j):
            return i * columns + j

        cloth = Mesh("cloth")
        for i in range(rows - 1):
            for j in range(columns - 1):
                if ARMHOLE_ROWS[0] <= i < ARMHOLE_ROWS[1] and ARMHOLE_COLUMNS[0] <= j < ARMHOLE_COLUMNS[1]:
                    continue
                a, b, c, d = at(i, j), at(i + 1, j), at(i + 1, j + 1), at(i, j + 1)
                # Split along the shorter diagonal.
                one = np.linalg.norm(self.grid[i, j] - self.grid[i + 1, j + 1])
                other = np.linalg.norm(self.grid[i + 1, j] - self.grid[i, j + 1])
                pair = [(a, b, c), (a, c, d)] if one < other else [(a, b, d), (b, c, d)]
                cloth.triangles += [t if side > 0 else t[::-1] for t in pair]

        normals = smooth_normals(self.grid.reshape(-1, 3), cloth.triangles).reshape(rows, columns, 3)
        normals[:, -1, 0] = 0       # the halves agree down the middle of the back
        normals[:, -1] /= np.linalg.norm(normals[:, -1], axis=1, keepdims=True)
        self.normals = normals

        uv = print_uv(laid, side)
        for i in range(rows):
            for j in range(columns):
                colour = glow_on_cloth(self.grid[i, j], normals[i, j], fold_height(i, j, side))
                cloth.add(self.grid[i, j], colour, uv[i, j])
        # The fist's shadow on the cloth under it.
        for i, j, light in ((0, GRIP, 0.62), (1, GRIP, 0.72), (1, GRIP + 1, 0.85), (1, GRIP - 1, 0.80), (0, GRIP - 1, 0.88)):
            cloth.colours[at(i, j)] = cloth.colours[at(i, j)] * light
        self.cloth = cloth

    @property
    def rim(self):
        """The cloth's edge: up beside the zipper, and round the hood."""
        return self.grid[0]

    @property
    def zipper_edge(self):
        """The cloth's edge beside the closed zipper, down to the hem."""
        return self.grid[:, 0]

    @property
    def hem(self):
        return self.grid[-1]

    def armhole(self):
        """The points round the armhole, in order."""
        (top, bottom), (front, back) = ARMHOLE_ROWS, ARMHOLE_COLUMNS
        round_it = [(top, j) for j in range(front, back + 1)]
        round_it += [(i, back) for i in range(top + 1, bottom + 1)]
        round_it += [(bottom, j) for j in range(back - 1, front - 1, -1)]
        round_it += [(i, front) for i in range(bottom - 1, top, -1)]
        return np.array([self.grid[i, j] for i, j in round_it])


# ---------------------------------------------------------------------------
# The sleeves: grown out of the armholes, so they share the cloth's own
# points, bent at the elbow and up to the wrist.

SLEEVE_R = 0.46
# Each ring's middle, for his left arm, and its size. The first is measured
# from the middle of the armhole.
SHOULDER = (vec(0.30, -0.14, 0.06), 1.0)
ARM = [(vec(2.86, -1.36, 0.24), 0.94), (vec(3.38, -1.30, 0.50), 0.92),
       (vec(3.42, -0.52, 0.76), 0.92), (vec(3.12, 0.24, 0.86), 0.90)]


class Sleeve:
    def __init__(self, half):
        side = half.side
        mirror = vec(side, 1, 1)
        hole = half.armhole()
        around = len(hole)
        middles = [hole.mean(0), hole.mean(0) + SHOULDER[0] * mirror] + [m * mirror for m, _ in ARM]
        sizes = [None, SHOULDER[1]] + [size for _, size in ARM]
        rings = [hole]
        for k in range(1, len(middles)):
            along = unit(middles[min(k + 1, len(middles) - 1)] - middles[k - 1])
            if k == 1:
                up = unit(without(vec(0, 0, 1), along))
                across = np.cross(up, along)
                spokes = hole - middles[0]
                turns = np.unwrap(np.arctan2(spokes @ up, spokes @ across))
                way = np.sign(turns[-1] - turns[0])
                even = turns.mean() + way * 2 * np.pi * (np.arange(around) - (around - 1) / 2) / around
                turns = mix(turns, even, 0.6)       # part of the way from the hole's shape to a circle
            else:
                up = unit(without(up, along))       # carried down the arm, so it never twists
                across = np.cross(up, along)
                turns = even
            radius = SLEEVE_R * sizes[k] * (1 + 0.06 * np.sin(3 * turns + k * 1.7))
            rings.append(middles[k] + np.outer(radius * np.cos(turns), across) + np.outer(radius * np.sin(turns), up))
        self.wrist = middles[-1]
        self.along = unit(middles[-1] - middles[-2])

        # Each ring's first point comes twice, for the print to wrap round.
        points = [p for ring in rings for p in list(ring) + [ring[0]]]
        triangles = []
        for k in range(len(rings) - 1):
            for q in range(around):
                a = k * (around + 1) + q
                b = a + around + 1
                triangles += [(a, a + 1, b + 1), (a, b + 1, b)]
        outward = 0
        for t in triangles:
            middle = np.mean([points[i] for i in t], axis=0)
            nearest = min(middles, key=lambda m: np.linalg.norm(middle - m))
            outward += facing(points, t) @ (middle - nearest)
        if outward < 0:
            triangles = [t[::-1] for t in triangles]

        cloth = Mesh("cloth")
        normals = smooth_normals(points, triangles)
        first_length = np.linalg.norm(middles[1] - middles[0])
        length = 0
        for k in range(len(rings)):
            if k:
                length += np.linalg.norm(middles[k] - middles[k - 1])
            for q in range(around + 1):
                i = k * (around + 1) + q
                colour = glow_on_cloth(points[i], normals[i], 0.03 * math.sin(3 * q + 2 * k))
                down = length if k else first_length - np.linalg.norm(points[i] - points[i + around + 1])
                cloth.add(points[i], np.clip(colour * (1 if k else 0.80) * 0.92, 0, 1),
                          ((q / around - 0.5) * 12 / TILE_ACROSS, 0.5 + down / CHECK / TILE_DOWN))
        cloth.triangles = triangles
        self.cloth = cloth
        self.cuff = self.make_cuff(rings[-1])

    def make_cuff(self, end):
        """Red, turned in, and dark inside round the wrist."""
        cuff = Mesh("plain")
        middle, along, around = self.wrist, self.along, len(end)
        edge = [cuff.add(p, (0.70, 0.08, 0.12)) for p in end]
        lip = [cuff.add(middle + (p - middle) * 0.86 + along * 0.05, (0.52, 0.05, 0.09)) for p in end]
        inside = [cuff.add(middle + (p - middle) * 0.74 - along * 0.16, (0.04, 0.02, 0.05)) for p in end]
        bottom = cuff.add(middle - along * 0.20, (0.015, 0.01, 0.02))
        for q in range(around):
            n = (q + 1) % around
            cuff.triangles += [(edge[q], edge[n], lip[n]), (edge[q], lip[n], lip[q]),
                               (lip[q], lip[n], inside[n]), (lip[q], inside[n], inside[q]),
                               (inside[q], inside[n], bottom)]
        if facing(cuff.points, cuff.triangles[-1]) @ along < 0:
            cuff.triangles = [t[::-1] for t in cuff.triangles]
        return cuff


# ---------------------------------------------------------------------------
# The zipper: its red tapes and its teeth, one strip along the cloth's edge.

ZIP_REPEAT = 0.30                       # the length of zipper in the texture
TAPE_WIDTH, TEETH_WIDTH = 0.095, 0.060
TAPE_SHARE = 0.62                       # where the zipper's shut, the tape's part of its half
TAPE_U, TEETH_U = 0.32, 0.5             # where the tape ends in the texture, and the middle of the teeth


def make_zipper(halves):
    """Its open sides, up the collar and round the hood; then, below the
    slider, shut. Returns it, the teeth's inner edge on each half (the lining
    starts there), and its middle line, down from the slider."""
    zipper = Mesh("zip")
    strips = {}
    for side in (1, -1):
        half = halves[side]
        rim, normals = half.rim, half.normals[0]
        along = np.gradient(rim, axis=0)
        length = 0
        edge, tape, teeth = [], [], []
        for j in range(len(rim)):
            way = unit(along[j])
            inward = without(vec(0, 0.45, 0.2) - rim[j], way)
            inward = unit(inward - normals[j] * (inward @ normals[j]) * 0.75)
            tape_width, teeth_width = TAPE_WIDTH, TEETH_WIDTH
            if j == 0:                  # at the slider the two sides meet
                inward = vec(-side, 0, 0)
                tape_width, teeth_width = HALF_ZIPPER * TAPE_SHARE, HALF_ZIPPER * (1 - TAPE_SHARE)
            if j == len(rim) - 1:       # and at the top of the hood
                inward = unit(inward * vec(0, 1, 1))
            if j:
                length += np.linalg.norm(rim[j] - rim[j - 1])
            colour = glow_on_zipper(rim[j], unit(normals[j] * 0.8 + inward * 0.4))
            tape_end = rim[j] + inward * tape_width + normals[j] * 0.02 * (j > 0)
            teeth_end = tape_end + inward * teeth_width - normals[j] * 0.05 * (j > 0)
            v = length / ZIP_REPEAT
            edge.append(zipper.add(rim[j], colour, (0, v)))
            tape.append(zipper.add(tape_end, colour, (TAPE_U, v)))
            teeth.append(zipper.add(teeth_end, colour * 0.8, (TEETH_U, v)))
        for j in range(len(rim) - 1):
            for a, b in ((edge, tape), (tape, teeth)):
                for t in ((a[j], a[j + 1], b[j + 1]), (a[j], b[j + 1], b[j])):
                    zipper.triangles.append(t if side > 0 else t[::-1])
        strips[side] = (edge, tape, teeth)

    # At the top of the hood the two sides meet: the same points for both.
    for left, right in zip(strips[1], strips[-1]):
        both = (zipper.points[left[-1]] + zipper.points[right[-1]]) / 2
        zipper.points[left[-1]] = zipper.points[right[-1]] = both
    teeth_edges = {side: [zipper.points[i] for i in strips[side][2]] for side in strips}

    # Shut, from the slider down to the hem: one strip between the cloth's edges.
    right, left = halves[-1].zipper_edge, halves[1].zipper_edge
    middle = (left + right) / 2
    length = 0
    rows = []
    for i in range(len(ROWS)):
        if i:
            length += np.linalg.norm(middle[i] - middle[i - 1])
        light = mix(1, 0.8, i / (len(ROWS) - 1))
        colour, v = vec(light, light * 0.96, light), length / ZIP_REPEAT
        rows.append((zipper.add(right[i], colour, (0, v)), zipper.add(left[i], colour, (1, v))))
    for i, ((r0, l0), (r1, l1)) in enumerate(zip(rows[:-1], rows[1:])):
        if i == 0:
            continue
        zipper.triangles += [(r0, r1, l1), (r0, l1, l0)]
    # The top of the shut part meets both open sides, so it has a point where
    # each of their strips begins: none of theirs falls partway along its edge.
    (r0, l0), (r1, l1) = rows[0], rows[1]
    across = [r0]
    (_, tape_right, teeth), (_, tape_left, _) = strips[-1], strips[1]
    for index in (tape_right[0], teeth[0], tape_left[0]):
        point = zipper.points[index]
        u = (point[0] - right[0][0]) / (left[0][0] - right[0][0])
        across.append(zipper.add(point, zipper.colours[r0], (u, 0)))
    across.append(l0)
    zipper.triangles += [(across[0], r1, across[1]), (across[1], r1, across[2]), (across[2], r1, l1),
                         (across[2], l1, across[3]), (across[3], l1, across[4])]
    return zipper, teeth_edges, middle


# ---------------------------------------------------------------------------
# What's dark: inside the hood and collar, and under the hem.

LINING_ROWS = ((0.16, 0.13), (0.42, 0.17), (0.70, 0.20))    # how far in, and how far inside the cloth
LINING_COLUMNS = [0, 1, 3, 5, 7, 8, 9, 11]                  # of the cloth's, the ones it keeps


def make_lining(teeth_edges):
    lining = Mesh("plain")
    last_column = len(COLUMNS) - 1
    for side in (1, -1):
        rows = [teeth_edges[side]]
        for row, inside in LINING_ROWS:
            points = []
            for j, column in enumerate(COLUMNS):
                step = 1e-3
                across = cloth_point(row, min(column + step, 1)) - cloth_point(row, max(column - step, 0))
                down = cloth_point(min(row + step, 1), column) - cloth_point(row - step, column)
                point = cloth_point(row, column) - unit(np.cross(down, across)) * inside
                point[0] = 0 if j in (0, last_column) else point[0] * side
                points.append(hang(point))
            rows.append(points)
        index = []
        for r, points in enumerate(rows):
            colour = mix(vec(0.075, 0.03, 0.055), vec(0.016, 0.010, 0.024), r / 3)
            kept = range(len(COLUMNS)) if r == 0 else LINING_COLUMNS
            index.append({j: lining.add(points[j], colour) for j in kept})

        triangles = []
        for j, k in zip(LINING_COLUMNS[:-1], LINING_COLUMNS[1:]):
            # The first row has all the zipper's points, the rest fewer.
            top, below = index[0], index[1]
            split = (j + k + 1) // 2
            for c in range(j, k):
                first = k - j == 1 or c + 1 <= split
                triangles.append((top[c], top[c + 1], below[j] if first else below[k]))
            triangles.append((top[split] if k - j > 1 else top[k], below[k], below[j]))
            for above, below in ((index[1], index[2]), (index[2], index[3])):
                triangles += [(above[j], above[k], below[k]), (above[j], below[k], below[j])]
        lining.triangles += [t if side > 0 else t[::-1] for t in triangles]
        # And a floor, down inside the collar.
        floor, last = lining.add((0, -2.25, 0.15), (0.012, 0.008, 0.018)), index[-1]
        for j, k in zip(LINING_COLUMNS[:-1], LINING_COLUMNS[1:]):
            t = (last[j], last[k], floor)
            lining.triangles.append(t if side > 0 else (last[k], last[j], floor))
    return lining


def make_underside(halves):
    """The hem turned under, and the dark up inside it."""
    under = Mesh("plain")
    hem = list(halves[1].hem) + list(halves[-1].hem[-2::-1])
    middle = np.mean(hem, axis=0)
    outer = [under.add(p, (0.16, 0.14, 0.17)) for p in hem]
    inner = [under.add(middle + (p - middle) * 0.86 + vec(0, 0.12, 0), (0.05, 0.04, 0.06)) for p in hem[::2]]
    top = under.add(middle + vec(0, 0.22, 0), (0.02, 0.015, 0.03))
    triangles = []
    for q in range(len(outer)):
        n = (q + 1) % len(outer)
        if q == len(outer) - 1:
            triangles += [(outer[q], outer[n], inner[0]), (outer[q], inner[0], inner[-1])]
        elif q % 2 == 0:
            triangles.append((outer[q], outer[n], inner[q // 2]))
        else:
            here, following = inner[(q - 1) // 2], inner[(q + 1) // 2 % len(inner)]
            triangles += [(outer[q], following, here), (outer[q], outer[n], following)]
    for q in range(len(inner)):
        triangles.append((inner[q], inner[(q + 1) % len(inner)], top))
    if facing(under.points, triangles[-1])[1] > 0:
        triangles = [t[::-1] for t in triangles]
    under.triangles = triangles
    return under


# ---------------------------------------------------------------------------
# The slider and its pull, and the drawstring


def join_rings(mesh, rings, colours):
    """A solid through rings of points, closed at both ends. Each ring's
    points are a little lighter from its first to its last."""
    index = []
    for ring, colour in zip(rings, colours):
        lights = [0.72 + 0.28 * k / (len(ring) - 1) for k in range(len(ring))]
        index.append([mesh.add(p, vec(*colour) * light) for p, light in zip(ring, lights)])
    around = len(rings[0])
    triangles = []
    for a, b in zip(index[:-1], index[1:]):
        for q in range(around):
            n = (q + 1) % around
            triangles += [(a[q], b[q], b[n]), (a[q], b[n], a[n])]
    for q in range(1, around - 1):
        triangles += [(index[0][0], index[0][q], index[0][q + 1]), (index[-1][0], index[-1][q + 1], index[-1][q])]
    volume = sum(np.dot(a, np.cross(b, c)) for a, b, c in map(mesh.corners, triangles))
    mesh.triangles += triangles if volume > 0 else [t[::-1] for t in triangles]


def make_slider(zipper_line):
    slider = Mesh("plain")
    top = zipper_line[0]

    def body(y, width, depth):
        front, back = 0.05 + depth, 0.05
        return [top + vec(-width, y, back), top + vec(width, y, back),
                top + vec(width * 0.8, y, front), top + vec(-width * 0.8, y, front)]

    def pull(at, width):
        return [at + vec(-width, 0, 0), at + vec(width, 0, 0), at + vec(width, 0, 0.05), at + vec(-width, 0, 0.05)]

    join_rings(slider, [body(0.10, 0.125, 0.10), body(-0.12, 0.095, 0.12)], [(0.16, 0.46, 0.92), (0.10, 0.34, 0.80)])
    hinge = top + vec(0, -0.17, 0.13)
    down = unit(zipper_line[1] - zipper_line[0])
    join_rings(slider, [pull(hinge, 0.045), pull(hinge + down * 0.30, 0.075)], [(0.55, 0.60, 0.72), (0.10, 0.36, 0.84)])
    return slider


DRAWSTRING_RED = (0.92, 0.10, 0.09)


def make_drawstring(zipper_line):
    """The red cord hanging from the hem, knotted, with a short end that
    grows out of the knot's side. Returns it and the point it hangs from."""
    cord = Mesh("plain")
    top = zipper_line[-1] + vec(0, -0.025, -0.03)
    knot = top + vec(-0.05, -0.42, 0.03)
    path = [(top, 0.07), (top + vec(-0.03, -0.18, 0.03), 0.065), (knot + vec(0, 0.12, 0), 0.065), (knot, 0.145),
            (knot + vec(-0.01, -0.12, 0), 0.065), (knot + vec(-0.10, -0.40, 0.02), 0.065),
            (knot + vec(-0.13, -0.66, 0), 0.07), (knot + vec(-0.24, -1.0, 0.03), 0.105)]
    rings = []
    for k, (point, radius) in enumerate(path):
        along = unit(path[min(k + 1, len(path) - 1)][0] - path[max(k - 1, 0)][0])
        across = unit(np.cross(along, vec(0, 0, 1)))
        other = np.cross(across, along)
        turns = [q * math.pi / 2 + math.pi / 4 for q in range(4)]
        rings.append([point + radius * (math.cos(a) * across + math.sin(a) * other) for a in turns])
    join_rings(cord, rings, [DRAWSTRING_RED] * len(rings))

    # The short end: one face of the knot, the one facing his left, drawn out.
    def face(q):
        n = (q + 1) % 4
        return [12 + q, 16 + q, 16 + n, 12 + n]     # the knot's ring, and the next

    q = max(range(4), key=lambda q: sum(cord.points[i][0] for i in face(q)))
    del cord.triangles[(12 + q) * 2:(12 + q) * 2 + 2]
    root = np.array([cord.points[i] for i in face(q)])
    before, middle = face(q), root.mean(0)
    for point, radius in ((knot + vec(0.21, -0.22, 0.05), 0.055), (knot + vec(0.27, -0.44, 0.04), 0.045)):
        along = unit(point - middle)
        ring = []
        for k, corner in enumerate(root - root.mean(0)):
            ring.append(cord.add(point + radius * unit(without(corner, along)), vec(*DRAWSTRING_RED) * (0.75 + 0.08 * k)))
        stitch(cord, before, ring)
        before, middle = ring, point
    close(cord, before, along)
    return cord, top


# ---------------------------------------------------------------------------
# The fists


def stitch(mesh, ring, following, skip=()):
    """Joins two rings of points with a band that faces outward."""
    middle = (np.mean([mesh.points[i] for i in ring], axis=0) + np.mean([mesh.points[i] for i in following], axis=0)) / 2
    for q in range(len(ring)):
        if q in skip:
            continue
        n = (q + 1) % len(ring)
        for t in ((ring[q], following[q], following[n]), (ring[q], following[n], ring[n])):
            mesh.triangles.append(turned_to_face(mesh.points, t, np.mean(mesh.corners(t), axis=0) - middle))


def close(mesh, ring, direction):
    """Closes a ring of four points."""
    for t in ((ring[0], ring[1], ring[2]), (ring[0], ring[2], ring[3])):
        mesh.triangles.append(turned_to_face(mesh.points, t, direction))


FIST_TILT = math.radians(20)            # knuckles high on the outside: he pulls up and out
FIST_HALF_HEIGHT = 0.375                # across the four fingers
FINGER_LENGTHS = (0.94, 1.0, 1.03, 0.97)
# Each finger's rings, from the big knuckle to the tip, tucked in behind the
# piping. Where its middle is, forward off the cloth's edge and out from the
# cloth; which way its back faces, the same two ways; half its width at the
# back and at the front of the finger, half its thickness; and its light.
FINGER = [((0.27, 0.42), (0.74, 0.67), (0.064, 0.090, 0.098), 1.10),
          ((0.385, 0.06), (0.99, -0.10), (0.070, 0.090, 0.092), 1.16),
          ((0.285, -0.185), (0.45, -0.89), (0.062, 0.086, 0.078), 0.86),
          ((0.07, -0.245), (-0.10, -1.0), (0.050, 0.070, 0.050), 0.55)]


def make_fist(half, sleeve):
    """A clenched fist, closed over the piping where the collar's pulled to
    a corner. The forearm grows out of the block of the palm. No thumb: in
    the photo they're tucked out of sight."""
    side, rim = half.side, half.rim
    held = rim[GRIP]
    # Its own axes: up the piping, forward off the cloth's edge, out from the cloth.
    up = unit(rim[GRIP + 1] - rim[GRIP - 1])
    out = half.normals[0, GRIP] + 0.5 * half.normals[0, GRIP - 1] + 0.5 * half.normals[0, GRIP + 1]
    out = unit(without(out, up))
    forward = np.cross(up, out)
    forward = forward * np.sign(forward @ (held - half.grid[1, GRIP]))
    up, out = (up * math.cos(FIST_TILT) - out * math.sin(FIST_TILT), out * math.cos(FIST_TILT) + up * math.sin(FIST_TILT))

    fist = Mesh("skin")
    light = []                          # how much reaches each point: dark between the fingers

    def ring(points, lights):
        light.extend(lights)
        return [fist.add(p, (0, 0, 0), (0.21, 0.04)) for p in points]

    # The palm: a block, a row of five points along its back and five along its front.
    columns = np.linspace(-1, 1, 5)
    knuckles = held - forward * 0.10 + out * 0.40
    palm_along = unit(forward * 0.97 + out * 0.24)
    palm_up = unit(without(up, palm_along))
    palm_out = np.cross(palm_along, palm_up)
    palm_out = palm_out if palm_out @ out > 0 else -palm_out

    def section(middle, half_height, thickness, arch):
        back = [middle + palm_up * half_height * k + palm_out * (thickness + arch * (1 - k * k)) for k in columns]
        return back + [middle + palm_up * half_height * k - palm_out * thickness for k in columns[::-1]]

    heel = ring(section(knuckles - palm_along * 0.40, 0.315, 0.125, 0.05), [0.84] * 5 + [0.5] * 5)
    front = ring(section(knuckles, FIST_HALF_HEIGHT, 0.125, 0.03), [0.90, 0.50, 0.50, 0.50, 0.90] + [0.40] * 5)
    underside = 9                       # the side of the block the forearm grows from
    stitch(fist, heel, front, skip=(underside,))
    middle, = ring([np.mean([fist.points[i] for i in heel], axis=0) - palm_along * 0.05], [0.8])
    for q in range(10):
        t = (heel[q], heel[(q + 1) % 10], middle)
        fist.triangles.append(turned_to_face(fist.points, t, -palm_along))

    # The forearm, down into the cuff.
    before = [heel[9], front[9], front[0], heel[0]]
    top = np.mean([fist.points[i] for i in before], axis=0)
    wrist, along = sleeve.wrist, sleeve.along
    arm_forward = unit(without(forward, along))
    arm_out = without(out, along)
    arm_out = unit(arm_out - arm_forward * (arm_out @ arm_forward))
    for point, deep, wide, dark in ((wrist * 0.45 + top * 0.55 - out * 0.045, 0.185, 0.190, 0.95),
                                    (wrist + along * 0.05, 0.190, 0.195, 0.74),
                                    (wrist - along * 0.13, 0.165, 0.165, 0.30)):
        corners = [point + arm_forward * deep * a + arm_out * wide * b for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        following = ring(corners, [dark * 0.8, dark * 0.8, dark, dark])
        stitch(fist, before, following)
        before = following

    # The fingers, each from its own part of the palm's front.
    for i, length in enumerate(FINGER_LENGTHS):
        height = (columns[i] + columns[i + 1]) / 2 * FIST_HALF_HEIGHT
        # The piping bends at the grip, so each finger sits where it goes.
        way = rim[GRIP + (1 if height > 0 else -1)] - held
        bend = without(unit(way) * abs(height), up)
        at = held + up * height + bend * 0.6
        before = [front[i], front[i + 1], front[8 - i], front[9 - i]]
        for k, ((ahead, off), (face_forward, face_out), (back, near, thick), bright) in enumerate(FINGER):
            reach = length if k < len(FINGER) - 1 else 1
            point = at + forward * ahead * reach + out * off
            facing_way = forward * face_forward + out * face_out
            corners = [point - up * back + facing_way * thick, point + up * back + facing_way * thick,
                       point + up * near - facing_way * thick, point - up * near - facing_way * thick]
            following = ring(corners, [bright * 0.86, bright, bright * 0.34, bright * 0.34])
            stitch(fist, before, following)
            before = following
        close(fist, before, -forward)

    for i, normal in enumerate(smooth_normals(fist.points, fist.triangles)):
        fist.colours[i] = np.clip(glow_on_fist(normal, side) * light[i], 0, 1)
    return fist


# ---------------------------------------------------------------------------
# The textures: painted 16 times the size, then brought down.

PAINT_SCALE = 16


class Painting:
    def __init__(self, width, height, colour):
        self.width, self.height = width, height
        self.pixels = np.full((height * PAINT_SCALE, width * PAINT_SCALE, 3), colour, np.float32)

    def lay(self, mask, colour, blur, strength):
        if blur:
            mask = cv2.GaussianBlur(mask, (0, 0), blur * PAINT_SCALE)
        amount = (mask.astype(np.float32) / 255 * strength)[..., None]
        self.pixels = self.pixels * (1 - amount) + np.array(colour, np.float32) * amount

    def _blank(self):
        return np.zeros(self.pixels.shape[:2], np.uint8)

    def shape(self, points, colour, blur=0, strength=1.0):
        mask = self._blank()
        cv2.fillPoly(mask, [np.round(np.array(points) * PAINT_SCALE * 16).astype(np.int32)], 255, cv2.LINE_AA, 4)
        self.lay(mask, colour, blur, strength)

    def line(self, points, colour, width, blur=0, strength=1.0):
        mask = self._blank()
        cv2.polylines(mask, [np.round(np.array(points) * PAINT_SCALE * 16).astype(np.int32)], False, 255,
                      max(1, int(width * PAINT_SCALE)), cv2.LINE_AA, 4)
        self.lay(mask, colour, blur, strength)

    def oval(self, middle, radii, colour, blur=0, strength=1.0, turn=0):
        mask = self._blank()
        cv2.ellipse(mask, tuple(int(c * PAINT_SCALE) for c in middle), tuple(int(r * PAINT_SCALE) for r in radii),
                    turn, 0, 360, 255, -1, cv2.LINE_AA)
        self.lay(mask, colour, blur, strength)

    def finished(self):
        return cv2.resize(self.pixels, (self.width, self.height), interpolation=cv2.INTER_AREA)


def curve(points, count=24):
    points = np.array(points, float)
    along = np.r_[0, np.cumsum(np.linalg.norm(np.diff(points, axis=0), axis=1))]
    return CubicSpline(along, points)(np.linspace(0, along[-1], count)).tolist()


def as_the_cart_keeps(colours):
    """Colours at 5 bits a channel, as the cart's textures have them."""
    return np.round(np.clip(colours, 0, 255) / 255 * 31) * 255 / 31


def png(image, **how):
    out = io.BytesIO()
    image.save(out, "PNG", **how)
    return out.getvalue()


def palette_png(picture, palette=None):
    """A picture in 16 colours: these, or the 16 that suit it best."""
    texels = picture.reshape(-1, 3).astype(np.float32)
    if palette is None:
        cv2.setRNGSeed(1)
        _, _, palette = cv2.kmeans(texels, 16, None, (3, 60, 0.1), 4, cv2.KMEANS_PP_CENTERS)
    palette = as_the_cart_keeps(np.array(palette, np.float32))
    nearest = np.argmin(((texels[:, None] - palette[None]) ** 2).sum(2), 1)
    image = Image.fromarray(nearest.reshape(picture.shape[:2]).astype(np.uint8), "P")
    full = np.zeros((256, 3), np.uint8)
    full[:len(palette)] = palette.round().astype(np.uint8)
    image.putpalette(full.ravel().tolist())
    return png(image, bits=4)


def paint_skin():
    """Half his face: brow, eye socket, nose, jaw. Light enough to take the
    vertex colours' red."""
    size = 64

    def on(points):
        return [(x / 1.45 * size, (0.78 - y) / 2.10 * size) for x, y in points]

    face = Painting(size, size, (246, 214, 200))
    (cheek,), (tip,), (socket,), (nostril,) = on([(0.62, -0.62)]), on([(0, -0.92)]), on([(0.64, 0.02)]), on([(0.21, -1.075)])
    face.oval(cheek, (13, 8), (255, 196, 184), 4, 0.55)
    face.oval(tip, (6, 6), (255, 204, 192), 2.2, 0.8)
    face.oval(socket, (17, 11), (214, 150, 146), 2.6, 0.75)
    bag = curve([(0.30, -0.26), (0.45, -0.40), (0.66, -0.46), (0.88, -0.41), (1.04, -0.24)])
    bag += curve([(1.04, -0.24), (0.85, -0.27), (0.64, -0.29), (0.45, -0.26), (0.30, -0.26)])
    face.shape(on(bag), (232, 186, 184), 0.8, 0.8)
    under_bag = curve([(0.24, -0.20), (0.37, -0.41), (0.60, -0.53), (0.84, -0.51), (1.06, -0.36)])
    face.line(on(under_bag), (136, 72, 84), 1.0, 0.45, 0.85)
    lid_crease = curve([(0.27, 0.09), (0.42, 0.245), (0.64, 0.305), (0.89, 0.235), (1.06, 0.04)])
    face.line(on(lid_crease), (128, 66, 70), 1.1, 0.4, 0.8)
    brow = curve([(0.235, 0.385), (0.38, 0.445), (0.60, 0.500), (0.86, 0.505), (1.10, 0.445), (1.30, 0.32)])
    brow += curve([(1.30, 0.32), (1.08, 0.350), (0.84, 0.365), (0.60, 0.345), (0.40, 0.300), (0.25, 0.250), (0.215, 0.32)])
    face.shape(on(brow), (52, 28, 26), 0.42, 1.0)
    face.shape(on(brow), (44, 22, 22), 0.1, 0.55)
    nose_wing = curve([(0.40, -0.70), (0.50, -0.80), (0.525, -0.93), (0.46, -1.05)])
    face.line(on(nose_wing), (150, 78, 82), 1.2, 0.5, 0.75)
    face.oval(nostril, (3.4, 1.5), (46, 14, 18), 0.45, 0.95, -12)
    face.line(on([(0, -1.13), (0.12, -1.12)]), (150, 84, 84), 1.4, 0.7, 0.6)
    shaved = [(0, -1.16), (0.5, -1.12), (0.9, -0.95), (1.45, -0.6), (1.45, -1.4), (0, -1.4)]
    face.shape(on(shaved), (196, 160, 158), 2.2, 0.55)
    mottle = np.random.default_rng(1).normal(0, 1, (size, size, 1)).astype(np.float32)
    return palette_png(face.finished() + cv2.GaussianBlur(mottle, (0, 0), 0.8)[..., None] * 5)


def paint_eye():
    size, middle = 32, (16, 16)
    eye = Painting(size, size, (236, 228, 232))
    eye.oval(middle, (15.8, 15.8), (236, 228, 232))
    # Pinker toward its corners.
    down, across = np.mgrid[:size * PAINT_SCALE, :size * PAINT_SCALE] / PAINT_SCALE
    pink = np.clip((np.hypot(across - 16, down - 16) - 11.5) / 5, 0, 1)[..., None] * 0.7
    eye.pixels = eye.pixels * (1 - pink) + np.array((214, 140, 146), np.float32) * pink
    eye.oval(middle, (6.8, 6.8), (20, 12, 18), 0.25)                    # the iris's dark edge
    eye.oval(middle, (5.7, 5.7), (56, 35, 32), 0.5)                     # the iris
    eye.oval((16, 17.8), (4.2, 3.2), (92, 58, 44), 1.0, 0.7)            # lighter below
    eye.oval(middle, (3.2, 3.2), (10, 6, 10), 0.3)                      # the pupil
    eye.oval((14.0, 14.4), (1.15, 1.05), (255, 255, 255), 0.15)         # and two small lights
    eye.oval((18.2, 14.2), (1.15, 1.05), (255, 255, 255), 0.15)
    return png(Image.fromarray(as_the_cart_keeps(eye.finished()).round().astype(np.uint8)))


def paint_print():
    """The jacket's print: rows of diamonds, dark and a few red, and one of
    small triangles. Mirrored both ways where it repeats."""
    width, height, cell = 64, 32, 8
    white, dark, red = (214, 222, 228), (26, 24, 38), (206, 40, 52)
    reds = {(2, 3), (2, 4), (2, 5), (1, 0), (1, 1)}
    cloth = Painting(width, height, white)
    half = cell * 0.52
    for row in range(height // cell):
        y = (row + 0.5) * cell
        for column in range(-1, width // cell + 1):
            x = (column + 0.5) * cell
            colour = red if (row, column) in reds else dark
            if row == 1:
                x += cell / 2
                points = [(x - half * 0.80, y + cell * 0.28), (x + half * 0.80, y + cell * 0.28), (x, y - cell * 0.40)]
            else:
                points = [(x, y - half), (x + half, y), (x, y + half), (x - half, y)]
            cloth.shape(points, colour, 0.12)
    white, dark, red = np.array(white), np.array(dark), np.array(red)
    palette = [mix(dark, white, t) for t in np.linspace(0, 1, 9)]
    palette += [mix(red, white, t) for t in (0, 0.2, 0.45, 0.7)] + [mix(red, dark, t) for t in (0.35, 0.7)]
    palette += [(150, 120, 136)]
    return palette_png(cloth.finished(), palette)


def paint_zipper():
    """Red tape, purple teeth, red tape."""
    size = 16
    zipper = Painting(size, size, (232, 34, 42))
    zipper.shape([(4.6, -1), (11.4, -1), (11.4, 17), (4.6, 17)], (64, 52, 120), 0.15)
    for tooth in range(-1, 5):
        y = tooth * 4
        zipper.shape([(5, y + 0.3), (8.3, y + 0.3), (8.3, y + 2.3), (5, y + 2.3)], (138, 128, 206), 0.15)
        zipper.shape([(7.7, y + 2.3), (11, y + 2.3), (11, y + 4.3), (7.7, y + 4.3)], (138, 128, 206), 0.15)
    for x in (1.3, 14.7):
        zipper.line([(x, -1), (x, 17)], (255, 96, 92), 1.0, 0.4, 0.7)
    return palette_png(zipper.finished())


CLAMP, MIRROR, REPEAT = 33071, 33648, 10497

TEXTURES = {        # how each is painted, and how it goes on across and down
    "skin": (paint_skin, CLAMP, CLAMP),
    "eye": (paint_eye, CLAMP, CLAMP),
    "cloth": (paint_print, MIRROR, MIRROR),
    "zip": (paint_zipper, CLAMP, REPEAT),
}


# ---------------------------------------------------------------------------
# All of him


def make_parts():
    """Every part, whole, where it goes: the eyes about their own centres,
    the rest in the scene. And the point the drawstring hangs from."""
    head, opening = make_head()
    flat = flat_grid()
    laid = unwrap(flat)
    halves = {side: Half(flat, laid, side) for side in (1, -1)}
    sleeves = {side: Sleeve(halves[side]) for side in (1, -1)}
    zipper, teeth_edges, zipper_line = make_zipper(halves)
    drawstring, hangs_from = make_drawstring(zipper_line)
    parts = {
        "head": head,
        "lashes left": make_lashes(opening, 1),
        "lashes right": make_lashes(opening, -1),
        "eye left": make_eye(1),
        "eye right": make_eye(-1),
        "jacket left": halves[1].cloth,
        "jacket right": halves[-1].cloth,
        "sleeve left": sleeves[1].cloth,
        "sleeve right": sleeves[-1].cloth,
        "cuff left": sleeves[1].cuff,
        "cuff right": sleeves[-1].cuff,
        "zipper": zipper,
        "slider": make_slider(zipper_line),
        "lining": make_lining(teeth_edges),
        "underside": make_underside(halves),
        "drawstring": drawstring,
        "fist left": make_fist(halves[1], sleeves[1]),
        "fist right": make_fist(halves[-1], sleeves[-1]),
    }
    return parts, hangs_from


# ---------------------------------------------------------------------------
# Behind him: a wall, in the light of the same red screen, with his shadow
# thrown up it. One texture of light over a few big triangles.

WALL_Z = -5.0
WALL_ACROSS, WALL_UP = 26.0, 20.0           # half its size: past the frame, with room to reframe
# Its points, as parts of that half. Close enough together that no triangle on
# the screen reaches far past its edge: the cart clips one that does, and the
# light on it slides.
WALL_COLUMNS = (-1, -0.76, -0.55, -0.36, -0.12, 0.12, 0.36, 0.55, 0.76, 1)
WALL_ROWS = (-1, -0.76, -0.55, -0.36, -0.12, 0.12, 0.36, 0.55, 0.76, 1)

SCREEN = vec(-1.4, -1.2, 13.0)              # where its light comes from: in front, low, a little to his right
WALL_LIT = (150, 68, 84)                    # where the screen's light falls, in the middle
WALL_FAR = (66, 40, 92)                     # and out at the sides, cooler
WALL_DARK = "150a1e"                        # where it doesn't: the dark of the photo

LIGHT_TEXELS = 64
LIGHT_MIDDLE, LIGHT_SPAN = (0.6, 0.3), (28.0, 19.0)    # the part of the wall the texture covers
GLOW_MIDDLE, GLOW_SIZE = (0.4, -0.8), (11.0, 8.0)       # the pool of light
SHADOW_SOFT = 0.12                          # how far its edge spreads
SHADOW_DEPTH = 0.92                         # how much of the light he blocks


def paint_wall_light(him):
    """The light on the wall: a pool, less his shadow (all of him, seen or not)."""
    fine = 8
    size = LIGHT_TEXELS * fine
    scale = size / np.array(LIGHT_SPAN)
    corner = np.array(LIGHT_MIDDLE) - np.array(LIGHT_SPAN) / 2

    shadow = np.zeros((size, size), np.uint8)
    for name, mesh in him.items():
        points = np.array(mesh.points)
        if name.startswith("eye") or name == "drawstring":     # it sways, and its shadow couldn't
            continue
        # Each point thrown onto the wall, straight from the screen.
        far = (WALL_Z - SCREEN[2]) / (points[:, 2] - SCREEN[2])
        thrown = SCREEN[:2] + (points[:, :2] - SCREEN[:2]) * far[:, None]
        pixels = (thrown - corner) * scale
        pixels[:, 1] = size - pixels[:, 1]
        for t in mesh.triangles:
            cv2.fillPoly(shadow, [np.round(pixels[list(t)] * 16).astype(np.int32)], 255, cv2.LINE_AA, 4)
    soft = SHADOW_SOFT * scale
    shadow = cv2.GaussianBlur(shadow.astype(np.float32) / 255, (0, 0), sigmaX=soft[0], sigmaY=soft[1])

    down, across = (np.mgrid[:size, :size] + 0.5) / size
    x = corner[0] + across * LIGHT_SPAN[0]
    y = corner[1] + (1 - down) * LIGHT_SPAN[1]
    out = np.hypot((x - GLOW_MIDDLE[0]) / GLOW_SIZE[0], (y - GLOW_MIDDLE[1]) / GLOW_SIZE[1])
    light = np.exp(-out ** 2) * (1 - SHADOW_DEPTH * shadow)
    light = light * ramp(0, 0.20, np.minimum.reduce([across, 1 - across, down, 1 - down]))      # none left at its edges
    light = cv2.resize((light * 255).astype(np.float32), (LIGHT_TEXELS, LIGHT_TEXELS), interpolation=cv2.INTER_AREA)
    return png(Image.fromarray(light.round().astype(np.uint8), "L"))


def make_wall():
    wall = Mesh("wall")
    index = []
    for up in WALL_ROWS:
        row = []
        for across in WALL_COLUMNS:
            x, y = across * WALL_ACROSS, up * WALL_UP
            out = min(1, math.hypot((x - GLOW_MIDDLE[0]) / 10, (y - GLOW_MIDDLE[1]) / 8))
            u = (x - LIGHT_MIDDLE[0]) / LIGHT_SPAN[0] + 0.5
            v = 0.5 - (y - LIGHT_MIDDLE[1]) / LIGHT_SPAN[1]
            row.append(wall.add((x, y, WALL_Z), mix(vec(*WALL_LIT), vec(*WALL_FAR), out) / 255, (u, v)))
        index.append(row)
    for low, high in zip(index[:-1], index[1:]):
        for k in range(len(low) - 1):
            wall.triangles += [(low[k], low[k + 1], high[k + 1]), (low[k], high[k + 1], high[k])]
    return wall


def backdrop_nodes(glb, him):
    material = glb.material("wall", (paint_wall_light(him), CLAMP, CLAMP), {"shade_color": WALL_DARK})
    mesh = glb.mesh("wall", [make_wall()], {"wall": material}, np.zeros(3))
    return [glb.put("nodes", {"name": "wall", "mesh": mesh, "extras": {"background": True}})]


# ---------------------------------------------------------------------------
# What moves, or could
#
# Each is its own node, with its origin where it turns.

# Where the head turns: between the ears, as a head nods, and forward, so his
# nose clears the zipper. From here he can turn or tilt 15 degrees each way,
# look down 15 and up 10, and touch nothing.
HEAD_PIVOT = vec(0, 0.2, 0.8)
HEAD_PARTS = ("head", "lashes left", "lashes right")

# The scene's nodes, and the parts each is made of.
NODES = {
    "jacket": ("jacket left", "jacket right", "sleeve left", "sleeve right", "zipper",
               "cuff left", "cuff right", "slider", "lining", "underside"),
    "fists": ("fist left", "fist right"),
    "head": HEAD_PARTS,
    "eye_left": ("eye left",),
    "eye_right": ("eye right",),
    "drawstring": ("drawstring",),
}


def turning(axis, degrees):
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    return {"x": np.array([[1, 0, 0], [0, c, -s], [0, s, c]]),
            "y": np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]]),
            "z": np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])}[axis]


def camera_axes(yaw=CAMERA_YAW, pitch=CAMERA_PITCH):
    """The camera's own right, up and back, as columns."""
    return turning("y", math.degrees(yaw)) @ turning("x", -math.degrees(pitch))


def drawstring_axes():
    """Its X axis, which it sways about, points at the camera's side of the
    scene, so it sways across the picture."""
    toward = unit(camera_axes()[:, 2] * vec(1, 0, 1))
    up = vec(0, 1, 0)
    return np.array([toward, up, np.cross(toward, up)]).T


# ---------------------------------------------------------------------------
# What the camera can never see is left out
#
# He's looked at from further round, up, down and back than the title's drift
# or its framing goes, and with his head turned; a triangle never seen in any
# of it goes. The eyes are kept whole.

LOOK_ROUND, LOOK_UP = 12.5, 8.8         # degrees each way: the drift's 2.5 and 0.8, and more
LOOK_BACK = (1.0, 1.4)                  # times the camera's distance
HEAD_TURNS = (("y", 15), ("y", -15), ("x", 15), ("x", -10), ("z", 15), ("z", -15))
LOOK_SIZE = (960, 720)


def seen_from(corners, yaw, pitch, distance):
    """Which triangles have a pixel showing. corners: each triangle's three
    points."""
    width, height = LOOK_SIZE
    axes = camera_axes(yaw, pitch)
    eye = CAMERA_TARGET + axes[:, 2] * distance
    ahead = (corners - eye) @ axes
    focal = height / 2 / math.tan(math.radians(CAMERA_FOV) / 2)
    nearness = 1 / -ahead[..., 2]                       # straight across the picture, as depth isn't
    x = width / 2 + ahead[..., 0] * focal * nearness
    y = height / 2 - ahead[..., 1] * focal * nearness
    nearest = np.zeros((height, width))
    owner = np.full((height, width), -1)
    for t in range(len(corners)):
        (ax, bx, cx), (ay, by, cy) = x[t], y[t]
        area = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
        left, right = max(0, int(min(ax, bx, cx))), min(width - 1, int(max(ax, bx, cx)) + 1)
        top, bottom = max(0, int(min(ay, by, cy))), min(height - 1, int(max(ay, by, cy)) + 1)
        if abs(area) < 1e-9 or left > right or top > bottom:
            continue
        px = np.arange(left, right + 1) + 0.5
        py = (np.arange(top, bottom + 1) + 0.5)[:, None]
        a = ((by - cy) * (px - cx) + (cx - bx) * (py - cy)) / area
        b = ((cy - ay) * (px - cx) + (ax - cx) * (py - cy)) / area
        c = 1 - a - b
        near = a * nearness[t, 0] + b * nearness[t, 1] + c * nearness[t, 2]
        window = (slice(top, bottom + 1), slice(left, right + 1))
        wins = (a >= 0) & (b >= 0) & (c >= 0) & (near > nearest[window])
        nearest[window][wins] = near[wins]
        owner[window][wins] = t
    return np.unique(owner[owner >= 0])


def without_the_unseen(parts):
    """The same parts, less the triangles no look at him shows."""
    names, corners = [], []
    for name, mesh in parts.items():
        points = np.array(mesh.points)
        if name.startswith("eye"):
            points = points + eye_centre(1 if name == "eye left" else -1)
        for i, t in enumerate(mesh.triangles):
            names.append((name, i))
            corners.append(points[list(t)])
    corners = np.array(corners)
    of_head = np.array([name in HEAD_PARTS or name.startswith("eye") for name, _ in names])

    seen = np.zeros(len(names), bool)
    looks = [(r, u) for r in (-LOOK_ROUND, 0, LOOK_ROUND) for u in (-LOOK_UP, 0, LOOK_UP)]
    for round_by, up_by in looks:
        yaw, pitch = CAMERA_YAW + math.radians(round_by), CAMERA_PITCH + math.radians(up_by)
        for back in LOOK_BACK:
            seen[seen_from(corners, yaw, pitch, CAMERA_DISTANCE * back)] = True
        if round_by and up_by:
            continue
        for axis, degrees in HEAD_TURNS:
            turned = corners.copy()
            turned[of_head] = (turned[of_head] - HEAD_PIVOT) @ turning(axis, degrees).T + HEAD_PIVOT
            seen[seen_from(turned, yaw, pitch, CAMERA_DISTANCE)] = True

    kept = {}
    for name, mesh in parts.items():
        small = Mesh(mesh.material)
        if name.startswith("eye"):
            kept[name] = mesh
            continue
        index = {}
        for (owner, i), show in zip(names, seen):
            if owner != name or not show:
                continue
            corners_of = []
            for p in mesh.triangles[i]:
                if p not in index:
                    index[p] = small.add(mesh.points[p], mesh.colours[p], mesh.uvs[p])
                corners_of.append(index[p])
            small.triangles.append(tuple(corners_of))
        kept[name] = small
    return kept


# ---------------------------------------------------------------------------
# The file

LINEAR = 9729
FLOAT, SHORT = 5126, 5123


def to_linear(srgb):
    """glTF's vertex colours are linear. By way of whole bytes, since that's
    what the cart will draw."""
    byte = np.round(np.asarray(srgb) * 255) / 255
    return np.where(byte <= 0.04045, byte / 12.92, ((byte + 0.055) / 1.055) ** 2.4)


class Glb:
    def __init__(self):
        self.data = bytearray()
        self.json = {"asset": {"version": "2.0", "generator": "jacket.py"}, "scene": 0, "scenes": [], "nodes": [],
                     "meshes": [], "cameras": [], "materials": [], "textures": [], "samplers": [], "images": [],
                     "bufferViews": [], "accessors": [], "buffers": []}

    def put(self, kind, entry):
        self.json[kind].append(entry)
        return len(self.json[kind]) - 1

    def view(self, data):
        self.data += b"\0" * (-len(self.data) % 4)
        self.data += data
        return self.put("bufferViews", {"buffer": 0, "byteOffset": len(self.data) - len(data), "byteLength": len(data)})

    def accessor(self, values, kind, component, limits=False):
        values = np.asarray(values, "<f4" if component == FLOAT else "<u2")
        entry = {"bufferView": self.view(values.tobytes()), "componentType": component, "count": len(values), "type": kind}
        if limits:
            entry["min"], entry["max"] = values.min(0).tolist(), values.max(0).tolist()
        return self.put("accessors", entry)

    def material(self, name, texture=None, extras=None):
        """A material, with its texture if it has one: (its PNG, how it goes
        on across, and down)."""
        surface = {"baseColorFactor": [1, 1, 1, 1], "metallicFactor": 0, "roughnessFactor": 1}
        if texture:
            data, across, down = texture
            image = self.put("images", {"bufferView": self.view(data), "mimeType": "image/png", "name": name})
            sampler = self.put("samplers", {"magFilter": LINEAR, "minFilter": LINEAR, "wrapS": across, "wrapT": down})
            surface["baseColorTexture"] = {"index": self.put("textures", {"sampler": sampler, "source": image})}
        entry = {"name": name, "pbrMetallicRoughness": surface}
        if extras:
            entry["extras"] = extras
        return self.put("materials", entry)

    def mesh(self, name, meshes, materials, origin, axes=np.eye(3)):
        """Meshes as one, a surface for each material (so each texture loads
        once), its points as seen from the node's origin and axes."""
        surfaces = []
        for material in dict.fromkeys(m.material for m in meshes):
            points, colours, uvs, corners = [], [], [], []
            for m in meshes:
                if m.material != material or not m.triangles:
                    continue
                corners += [i + len(points) for t in m.triangles for i in t]
                points += m.points
                colours += m.colours
                uvs += m.uvs
            local = (np.array(points) - origin) @ axes
            colours = np.c_[to_linear(np.array(colours)), np.ones(len(colours))]
            attributes = {"POSITION": self.accessor(local, "VEC3", FLOAT, limits=True),
                          "COLOR_0": self.accessor(colours, "VEC4", FLOAT)}
            if material != "plain":
                attributes["TEXCOORD_0"] = self.accessor(uvs, "VEC2", FLOAT)
            surfaces.append({"attributes": attributes, "indices": self.accessor(corners, "SCALAR", SHORT),
                             "material": materials[material]})
        return self.put("meshes", {"name": name, "primitives": surfaces})

    def write(self, path):
        self.data += b"\0" * (-len(self.data) % 4)
        self.json["buffers"] = [{"byteLength": len(self.data)}]
        text = json.dumps(self.json, separators=(",", ":")).encode()
        text += b" " * (-len(text) % 4)
        body = struct.pack("<I4s", len(text), b"JSON") + text + struct.pack("<I4s", len(self.data), b"BIN\0") + self.data
        with open(path, "wb") as out:
            out.write(struct.pack("<4sII", b"glTF", 2, 12 + len(body)) + body)


def as_matrix(axes, origin):
    """A node's place, in glTF's order: column by column."""
    whole = np.eye(4)
    whole[:3, :3], whole[:3, 3] = axes, origin
    return whole.T.ravel().tolist()


def write_scene(parts, him, hangs_from, path):
    """The parts to draw; and him, whole, for his shadow."""
    glb = Glb()
    materials = {name: glb.material(name, (paint(), across, down)) for name, (paint, across, down) in TEXTURES.items()}
    materials["plain"] = glb.material("plain")

    def node(name, origin=np.zeros(3), axes=np.eye(3), within=np.zeros(3), **extra):
        meshes = [parts[p] for p in NODES[name]]
        about = np.zeros(3) if name.startswith("eye") else origin       # the eyes' points already are
        entry = {"name": name, "mesh": glb.mesh(name, meshes, materials, about, axes), **extra}
        if (axes == np.eye(3)).all():
            entry["translation"] = (origin - within).tolist()
        else:
            entry["matrix"] = as_matrix(axes, origin - within)
        return glb.put("nodes", entry)

    eyes = [node("eye_left", eye_centre(1), within=HEAD_PIVOT, extras={"behaviors": [EYES_LOOK]}),
            node("eye_right", eye_centre(-1), within=HEAD_PIVOT, extras={"behaviors": [EYES_LOOK]})]
    roots = backdrop_nodes(glb, him)
    roots += [node("jacket"), node("fists"), node("head", HEAD_PIVOT, children=eyes, extras={"behaviors": [HEAD_LOOK]}),
              node("drawstring", hangs_from, drawstring_axes(),
                   extras={"behaviors": [{"kind": "swing", "degrees": SWAY_DEGREES, "seconds": SWAY_SECONDS}]})]

    camera = glb.put("cameras", {"type": "perspective", "perspective": {
        "yfov": math.radians(CAMERA_FOV), "aspectRatio": 4 / 3, "znear": 1.0, "zfar": 120.0}})
    axes = camera_axes()
    roots.append(glb.put("nodes", {"name": "camera", "camera": camera,
                                   "matrix": as_matrix(axes, CAMERA_TARGET + axes[:, 2] * CAMERA_DISTANCE)}))
    roots.append(glb.put("nodes", {"name": "focus", "translation": CAMERA_TARGET.tolist()}))
    glb.put("scenes", {"nodes": roots, "extras": {"background": BACKGROUND}})
    glb.write(path)


def main():
    path = next((a for a in sys.argv[1:] if not a.startswith("--")), "scene.glb")
    him, hangs_from = make_parts()
    parts = him if "--keep-hidden" in sys.argv else without_the_unseen(him)
    write_scene(parts, him, hangs_from, path)
    whole = sum(len(m.triangles) for m in him.values())
    print(f"wrote {path}: {sum(len(m.triangles) for m in parts.values()):,} triangles of him (of {whole:,} whole), "
          f"and {len(make_wall().triangles)} of wall")


if __name__ == "__main__":
    main()
