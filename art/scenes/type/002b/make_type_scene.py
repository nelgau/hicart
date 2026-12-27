#!/usr/bin/env python3
"""The type: two pieces of movable type, an A and an F, on a dark table, with
a yellow book at one side and a brass disc at the other. Writes the title
screen's scene.

    make_type_scene.py [OUT.glb]        (by default type.glb)

Needs numpy and Pillow. If there's a shot.json beside OUT.glb, the set is
built to fill that framing, with room to move it.

How it goes, top to bottom:

  1. Measurements. The camera and the type, solved from the photo's own
     corners, and where the disc and the book stand, in millimetres.
  2. The views. Every place the scene can be seen from: the framing, the
     room to reframe it, and the drift about each.
  3. The letters' outlines, traced from the photo laid flat.
  4. Light. A soft lamp to the right and behind, and the dimmer light from
     everywhere, each blocked by the things on the table; and the pool the
     lamp makes, dark beyond it, where the title goes.
  5. Paint. What each surface looks like at a point, light included.
  6. Textures. Each surface's paint, sampled into 64x64 with 16 colours, or
     64x32 with 256.
  7. Meshes, under the things they belong to. The table, the book and the
     disc are background; the A and the F are each their own thing, whole,
     hung from the edge it tips on.
  8. The .glb.

First of all, a kit for flat shapes: outlines in, triangles out, the cheapest
ways round, on a machine where a triangle costs its height.

Everything is in millimetres here; METRES turns it into the file's units.
"""

import io
import json
import math
import os
import struct
import sys

import numpy as np
from PIL import Image

# ---------------------------------------------------------------------------
# Flat shapes. An outline is a list of points, (x, y).

EPS = 1e-9


def cross(o, a, b):
    return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])


def area(poly):
    return 0.5 * sum(poly[i - 1][0] * poly[i][1] - poly[i][0] * poly[i - 1][1] for i in range(len(poly)))


def counterclockwise(poly):
    return list(poly) if area(poly) > 0 else list(reversed(poly))


def in_triangle(p, a, b, c):
    return cross(a, b, p) >= -EPS and cross(b, c, p) >= -EPS and cross(c, a, p) >= -EPS


def crosses(p, q, a, b):
    """Whether segments pq and ab properly cross."""
    return cross(p, q, a) * cross(p, q, b) < -EPS and cross(a, b, p) * cross(a, b, q) < -EPS


def join_hole(outer, hole):
    """The outer outline with a hole cut in by a bridge to it: one outline."""
    hole = list(reversed(counterclockwise(hole)))
    best = None
    edges = [(outer[i - 1], outer[i]) for i in range(len(outer))] + [(hole[i - 1], hole[i]) for i in range(len(hole))]
    for i, p in enumerate(outer):
        for j, q in enumerate(hole):
            length = math.dist(p, q)
            if (best is None or length < best[0]) and not any(crosses(p, q, a, b) for a, b in edges):
                best = (length, i, j)
    _, i, j = best
    return outer[:i + 1] + hole[j:] + hole[:j + 1] + outer[i:]


def triangulate(outer, holes=()):
    """Triangles (as triples of points) filling an outline less its holes."""
    poly = counterclockwise(outer)
    for hole in holes:
        poly = join_hole(poly, hole)
    points = list(poly)
    out = []
    while len(points) > 3:
        best = None
        n = len(points)
        for i in range(n):
            a, b, c = points[i - 1], points[i], points[(i + 1) % n]
            size = cross(a, b, c)
            if size <= EPS:
                continue
            if any(p not in (a, b, c) and in_triangle(p, a, b, c) for p in points):
                continue
            # The roundest ear first: slivers are the last resort.
            longest = max(math.dist(a, b), math.dist(b, c), math.dist(c, a))
            quality = size / longest ** 2
            if best is None or quality > best[0]:
                best = (quality, i, (a, b, c))
        if best is None:                    # only flat ears left
            i = min(range(n), key=lambda k: abs(cross(points[k - 1], points[k], points[(k + 1) % n])))
            points.pop(i)
            continue
        out.append(best[2])
        points.pop(best[1])
    if len(points) == 3 and cross(*points) > EPS:
        out.append(tuple(points))
    return out


def key(p):
    return tuple(round(c, 6) for c in p)


def split(pieces, axis, value):
    """Convex outlines, cut along the line where p[axis] == value. Both sides
    of a shared edge are cut at the same point, so nothing is left partway
    along an edge."""
    def at(p, q):
        if key(p) > key(q):
            p, q = q, p
        t = (value - p[axis]) / (q[axis] - p[axis])
        return tuple(value if k == axis else p[k] + t * (q[k] - p[k]) for k in range(2))

    out = []
    for piece in pieces:
        side = [0.0 if abs(p[axis] - value) < 1e-7 else p[axis] - value for p in piece]
        if min(side) >= 0 or max(side) <= 0:
            out.append(piece)
            continue
        for sign in (1, -1):
            part = []
            for i in range(len(piece)):
                j = (i + 1) % len(piece)
                if side[i] * sign >= 0:
                    part.append(piece[i])
                if side[i] * side[j] < 0:
                    part.append(at(piece[i], piece[j]))
            out.append(tuple(part))
    return out


def outlines(pieces):
    """The outlines round some pieces that share edges: what's left when each
    edge two of them share is taken out."""
    edges = {}
    for piece in pieces:
        piece = counterclockwise(piece)
        for i in range(len(piece)):
            a, b = piece[i - 1], piece[i]
            if edges.pop((key(b), key(a)), None) is None:
                edges[(key(a), key(b))] = (a, b)
    onward = {}
    for (a, b), points in edges.items():
        onward.setdefault(a, []).append((b, points[0]))
    loops = []
    while onward:
        start = here = next(iter(onward))
        loop = []
        while True:
            there, point = onward[here].pop()
            if not onward[here]:
                del onward[here]
            loop.append(point)
            here = there
            if here == start:
                break
        loops.append(loop)
    return loops


def flip_to_cheapest(triangles, cost, same=lambda a, b: True):
    """Flips the edges two triangles share wherever that makes them cheaper to
    draw. `same` says whether two triangles may trade (one texture tile)."""
    triangles = [t if cross(*t) > 0 else (t[0], t[2], t[1]) for t in triangles]
    price = [cost(t) for t in triangles]
    for _ in range(200):
        edges = {}
        for i, t in enumerate(triangles):
            for k in range(3):
                edges[(key(t[k]), key(t[(k + 1) % 3]))] = (i, k)
        changed = set()
        for (a, b), (i, k) in list(edges.items()):
            if (b, a) not in edges:
                continue
            j, m = edges[(b, a)]
            if i >= j or i in changed or j in changed or not same(triangles[i], triangles[j]):
                continue
            p, q = triangles[i][k], triangles[i][(k + 1) % 3]
            r, s = triangles[i][(k + 2) % 3], triangles[j][(m + 2) % 3]
            one, two = (r, p, s), (s, q, r)
            floor = 0.02 * math.dist(r, s) ** 2         # nothing thinner than this
            if min(cross(*one), cross(*two)) <= min(floor, 0.5 * min(cross(*triangles[i]), cross(*triangles[j]))):
                continue
            new = cost(one), cost(two)
            if sum(new) < price[i] + price[j] - 1e-6:
                triangles[i], triangles[j] = one, two
                price[i], price[j] = new
                changed |= {i, j}
        if not changed:
            break
    return triangles


def clip(poly, a, b):
    """The part of a convex outline to the left of the line from a to b."""
    out = []
    for i in range(len(poly)):
        p, q = poly[i - 1], poly[i]
        dp, dq = cross(a, b, p), cross(a, b, q)
        if dp >= 0:
            out.append(p)
        if dp * dq < 0:
            t = dp / (dp - dq)
            out.append((p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1])))
    return out


def inside_convex(p, poly):
    return all(cross(poly[i - 1], poly[i], p) > 0 for i in range(len(poly)))


def bite(poly, convex):
    """A convex outline less another that crosses its border in two places."""
    poly, convex = counterclockwise(poly), counterclockwise(convex)
    path = []
    for i in range(len(poly)):
        p, q = poly[i], poly[(i + 1) % len(poly)]
        path.append(("corner", p, inside_convex(p, convex)))
        hits = []
        for j in range(len(convex)):
            a, b = convex[j], convex[(j + 1) % len(convex)]
            if crosses(p, q, a, b):
                d = cross(a, b, p) / (cross(a, b, p) - cross(a, b, q))
                hits.append((d, (p[0] + d * (q[0] - p[0]), p[1] + d * (q[1] - p[1])), j))
        for d, x, j in sorted(hits):
            path.append(("hit", x, j))
    n = len(path)
    hits = [i for i in range(n) if path[i][0] == "hit"]
    if len(hits) != 2:
        raise ValueError(f"bite: {len(hits)} crossings, not 2")
    for h, other in (hits, hits[::-1]):
        run = [path[(h + k) % n] for k in range(1, (other - h) % n)]
        if run and all(step[0] == "corner" and not step[2] for step in run):
            # From h, outside, to other: then back along the bitten edge.
            out = [path[h][1]] + [step[1] for step in run] + [path[other][1]]
            j, end = path[other][2], path[h][2]
            while j != end:
                out.append(convex[j])
                j = (j - 1) % len(convex)
            return out
    raise ValueError("bite: no border left")


def hull(points):
    """The convex outline round some points."""
    points = sorted(set(points))
    def half(ps):
        out = []
        for p in ps:
            while len(out) > 1 and cross(out[-2], out[-1], p) <= 0:
                out.pop()
            out.append(p)
        return out[:-1]
    return half(points) + half(points[::-1])


METRES = 0.001          # the scene is life size: the type is 23 mm tall

# ---------------------------------------------------------------------------
# 1. Measurements

# The photo's camera, solved from the type's ten visible corners (to about a
# pixel): where it stood, which way it faced (rows: right, up, back), and
# its focal length in the photo's pixels, whose picture is 588 square,
# centred on (306, 306).
PHOTO_EYE = np.array([13.38, 91.15, 55.07])
PHOTO_TURN = np.array([[0.9718, 0.1177, -0.2045], [-0.2330, 0.6161, -0.7524], [0.0374, 0.7788, 0.6262]])
PHOTO_FOCAL, PHOTO_CENTRE, PHOTO_SIZE = 934.7, 306, 588

# Ours: the same camera, a little closer in, and moved across itself so the
# type sits between the title and PRESS START. (shot.json does the rest.)
ZOOM = 1.24
SHIFT_RIGHT, SHIFT_UP = -3.6, -0.6
SCREEN_W, SCREEN_H = 320, 240

# The camera's drift (title.c), about the focus.
FOCUS = np.array([5.5, 22.0, 2.5])
SWAY_DEGREES, BOB_DEGREES = 2.5, 0.8
SWAY_SECONDS = 14.0

# The type. Each piece has its own flat frame, seen from above: u to the
# right and v toward us, from its back left corner.
SHOULDER = 23.3         # the height of the shoulder, which the letter stands on
RAISE = 1.5             # the letter's height above it
BODY = 15.06            # its depth, front to back, as solved
DEPTH = 15.3            # and ours, its front a hair nearer, to make room for the F's serif
CHAMFER = 0.38          # the worn front edge, which catches the light


class Piece:
    def __init__(self, name, width, centre, yaw_degrees):
        self.name, self.width, self.centre = name, width, centre
        self.c, self.s = math.cos(math.radians(yaw_degrees)), math.sin(math.radians(yaw_degrees))

    def world(self, u, v):
        x, z = u - self.width / 2, v - BODY / 2
        return self.centre[0] + self.c * x + self.s * z, self.centre[1] - self.s * x + self.c * z

    def local(self, x, z):
        x, z = x - self.centre[0], z - self.centre[1]
        return self.c * x - self.s * z + self.width / 2, self.s * x + self.c * z + BODY / 2


A = Piece("A", 10.85, (0.09, 0.0), 0.0)      # a hair wider than it is, so no gap opens beside the F
F = Piece("F", 10.45, (11.12, 5.26), -1.9)

# How the F moves: it tips onto its right foot, away from the A, and settles
# back flat, over and over. It's modelled leaning half way, and swings that
# much either side.
F_LEAN = 1.6            # degrees
F_SECONDS = 14.0 / 3    # three times to the camera's once

# The brass disc: its axis, radius and height, the bevel at its rim and the
# step in its top; and the chords it's drawn with. The photo's is bigger
# (83.5) and stands behind the type, where the title is now: here it's at the
# right, clear of the title from every view.
BRASS_X, BRASS_Z, BRASS_R, BRASS_H = 93.0, 3.0, 64.0, 16.1
BRASS_BEVEL, BRASS_STEP = 1.3, 56.0
BRASS_SEGMENT = 5       # degrees

# The book: two points on the foot of its near side, and the heights of its
# cover, pages, and cover. Left of where the photo has it, for the title too.
BOOK_FOOT = (np.array([-43.0, -8.0]), np.array([-37.0, -70.0]))
BOOK_HEIGHTS = (0.0, 2.4, 9.0, 11.4)


def from_photo(x, y, height=0.0):
    """The point at a height above the table that the photo shows at (x, y)."""
    d = PHOTO_TURN.T @ np.array([(x - PHOTO_CENTRE) / PHOTO_FOCAL, -(y - PHOTO_CENTRE) / PHOTO_FOCAL, -1.0])
    p = PHOTO_EYE + d * (height - PHOTO_EYE[1]) / d[1]
    return p[0], p[2]


EYE = PHOTO_EYE + PHOTO_TURN.T @ np.array([SHIFT_RIGHT, SHIFT_UP, 0.0])
FOCAL = PHOTO_FOCAL * SCREEN_H / PHOTO_SIZE * ZOOM      # in the screen's pixels


# ---------------------------------------------------------------------------
# 2. The views

OUT = sys.argv[1] if len(sys.argv) > 1 else "type.glb"


def read_framing():
    """The framing beside the .glb, if there is one, as glb2c.py reads it."""
    where = os.path.join(os.path.dirname(os.path.abspath(OUT)), "shot.json")  # framing.json until 2026-12-26
    if not os.path.exists(where):
        return {}
    with open(where) as f:
        given = json.load(f)
    return {k: given[k] for k in ("pan", "tilt", "dolly") if k in given}


# The room to reframe (REQUIREMENTS.md): the framing moved this much more.
ROOM = ({}, {"pan": -24}, {"pan": 24}, {"tilt": -24}, {"tilt": 24}, {"dolly": 1.1})


def view(moves, sway, bob):
    """The camera's turn and eye: reframed by each of the moves (as glb2c.py
    does it: pulled back from the focus, then panned, then tilted), at a
    moment of its drift (as title.c does it: the world turned about the
    focus, by `bob` and then `sway`)."""
    turn, eye = PHOTO_TURN, EYE
    for move in moves:
        ahead = -(turn @ (FOCUS - eye))[2]
        eye = eye + turn.T @ np.array([0.0, 0.0, ahead * (move.get("dolly", 1.0) - 1)])
        a = math.atan(move.get("pan", 0) / FOCAL)
        turn = np.array([[math.cos(a), 0, -math.sin(a)], [0, 1, 0], [math.sin(a), 0, math.cos(a)]]) @ turn
        a = math.atan(move.get("tilt", 0) / FOCAL)
        turn = np.array([[1, 0, 0], [0, math.cos(a), math.sin(a)], [0, -math.sin(a), math.cos(a)]]) @ turn
    a, b = math.radians(sway), math.radians(bob)
    ry = np.array([[math.cos(a), 0, math.sin(a)], [0, 1, 0], [-math.sin(a), 0, math.cos(a)]])
    rx = np.array([[1, 0, 0], [0, math.cos(b), -math.sin(b)], [0, math.sin(b), math.cos(b)]])
    drift = ry @ rx
    return turn @ drift, FOCUS + drift.T @ (eye - FOCUS)


def drifting(moves):
    """The views at the drift's middle and its extremes."""
    return [view(moves, s * SWAY_DEGREES, b * BOB_DEGREES) for s in (0, -1, 1) for b in (0, -1, 1)]


FRAMED = drifting([read_framing()])                                 # what the title screen shows
EVERY_VIEW = [v for room in ROOM for v in drifting([read_framing(), room])] + drifting([])


def to_screen(points, seen_from=None):
    """Points on the screen, as (x, y, depth)."""
    turn, eye = seen_from or FRAMED[0]
    q = (np.asarray(points, float) - eye) @ turn.T
    return np.stack([SCREEN_W / 2 + FOCAL * q[..., 0] / -q[..., 2],
                     SCREEN_H / 2 - FOCAL * q[..., 1] / -q[..., 2], -q[..., 2]], -1)


def from_screen(x, y, height, seen_from=None):
    """The point at a height above the table that the screen shows at (x, y)."""
    turn, eye = seen_from or FRAMED[0]
    d = turn.T @ np.array([(x - SCREEN_W / 2) / FOCAL, -(y - SCREEN_H / 2) / FOCAL, -1.0])
    p = eye + d * (height - eye[1]) / d[1]
    return float(p[0]), float(p[2])


def set_edge(margin=6.0):
    """How far the set goes: round everything any view sees of the table, or
    of the tops of the book and the disc, seen from above."""
    return counterclockwise(hull([
        from_screen(x, y, height, v) for v in EVERY_VIEW for height in (0.0, BOOK_HEIGHTS[-1], BRASS_H)
        for x in (-margin, SCREEN_W + margin) for y in (-margin, SCREEN_H + margin)]))


SET_EDGE = set_edge()


def within_set(outline):
    """The part of a convex outline that's inside the set's edge."""
    part = counterclockwise([(float(p[0]), float(p[1])) for p in outline])
    for i in range(len(SET_EDGE)):
        part = clip(part, SET_EDGE[i - 1], SET_EDGE[i])
    return part


# ---------------------------------------------------------------------------
# 3. The letters
#
# Each corner of a letter's face, (u, v), then where the foot of its slope
# meets the shoulder. Traced from the photo, with the hairlines thickened to
# two or three of the screen's pixels, and the F's bottom serif shortened (at
# this size the photo's long one reads as an E).

A_OUTLINE = [
    ((0.30, 0.50), (0.10, 0.45)), ((1.40, 0.35), (1.40, 0.35)),
    ((8.60, 9.05), (8.60, 9.05)), ((10.40, 9.65), (10.45, 9.65)),
    ((10.40, 10.25), (10.45, 10.90)), ((7.05, 10.25), (6.95, 10.90)),
    ((7.05, 9.80), (6.75, 9.95)), ((7.50, 9.25), (7.10, 9.45)),
    ((5.35, 6.55), (5.00, 7.05)), ((2.76, 6.50), (2.88, 7.05)),
    ((3.45, 9.10), (3.55, 9.10)), ((4.05, 9.70), (4.15, 9.70)),
    ((5.05, 9.75), (5.15, 9.75)), ((5.05, 10.25), (5.15, 10.90)),
    ((0.75, 10.25), (0.30, 10.90)), ((0.75, 9.75), (0.30, 9.60)),
    ((1.70, 9.35), (1.00, 9.15)), ((1.95, 8.60), (1.20, 8.40)),
]
A_HOLE = [((1.70, 1.75), (1.70, 1.75)), ((2.56, 5.68), (2.56, 5.68)), ((4.62, 5.68), (4.62, 5.68))]

F_OUTLINE = [
    ((0.75, 4.05), (0.25, 4.05)), ((10.20, 4.05), (10.20, 4.05)),
    ((10.25, 6.75), (10.35, 7.30)), ((9.30, 5.45), (9.10, 6.00)),
    ((8.30, 4.95), (8.20, 5.55)), ((3.70, 4.95), (3.85, 5.55)),
    ((4.72, 8.55), (4.72, 8.55)), ((6.60, 8.55), (6.60, 8.55)),
    ((7.25, 7.80), (7.25, 7.80)), ((7.50, 6.55), (7.40, 6.50)),
    ((8.05, 6.55), (8.05, 6.50)), ((9.10, 11.15), (9.10, 11.65)),
    ((8.65, 11.15), (8.45, 11.65)), ((8.00, 9.90), (7.70, 10.45)),
    ((6.90, 9.40), (6.80, 10.00)), ((4.95, 9.40), (5.10, 10.00)),
    ((6.05, 13.10), (6.05, 13.10)), ((6.65, 13.65), (6.65, 13.65)),
    ((7.90, 13.70), (7.95, 13.70)), ((7.90, 14.25), (7.95, 14.70)),
    ((2.95, 14.25), (2.55, 14.70)), ((2.95, 13.70), (2.50, 13.50)),
    ((3.95, 13.45), (3.15, 13.15)), ((4.20, 12.70), (3.20, 12.40)),
    ((2.05, 5.80), (1.05, 6.10)), ((1.50, 4.75), (0.50, 5.10)),
]


# ---------------------------------------------------------------------------
# 4. Light

LAMP = np.array([0.50, 0.84, -0.32])
LAMP /= np.linalg.norm(LAMP)
LAMP_SPREAD = 0.24          # how wide the lamp is: how soft the shadows are

RNG = np.random.default_rng(64)


def blocked(points, d):
    """Which rays from the points, in direction d, meet something on the table."""
    x, y, z = points.T
    hit = np.zeros(len(points), bool)
    # The two pieces of type, as boxes in their own frames.
    for piece in (A, F):
        u, v = piece.local(x, z)
        du, dv = piece.c * d[0] - piece.s * d[2], piece.s * d[0] + piece.c * d[2]
        near, far = np.full(len(points), 1e-3), np.full(len(points), 1e9)
        for p, dp, low, high in ((u, du, 0, piece.width), (v, dv, 0, DEPTH), (y, d[1], 0, SHOULDER)):
            dp = dp if abs(dp) > 1e-9 else 1e-9
            t0, t1 = (low - p) / dp, (high - p) / dp
            near, far = np.maximum(near, np.minimum(t0, t1)), np.minimum(far, np.maximum(t0, t1))
        hit |= near < far
    # The brass: a cylinder.
    ox, oz = x - BRASS_X, z - BRASS_Z
    a = d[0] ** 2 + d[2] ** 2 + 1e-12
    b = ox * d[0] + oz * d[2]
    under = b * b - a * (ox * ox + oz * oz - BRASS_R ** 2)
    root = np.sqrt(np.maximum(under, 0))
    near = np.maximum((-b - root) / a, 1e-3)
    far = np.minimum((-b + root) / a, (BRASS_H - y) / d[1])
    hit |= (under > 0) & (near < far)
    # The book: everything to the left of its foot.
    foot, along = BOOK_FOOT[0], BOOK_FOOT[1] - BOOK_FOOT[0]
    normal = np.array([along[1], -along[0]]) / np.hypot(*along)
    if normal[0] > 0:
        normal = -normal
    depth = (x - foot[0]) * normal[0] + (z - foot[1]) * normal[1]
    rate = d[0] * normal[0] + d[2] * normal[1]
    at_top = depth + rate * np.maximum((BOOK_HEIGHTS[-1] - y) / d[1], 0)
    hit |= ((depth > 1e-3) | (at_top > 1e-3)) & (y < BOOK_HEIGHTS[-1])
    return hit


def light_at(points, normal, rays=72):
    """How much of the lamp each point sees, and how much of the open air
    (both 0 to 1), for points on a flat surface."""
    points = np.asarray(points, float).reshape(-1, 3) + 0.02 * np.asarray(normal)
    lamp, air, weight = np.zeros(len(points)), np.zeros(len(points)), 0.0
    golden = math.pi * (3 - math.sqrt(5))
    side = np.cross(LAMP, [0, 1, 0]); side /= np.linalg.norm(side)
    up = np.cross(side, LAMP)
    for k in range(rays):
        r, turn = math.sqrt((k + 0.5) / rays), k * golden
        d = LAMP + LAMP_SPREAD * r * (math.cos(turn) * side + math.sin(turn) * up)
        lamp += ~blocked(points, d / np.linalg.norm(d))
        d = np.array([r * math.cos(turn), math.sqrt(1 - r * r), r * math.sin(turn)])
        facing = max(0.0, float(d @ normal))
        if facing > 0:
            air += facing * ~blocked(points, d)
            weight += facing
    return lamp / rays, air / max(weight, 1e-9)


def pool(x, z):
    """How much of the lamp's pool is on a place: all of it round the type,
    nearly none toward the back, behind the title."""
    away = np.hypot((np.asarray(x, float) - 14.0) / 62.0, (np.asarray(z, float) - 3.0) / 44.0)
    return 1 - 0.86 * smooth(0.55, 1.08, away)


# In shadow, colours go to aubergine, as the photo's do.
SHADOW = np.array([0.30, 0.17, 0.40])
PAPER_SHADOW = np.array([0.32, 0.22, 0.24])      # but the book's stay warmer


def shade(colour, light, shadow=SHADOW):
    """A colour (0 to 255, sRGB) under an amount of light, 0 to 1."""
    light = np.asarray(light)[..., None]
    return np.asarray(colour) * (shadow + (1 - shadow) * light)


# ---------------------------------------------------------------------------
# 5. Paint. Colours are sRGB, 0 to 255, most of them measured in the photo.


def smooth(low, high, x):
    t = np.clip((np.asarray(x, float) - low) / (high - low), 0, 1)
    return t * t * (3 - 2 * t)


def mix(a, b, t):
    t = np.asarray(t, float)[..., None]
    return np.asarray(a, float) * (1 - t) + np.asarray(b, float) * t


def noise(x, y, seed):
    """Smooth noise, 0 to 1, a cell a unit."""
    def lattice(i, j):
        h = (i * 374761393 + j * 668265263 + seed * 1274126177) & 0xFFFFFFFF
        h = ((h ^ (h >> 13)) * 1103515245) & 0xFFFFFFFF
        return ((h ^ (h >> 16)) & 0xFFFF) / 65535.0
    x, y = np.asarray(x, float), np.asarray(y, float)
    i, j = np.floor(x).astype(np.int64), np.floor(y).astype(np.int64)
    fx, fy = x - i, y - j
    fx, fy = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy)
    return ((lattice(i, j) * (1 - fx) + lattice(i + 1, j) * fx) * (1 - fy)
            + (lattice(i, j + 1) * (1 - fx) + lattice(i + 1, j + 1) * fx) * fy)


def cloud(x, y, seed):
    return (noise(x, y, seed) + 0.5 * noise(2.1 * x, 2.1 * y, seed + 1) + 0.25 * noise(4.3 * x, 4.3 * y, seed + 2)) / 1.75


def blob(x, y, cx, cy, rx, ry=None, turn=0.0):
    """1 at a centre, falling smoothly to 0 at the edge of an ellipse."""
    c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))
    dx, dy = x - cx, y - cy
    r = np.hypot((c * dx + s * dy) / rx, (-s * dx + c * dy) / (ry or rx))
    return 1 - smooth(0, 1, r)


def stroke(x, y, p, q, width):
    """1 along a line from p to q, falling to 0 at its width, fading at its ends."""
    px, py = p
    dx, dy = q[0] - px, q[1] - py
    t = np.clip(((x - px) * dx + (y - py) * dy) / (dx * dx + dy * dy), 0, 1)
    off = np.hypot(x - px - t * dx, y - py - t * dy)
    return (1 - smooth(0, width, off)) * smooth(0, 0.15, t) * (1 - smooth(0.7, 1, t))


# The table: its scratches and crumbs, where the photo has them (in the
# photo's pixels: from, to, width in mm, strength).
SCRATCHES = [
    ((372, 383), (470, 402), 0.45, 0.55), ((395, 410), (560, 452), 0.40, 0.45),
    ((360, 470), (600, 520), 0.50, 0.60), ((385, 505), (590, 470), 0.35, 0.45),
    ((410, 440), (600, 482), 0.55, 0.50), ((345, 450), (440, 470), 0.40, 0.40),
    ((430, 535), (610, 560), 0.60, 0.45), ((470, 505), (640, 548), 0.50, 0.55),
    ((130, 455), (232, 560), 0.33, 0.30), ((60, 395), (118, 402), 0.40, 0.22),
    ((20, 350), (90, 372), 0.40, 0.20),
]
CRUMBS = [((153, 227), 1.25, 0.75, 20), ((78, 217), 0.9, 0.5, -10), ((454, 418), 0.75, 0.6, 0),
          ((95, 330), 0.45, 0.35, 0)]
# The lamp's sheen on the varnish, at the right: and the scratches it picks
# out, which come with it (the photo has them where the disc is here).
SHEEN = np.array([29.0, -23.0])
SHEEN_MOVED = SHEEN - from_photo(500, 480)


def on_table(p):
    x, z = from_photo(*p)
    return (x + SHEEN_MOVED[0], z + SHEEN_MOVED[1]) if p[0] > 300 else (x, z)


def table_colour(x, z):
    points = np.stack([x, np.zeros_like(x), z], -1)
    lamp, air = light_at(points, np.array([0.0, 1.0, 0.0]))
    lamp, air = lamp.reshape(x.shape), air.reshape(x.shape)
    grain_u, grain_v = 0.97 * x + 0.24 * z, -0.24 * x + 0.97 * z
    grain = cloud(grain_u / 9, grain_v / 1.6, 5)
    patches = cloud(x / 14, z / 14, 9)
    colour = mix((100, 37, 43), (146, 69, 65), smooth(0.25, 0.8, 0.55 * grain + 0.45 * patches))
    colour = mix(colour, (84, 30, 38), 0.6 * smooth(8, 24, z) * (1 - smooth(-5, 22, x)))
    sheen = blob(x, z, SHEEN[0], SHEEN[1], 25, 15, 12) * (0.55 + 0.75 * noise(grain_u / 7, grain_v / 0.9, 21))
    colour = mix(colour, (214, 156, 118), np.clip(0.85 * sheen, 0, 0.85))
    for p, q, width, strength in SCRATCHES:
        colour = mix(colour, (236, 196, 160), strength * stroke(x, z, on_table(p), on_table(q), width))
    # Dust.
    dust = noise(x / 0.42, z / 0.42, 33) * (0.45 + 0.55 * noise(x / 5, z / 5, 34))
    colour = mix(colour, (206, 154, 138), 0.50 * smooth(0.65, 0.88, dust))
    light = np.clip(0.34 * air + 0.74 * lamp * (0.4 + 0.6 * air), 0, 1) * pool(x, z)
    out = shade(colour, light)
    for p, rx, ry, turn in CRUMBS:
        cx, cz = on_table(p)
        out = mix(out, (250, 236, 212), np.clip(1.9 * blob(x, z, cx, cz, rx, ry, turn), 0, 1))
        out = mix(out, (48, 14, 34), 0.45 * np.clip(blob(x, z, cx - 0.6, cz + 0.8, rx, ry, turn), 0, 1)
                  * (1 - np.clip(3 * blob(x, z, cx, cz, rx, ry, turn), 0, 1)))
    return out


def from_foot(u, v, letter):
    """How far a point of the shoulder is from the foot of the letter's
    slopes, in mm: ink gathers there."""
    near = np.full(u.shape, 1e9)
    for outline in letter:
        foot = [f for _, f in outline]
        for i in range(len(foot)):
            (px, py), (qx, qy) = foot[i - 1], foot[i]
            dx, dy = qx - px, qy - py
            t = np.clip(((u - px) * dx + (v - py) * dy) / (dx * dx + dy * dy + 1e-12), 0, 1)
            near = np.minimum(near, np.hypot(u - px - t * dx, v - py - t * dy))
    return near


CREAM, PEWTER, LEAD = (240, 212, 180), (170, 148, 130), (100, 82, 82)


def worn(u, v, seed, width):
    """What every shoulder has: speckled lead, brighter where it's rubbed,
    along its edges most of all. The metal, the speckle (-1 to 1) and the edge."""
    speck = 1.2 * (noise(u / 0.19, v / 0.25, seed) - 0.5) + 0.8 * (noise(u / 0.5, v / 0.5, seed + 1) - 0.5)
    metal = mix(LEAD, PEWTER, np.clip(0.42 + 0.7 * (cloud(u / 2.2, v / 2.2, seed + 3) - 0.5) + 0.8 * speck, 0, 1))
    edge = np.minimum(np.minimum(u, width - u), v)
    return metal, speck, 1 - smooth(0.12, 0.42, edge)


def a_shoulder(u, v):
    metal, speck, edge = worn(u, v, 40, A.width)
    # Rubbed bright beside the thin stroke, and along the front.
    beyond = (u - 1.4) * 0.74 - (v - 0.35) * 0.61          # mm to the right of the thin stroke
    colour = mix(metal, CREAM, 0.95 * (1 - smooth(0.5, 1.9, beyond + 0.8 * (noise(u / 1.1, v / 1.1, 44) - 0.5))) * (beyond > -0.3))
    front = smooth(10.6, 11.4, v)
    dirt = 0.9 * smooth(0.45, 0.72, cloud(u / 2.0 + 0.2 * v, v / 1.0, 47)) + 0.5 * smooth(5, 10, u) * smooth(11.6, 13.4, v)
    pale = mix((238, 208, 178), (150, 122, 112), np.clip(0.75 * dirt + 0.55 * speck, 0, 0.9))
    colour = mix(colour, pale, front)
    colour = mix(colour, (62, 126, 112), np.clip(0.72 * stroke(u, v, (3.2, 11.7), (8.9, 14.5), 1.1)
                                               * (0.62 + 1.5 * speck), 0, 0.58))                       # the green ink
    colour = mix(colour, (190, 70, 64), np.clip(blob(u, v, 9.45, 6.4, 1.5, 3.4, 14) * (0.75 + 1.5 * speck), 0, 0.85))      # and the red
    # The counters: dark, but for the rubbed middle of the lower one.
    counter = (beyond < -0.6) & (v < 10.25)
    foot = from_foot(u, v, (A_OUTLINE, A_HOLE))
    inner = mix((52, 24, 40), (120, 100, 92), smooth(0.35, 0.8, noise(u / 0.5, v / 0.5, 49)))
    inner = mix(inner, (226, 198, 168), smooth(7.6, 8.7, v))
    colour = np.where(counter[..., None], inner, colour)
    colour = mix(colour, (58, 24, 40), 0.75 * (1 - smooth(0.05, 0.6, foot)) * np.where(beyond > -0.3, 0.25, 1))
    return mix(colour, (252, 236, 212), 0.85 * edge)


def f_shoulder(u, v):
    metal, speck, edge = worn(u, v, 60, F.width)
    back = mix(metal, (218, 190, 164), np.clip((0.72 + 0.7 * speck) * smooth(0.8, 1.5, v) * (1 - smooth(2.2, 2.9, v)), 0, 1))
    stem = (u - 1.5) * 0.965 - (v - 4.75) * 0.262          # mm to the right of the stem's left edge
    dirt = 0.7 * smooth(0.50, 0.72, cloud(u / 2.0, v / 2.0, 66)) + 0.75 * smooth(10.0, 13.2, v)
    left = mix((244, 218, 188), (146, 122, 112), np.clip(0.8 * dirt + 0.6 * speck * (0.4 + dirt), 0, 0.9))
    right = mix((62, 34, 46), (182, 156, 136), smooth(0.36, 0.78, 0.45 * speck + 0.5 * noise(u / 0.55, v / 0.55, 68) + 0.5 * noise(u / 1.4, v / 1.4, 69)
                                                      + 0.35 * smooth(8.9, 10.2, u)))
    colour = np.where((v < 4.05)[..., None], back, np.where((stem > 0.5)[..., None], right, left))
    colour = mix(colour, (56, 22, 40), 0.8 * (1 - smooth(0.05, 0.65, from_foot(u, v, (F_OUTLINE,)))) * (v > 4.0))
    return mix(colour, (252, 236, 212), 0.85 * edge)


def a_face(u, v):
    colour = mix((255, 240, 216), (232, 206, 180), smooth(0.5, 0.85, cloud(u / 1.3, v / 1.3, 80)))
    colour = mix(colour, (176, 134, 120), 0.7 * blob(u, v, 1.15, 1.7, 0.75, 1.6, -10))
    fleck = smooth(0.74, 0.9, noise(u / 0.33, v / 0.45, 83)) * (u < 4)
    return mix(colour, (150, 118, 108), 0.6 * fleck)


def f_face(u, v):
    colour = mix((255, 241, 218), (236, 212, 188), smooth(0.5, 0.85, cloud(u / 1.4, v / 1.4, 90)))
    # The red ink left on it: down the stem, and on the middle serif.
    speck = 0.45 + 1.1 * noise(u / 0.21, v / 0.21, 97)
    stain = np.maximum(stroke(u, v, (3.0, 5.4), (4.8, 11.4), 0.9), blob(u, v, 7.8, 9.0, 0.9, 1.3))
    red = 0.26 * stain
    for cu, cv, ru, rv, turn, much in ((3.30, 6.55, 0.42, 0.75, 25, 0.50), (3.98, 8.45, 0.78, 1.15, -25, 0.90),
                                       (4.25, 10.1, 0.36, 0.55, 15, 0.40), (7.80, 8.95, 0.62, 0.72, 30, 0.75)):
        red = np.maximum(red, much * blob(u, v, cu, cv, ru, rv, turn) * speck)
    colour = mix(colour, (200, 76, 70), np.clip(red, 0, 0.75))
    return mix(colour, (152, 120, 110), 0.5 * smooth(0.55, 1, blob(u, v, 4.6, 11.2, 0.6, 1.3)))


def front_colour(piece):
    """The front of a piece of type: near black, warmer where the table's
    light comes back up at it."""
    def paint(u, down):
        x, z = piece.world(u, np.full_like(u, DEPTH))
        y = SHOULDER - down
        _, air = light_at(np.stack([x, y, z], -1), np.array([piece.s, 0.0, piece.c]), rays=48)
        air = air.reshape(u.shape)
        cast = cloud(u / 3.0, down / 1.1, 101 if piece is A else 105)
        colour = mix((36, 8, 28), (74, 28, 40), np.clip(0.10 + 0.7 * (cast - 0.45) + 0.55 * smooth(0.25, 1.0, air)
                                                         - 0.30 * smooth(6, 22, down), 0, 1))
        # Its corners, worn a little paler than its middle.
        corner = np.minimum(u, piece.width - u)
        colour = mix(colour, (112, 56, 54), 0.45 * (1 - smooth(0.0, 0.7, corner)))
        return mix(colour, (134, 78, 68), 0.5 * (1 - smooth(0.0, 0.8, down)))
    return paint


def side_colour(along, height):
    """The brass's side, unrolled: degrees round it, and height."""
    x, z = brass_ring(BRASS_R, along)
    grime = cloud(along / 1.2, height / 26, 120)
    # Metal: the table's red in it low down, dark above that, then the gold.
    up = height / BRASS_H
    colour = mix((88, 34, 42), (128, 60, 52), np.clip(0.2 + 0.6 * blob(up, 0 * up, 0.42, 0, 0.34) + 0.55 * smooth(0.6, 1.0, up)
                                                      + 0.6 * (grime - 0.5), 0, 1))
    # The F in it: its pale top, over its dark front.
    colour = mix(colour, (190, 150, 124), 0.42 * blob(along, height, 193, 10.6, 5.5, 2.6))
    colour = mix(colour, (58, 20, 36), 0.45 * blob(along, height, 192, 5.4, 6.0, 4.0))
    colour = mix(colour, (36, 10, 28), 0.9 * (1 - smooth(0.0, 3.8, height)))
    colour = mix(colour, (206, 140, 78), 0.7 * smooth(BRASS_H - 1.8, BRASS_H - 0.4, height))
    glint = blob(along, height, 178, 6.4, 0.6, 1.0)
    return shade(mix(colour, (250, 206, 130), np.clip(1.6 * glint, 0, 1)), pool(x, z))


GLARE_AT = (41.0, 1.0)          # on the disc: the middle of the lamp in it


def brass_colour(x, z):
    """The top of the brass: gold, going to cream where the lamp is in it."""
    r, along = np.hypot(x - BRASS_X, z - BRASS_Z), np.degrees(np.arctan2(z - BRASS_Z, x - BRASS_X)) % 360
    inner = smooth(BRASS_STEP + 0.35, BRASS_STEP - 0.35, r)
    ring_noise = noise(r / 0.9, along / 30, 160) - 0.5                      # the marks of the lathe
    speck = noise(x / 0.55, z / 0.55, 161) - 0.5
    outer = mix((176, 120, 56), (206, 152, 78), smooth(214, 180, along))
    middle = mix((190, 138, 68), (214, 166, 90), smooth(214, 180, along))
    colour = mix(outer, middle, inner)
    near = np.hypot((x - GLARE_AT[0]) / 21, (z - GLARE_AT[1]) / 17)
    colour = mix(colour, (255, 242, 204), 0.85 * (1 - smooth(0.0, 1.15, near)))
    # The step: dark on its way down, bright on its edge.
    colour = mix(colour, (112, 70, 40), 0.60 * (1 - smooth(0, 1.4, np.abs(r - BRASS_STEP - 0.9))) * (1 - 0.6 * smooth(1.2, 0.3, near)))
    colour = mix(colour, (255, 236, 184), 0.55 * (1 - smooth(0, 0.8, np.abs(r - BRASS_STEP + 0.5))))
    return shade(colour * (1 + 0.07 * ring_noise + 0.17 * speck)[..., None], pool(x, z))


def cover_colour(along, across):
    """The book's cover: yellow cloth, paler where it's worn and toward the lamp."""
    wear = cloud(along / 9, across / 9, 180)
    weave = noise(along / 1.1, across / 0.5, 182) - 0.5
    colour = mix((222, 184, 66), (246, 224, 124), np.clip(0.2 + 0.9 * (wear - 0.3) + 0.012 * along, 0, 1))
    colour = mix(colour, (250, 236, 168), 0.7 * (1 - smooth(0.2, 1.4, across)))          # its edge, rubbed
    colour = mix(colour, (186, 142, 48), 0.55 * (1 - smooth(0, 0.8, np.abs(across - 5.2))))  # and the hinge along it
    return colour * (1 + 0.09 * weave)[..., None]


def page_colour(along, height):
    lines = noise(along / 40, height / 0.42, 140)
    colour = mix((214, 172, 132), (252, 230, 196), smooth(0.2, 0.7, lines))
    return mix(colour, (150, 100, 70), 0.55 * (1 - smooth(0, 0.9, height - BOOK_HEIGHTS[1])) + 0.5 * smooth(-0.8, 0, height - BOOK_HEIGHTS[2]))


# ---------------------------------------------------------------------------
# 6. Textures


def to_palette(pixels, colours):
    """An image (0 to 255) in a few colours, chosen by k-means: the indices
    and the palette. Few colours get their error spread to its neighbours;
    many need only a little noise, to break up the bands."""
    flat = pixels.reshape(-1, 3)
    # To start: half of them spread from dark to light, then, one at a time,
    # whatever's farthest from the ones so far (so a small red mark on a grey
    # thing gets its red).
    order = np.argsort(flat @ (0.3, 0.59, 0.11), kind="stable")
    palette = flat[order[np.linspace(0, len(flat) - 1, colours // 2).astype(int)]]
    far = ((flat[:, None] - palette[None]) ** 2).sum(-1).min(1)
    while len(palette) < colours:
        palette = np.vstack([palette, flat[far.argmax()] + 0.01 * len(palette)])
        far = np.minimum(far, ((flat - palette[-1]) ** 2).sum(-1))
    for _ in range(12):
        nearest = nearest_of(palette, flat)
        for k in range(colours):
            if (nearest == k).any():
                palette[k] = flat[nearest == k].mean(0)
    palette = np.round(palette * 31 / 255) * 255 / 31           # as the N64 keeps them
    h, w = pixels.shape[:2]
    if colours > 16:
        noisy = flat + (RNG.random((len(flat), 1)) - 0.5) * 255 / 31
        return nearest_of(palette, noisy).reshape(h, w).astype(np.uint8), palette
    work, indices = pixels.astype(float).copy(), np.zeros((h, w), np.uint8)
    for y in range(h):
        for x in range(w):
            k = int(((palette - work[y, x]) ** 2).sum(1).argmin())
            indices[y, x] = k
            error = 0.8 * (work[y, x] - palette[k])
            for dx, dy, share in ((1, 0, 7), (-1, 1, 3), (0, 1, 5), (1, 1, 1)):
                if 0 <= x + dx < w and y + dy < h:
                    work[y + dy, x + dx] += error * share / 16
    return indices, palette


def nearest_of(palette, flat):
    return ((flat[:, None] - palette[None]) ** 2).sum(-1).argmin(1)


class Texture:
    """A surface's paint over a rectangle of its own flat (s, t): 64x64 of 16
    colours, or 64x32 of 256 (the same memory). With it, the colour to
    multiply it by. It's stored as bright as it goes, and that colour takes
    it back down: so a dark surface has all 32 levels of each channel to be
    dark in, not the lowest few."""

    def __init__(self, name, paint, s_range, t_range, height=64, colours=16, fine=4):
        self.name, self.s_range, self.t_range, self.width, self.height = name, s_range, t_range, 64, height
        # Texel centres run edge to edge, so two tiles that meet have the
        # same row of texels at the line, and no seam shows.
        step_s, step_t = (s_range[1] - s_range[0]) / 63, (t_range[1] - t_range[0]) / (height - 1)
        offsets = (np.arange(fine) + 0.5) / fine - 0.5
        s = s_range[0] + step_s * (np.arange(64)[:, None] + offsets).reshape(-1)
        t = t_range[0] + step_t * (np.arange(height)[:, None] + offsets).reshape(-1)
        pixels = paint(*np.meshgrid(s, t))
        pixels = pixels.reshape(height, fine, 64, fine, 3).mean((1, 3)).clip(0, 255)
        self.tint = np.maximum(pixels.reshape(-1, 3).max(0), 8.0)
        indices, palette = to_palette(pixels / self.tint * 255, colours)
        image = Image.fromarray(indices, "P")
        image.putpalette([int(round(c)) for colour in palette for c in colour])
        out = io.BytesIO()
        image.save(out, "PNG", bits=4 if colours <= 16 else 8)
        self.png, self.wrap = out.getvalue(), 33071         # clamp

    def uv(self, s, t):
        return (tuple((0.5 + (a - low) / (high - low) * (n - 1)) / n
                      for a, (low, high), n in ((s, self.s_range, self.width), (t, self.t_range, self.height))))


# ---------------------------------------------------------------------------
# 7. Meshes


class Mesh:
    """Triangles with one texture or none. A vertex: (x, y, z), its colour
    (sRGB, 0 to 255), its texture coordinates."""

    def __init__(self, name, texture=None, alpha=None):
        self.name, self.texture, self.alpha = name, texture, alpha
        self.triangles = []

    def add(self, *corners):
        self.triangles.append(corners)

    def flat(self, points, flat_uv):
        """A corner for each point, from its texture's own (s, t) there."""
        tint = tuple(self.texture.tint)
        return [(tuple(float(c) for c in p), tint, self.texture.uv(*st)) for p, st in zip(points, flat_uv)]


class Thing:
    """A node: meshes that belong together, the frame they hang from (its
    origin and axes in the world, as they were modelled), how far they're
    turned in it about its X axis, and its extras."""

    def __init__(self, name, meshes, frame=None, turned=0.0, extras=None):
        self.name, self.meshes = name, meshes
        self.frame = np.eye(4) if frame is None else frame
        self.turned, self.extras = turned, extras or {}

    def placed(self, more=0.0):
        """The frame, turned (and by so much more)."""
        a = math.radians(self.turned + more)
        turn = np.array([[1, 0, 0, 0], [0, math.cos(a), -math.sin(a), 0], [0, math.sin(a), math.cos(a), 0], [0, 0, 0, 1]])
        return self.frame @ turn

    def where(self, points, more=0.0):
        """Where the thing's points are, once it's turned."""
        points = np.asarray(points, float)
        moved = self.placed(more) @ np.linalg.inv(self.frame)
        return points @ moved[:3, :3].T + moved[:3, 3]


def cost_on_screen(place):
    """What a flat triangle costs, by its rows on the screen, given how to put
    its corners in the world."""
    def cost(triangle):
        y = to_screen([place(p) for p in triangle])[:, 1].clip(0, SCREEN_H)
        return y.max() - y.min() + 1.1
    return cost


def strip(near, far):
    """Triangles between two lines of points that run the same way, with not
    necessarily as many: indices, as (line, index)."""
    out, i, j = [], 0, 0
    def along(line, k):
        return k / max(len(line) - 1, 1)
    while i < len(near) - 1 or j < len(far) - 1:
        if j == len(far) - 1 or (i < len(near) - 1 and along(near, i + 1) <= along(far, j + 1)):
            out.append(((0, i), (0, i + 1), (1, j)))
            i += 1
        else:
            out.append(((0, i), (1, j + 1), (1, j)))
            j += 1
    return out


def brass_ring(radius, along):
    a = np.radians(along)
    return BRASS_X + radius * np.cos(a), BRASS_Z + radius * np.sin(a)


def tiled_level(name, outline, height, paint, columns, rows):
    """A level surface, cut into tiles with a texture each. The tiles run
    square to the screen, along what's level on it, and are cut where these
    columns and rows of the screen's pixels fall on the surface, so each
    covers about as many of them. Gives a mesh for each, and all their
    vertices."""
    level = PHOTO_TURN[0]
    size = math.hypot(level[0], level[2])
    c, s = level[0] / size, level[2] / size
    turn = lambda p: (c * p[0] + s * p[1], -s * p[0] + c * p[1])
    place = lambda p: (c * p[0] - s * p[1], height, s * p[0] + c * p[1])

    flat = [tuple(turn(p) for p in piece) for piece in triangulate([tuple(map(float, p)) for p in outline])]
    cuts = [[turn(from_screen(x, SCREEN_H / 2, height))[0] for x in columns],
            [turn(from_screen(SCREEN_W / 2, y, height))[1] for y in rows]]
    for axis in (0, 1):
        for k, value in enumerate(cuts[axis]):
            # Nudged clear of the corners it would only just miss: those
            # leave slivers.
            corners = np.array(sorted({p[axis] for piece in flat for p in piece}))
            nudges = value + np.linspace(-0.8, 0.8, 65)
            cuts[axis][k] = float(max(nudges, key=lambda v: np.abs(corners - v).min()))
            flat = split(flat, axis, cuts[axis][k])

    def tile_of(piece):
        return tuple(sum(sum(p[k] for p in piece) / len(piece) > value for value in cuts[k]) for k in (0, 1))
    # Each tile's pieces joined up again, keeping only the corners that
    # matter: the surface's own, those where a cut meets its border, and
    # those where two cuts cross. Its neighbour across a cut keeps the same.
    border = {key(p) for loop in outlines(flat) for p in loop}
    crossings = {key((a, b)) for a in cuts[0] for b in cuts[1]}
    tiles = {}
    for piece in flat:
        tiles.setdefault(tile_of(piece), []).append(piece)
    flat = []
    for together in tiles.values():
        for loop in outlines(together):
            flat += triangulate([p for p in loop if key(p) in border or key(p) in crossings])
    flat = flip_to_cheapest(flat, cost_on_screen(place), lambda a, b: tile_of(a) == tile_of(b))

    tiles = {}
    for t in flat:
        tiles.setdefault(tile_of(t), []).append(t)
    meshes, points = [], {key(place(p)): place(p) for t in flat for p in t}
    for tile, members in sorted(tiles.items()):
        window = [(min(p[k] for t in members for p in t), max(p[k] for t in members for p in t)) for k in (0, 1)]
        def flat_paint(s_, t_):
            x, _, z = place((s_, t_))
            return paint(x, z)
        label = f"{name} {tile[0]} {tile[1]}"
        mesh = Mesh(label, Texture(label, flat_paint, *window, height=32, colours=256))
        for t in members:
            mesh.add(*mesh.flat([place(p) for p in t], t))
        meshes.append(mesh)
    return meshes, list(points.values())


def brass_outline(radius):
    """The disc's outline, as it's drawn: in chords."""
    return [brass_ring(radius, d) for d in range(0, 360, BRASS_SEGMENT)]


def table_meshes():
    """The table, out to the set's edge, less what's under the book and the
    disc (but not the type, which can move). Its vertices are given too:
    what stands on it stands on those."""
    a, b = BOOK_FOOT
    clear = clip(SET_EDGE, tuple(a), tuple(b))
    return tiled_level("table", bite(clear, brass_outline(BRASS_R)), 0.0, table_colour,
                       (50, 114, 178, 242, 306), (0, 48, 96, 144, 192, 240))


def points_between(points, p, q, height=0.0):
    """A level surface's vertices from p to q (both included), in order."""
    p, q = np.array([p[0], height, p[1]]), np.array([q[0], height, q[1]])
    d = q - p
    found = []
    for x in points:
        t = float((np.array(x) - p) @ d / (d @ d))
        if -1e-6 <= t <= 1 + 1e-6 and np.linalg.norm(np.array(x) - p - t * d) < 1e-4:
            found.append((t, x))
    return [x for _, x in sorted(found)]


def letter_meshes(piece, letter, face_paint, shoulder_paint):
    """The top of a piece of type: the letter's face, the slopes down from it,
    and the shoulder it stands on."""
    outer, holes = letter[0], letter[1:]
    def at(height):
        def place(p):
            x, z = piece.world(*p)
            return float(x), height, float(z)
        return place

    high_v, low_v = min(p[1] for p, _ in outer), max(p[1] for p, _ in outer)
    face = Mesh(f"{piece.name} face", Texture(f"{piece.name} face", face_paint, (0, piece.width), (high_v, low_v)))
    flat = triangulate([p for p, _ in outer], [[p for p, _ in h] for h in holes])
    place = at(SHOULDER + RAISE)
    for t in flip_to_cheapest(flat, cost_on_screen(place)):
        face.add(*face.flat([place(p) for p in t], t))

    # The slope down from the face: inked black, a little less so on top.
    walls = Mesh(f"{piece.name} slopes")
    high, low = at(SHOULDER + RAISE), at(SHOULDER)
    for outline, way in [(outer, 1)] + [(h, -1) for h in holes]:
        out = way * math.copysign(1, area([p for p, _ in outline]))
        for i in range(len(outline)):
            (p, pf), (q, qf) = outline[i - 1], outline[i]
            n = np.array([q[1] - p[1], p[0] - q[0]]) * out
            n = n / np.hypot(*n)                    # the way this slope faces, seen from above
            toward = max(0.0, float(n @ np.array([0.78, -0.62])))
            top = mix((74, 30, 46), (196, 158, 138), 0.75 * toward)
            foot = mix((34, 8, 30), (110, 78, 78), 0.75 * toward)
            sheen = max(0.0, float(n @ np.array([-0.95, 0.05])))         # wet ink, on the left ones
            top, foot = mix(top, (122, 60, 64), 0.7 * sheen), mix(foot, (48, 16, 36), 0.7 * sheen)
            pt, qt = (high(p), tuple(top), None), (high(q), tuple(top), None)
            pb, qb = (low(pf), tuple(foot), None), (low(qf), tuple(foot), None)
            if math.dist(pt[0], qb[0]) < math.dist(qt[0], pb[0]):
                walls.add(pt, qt, qb); walls.add(pt, qb, pb)
            else:
                walls.add(pt, qt, pb); walls.add(qt, qb, pb)

    # The shoulder the letter stands on, its foot cut out of it.
    front = DEPTH - CHAMFER
    shoulder = Mesh(f"{piece.name} shoulder", Texture(f"{piece.name} shoulder", shoulder_paint, (0, piece.width), (0, front)))
    border = [(0, 0), (0, front), (piece.width / 3, front), (2 * piece.width / 3, front), (piece.width, front), (piece.width, 0)]
    border = [tuple(map(float, p)) for p in border]
    flat = triangulate(border, [[f for _, f in outer]])
    for h in holes:
        flat += triangulate([f for _, f in h])
    for t in flip_to_cheapest(flat, cost_on_screen(low)):
        shoulder.add(*shoulder.flat([low(p) for p in t], t))
    return [face, walls, shoulder]


def body_meshes(piece):
    """The body of a piece of type: its worn front edge, its front, and its
    other three sides, down to a foot that's on the table when it's flat."""
    front, drop = DEPTH - CHAMFER, SHOULDER - CHAMFER
    def at(u, v, y):
        x, z = piece.world(u, v)
        return float(x), float(y), float(z)
    us = [0.0, piece.width / 3, 2 * piece.width / 3, piece.width]
    glow = [(236, 206, 178), (255, 240, 216), (240, 214, 186), (255, 244, 222)]
    dim = lambda c: tuple(0.86 * x for x in c)
    edge = Mesh(f"{piece.name} edge")
    for i in range(3):
        a, b = (at(us[i], front, SHOULDER), glow[i], None), (at(us[i + 1], front, SHOULDER), glow[i + 1], None)
        c, d = (at(us[i], DEPTH, drop), dim(glow[i]), None), (at(us[i + 1], DEPTH, drop), dim(glow[i + 1]), None)
        edge.add(a, b, d); edge.add(a, d, c)

    face = Mesh(f"{piece.name} front", Texture(f"{piece.name} front", front_colour(piece), (0, piece.width), (0, SHOULDER)))
    high = [face.flat([at(u, DEPTH, drop)], [(u, CHAMFER)])[0] for u in us]
    low = [face.flat([at(u, DEPTH, 0)], [(u, SHOULDER)])[0] for u in (0.0, piece.width)]
    for t in strip(high, low):
        face.add(*[(high, low)[line][k] for line, k in t])

    sides = Mesh(f"{piece.name} sides")
    pale, dark = (96, 46, 58), (30, 7, 28)
    for u in (0.0, piece.width):
        high = [(at(u, v, y), pale, None) for v, y in ((0, SHOULDER), (front, SHOULDER), (DEPTH, drop))]
        low = [(at(u, v, 0), dark, None) for v in (0, DEPTH)]
        for t in strip(high, low):
            sides.add(*[(high, low)[line][k] for line, k in t])
    a, b = (at(0, 0, SHOULDER), pale, None), (at(piece.width, 0, SHOULDER), pale, None)
    c, d = (at(0, 0, 0), dark, None), (at(piece.width, 0, 0), dark, None)
    sides.add(a, b, d); sides.add(a, d, c)
    return [edge, face, sides]


def type_thing(piece, meshes, tips, **more):
    """A piece of type as a thing that can tip over one of its feet, right
    (tips=1) or left (-1): its origin on that foot, its X axis along it, so a
    turn about that tips it that way."""
    x, z = piece.world(piece.width if tips > 0 else 0.0, DEPTH / 2)
    toward_us = np.array([piece.s, 0.0, piece.c])
    axis, up = -tips * toward_us, np.array([0.0, 1.0, 0.0])
    frame = np.eye(4)
    frame[:3, 0], frame[:3, 1], frame[:3, 2], frame[:3, 3] = axis, up, np.cross(axis, up), (x, 0.0, z)
    return trimmed(Thing(piece.name, meshes, frame, **more))


def brass_meshes(points):
    """The disc: its side, its bevel, and its top, as far as the set goes."""
    lip, rim = BRASS_H - BRASS_BEVEL * 0.5, BRASS_R - BRASS_BEVEL
    top, top_points = tiled_level("brass", within_set(brass_outline(rim)), BRASS_H, brass_colour,
                                  (322,), (96, 144, 192, 236))
    chords = []
    for a in range(0, 360, BRASS_SEGMENT):
        b = a + BRASS_SEGMENT
        foot = points_between(points, brass_ring(BRASS_R, a), brass_ring(BRASS_R, b))
        above = points_between(top_points, brass_ring(rim, a), brass_ring(rim, b), BRASS_H)
        if len(foot) > 1 and len(above) > 1:        # inside the set
            chords.append((a, b, foot, above))
    span = min(c[0] for c in chords), max(c[1] for c in chords)
    side = Mesh("brass side", Texture("brass side", side_colour, span, (lip, 0.0)))
    bevel = Mesh("brass bevel")

    for a, b, foot, above in chords:
        pa, pb = np.array(brass_ring(BRASS_R, a)), np.array(brass_ring(BRASS_R, b))
        def along(p):
            return a + BRASS_SEGMENT * float((np.array([p[0], p[2]]) - pa) @ (pb - pa) / ((pb - pa) @ (pb - pa)))
        # The side, down to the table's own edge there.
        high = [(p[0], lip, p[2]) for p in (foot[0], foot[-1])]
        lines = [[side.flat([p], [(along(p), p[1])])[0] for p in line] for line in (high, foot)]
        for t in strip(high, foot):
            side.add(*[lines[line][k] for line, k in t])
        # The bevel, which catches the light.
        lines = [[(p, bevel_colour(p, up), None) for p in line] for line, up in ((above, 1), (high, 0))]
        for t in strip(above, high):
            bevel.add(*[lines[line][k] for line, k in t])
    return [side, bevel] + top


def bevel_colour(p, up):
    lit = smooth(26, 6, math.hypot(p[0] - 32.0, p[2] + 4.0))
    dull, bright = mix((158, 92, 50), (236, 184, 120), lit), mix((214, 152, 72), (255, 238, 196), lit)
    return tuple(float(v) for v in shade(bright if up else dull, pool(p[0], p[2])))


# The glare: where its middle is and half its width, in degrees round the
# disc; how much of what's under it it covers; and how far it swings.
GLARE_ALONG, GLARE_WIDTH, GLARE_ALPHA, GLARE_SWING = 181.0, 15.0, 0.75, 6.0


def glare_thing():
    """The lamp in the brass: a wedge of light on the disc, of the kind turned
    metal shows. It swings about the disc's axis in time with the camera, a
    little further than the camera goes, so it slides over the metal as a
    reflection does."""
    mesh = Mesh("glare", alpha=GLARE_ALPHA)
    columns = [(-1.0, 0.0), (-0.42, 0.55), (0.0, 1.0), (0.42, 0.55), (1.0, 0.0)]
    rows = [(BRASS_R - 2.0, 0.0), (BRASS_STEP + 1, 1.0), (BRASS_STEP - 17, 0.0)]
    def corner(i, j):
        (across, a), (radius, b) = columns[i], rows[j]
        x, z = brass_ring(radius, GLARE_ALONG + across * GLARE_WIDTH)
        # A millimetre clear of the metal: far more than the depth buffer needs here.
        return (float(x), BRASS_H + 1.0, float(z)), (255.0, 250.0, 226.0, a * b), None
    for i in range(len(columns) - 1):
        for j in range(len(rows) - 1):
            p, q, r, s = corner(i, j), corner(i + 1, j), corner(i, j + 1), corner(i + 1, j + 1)
            if p[1][3] + s[1][3] > q[1][3] + r[1][3]:
                mesh.add(p, q, s); mesh.add(p, s, r)
            else:
                mesh.add(p, q, r); mesh.add(q, s, r)
    # Its X axis points straight down the disc's own axis.
    frame = np.array([[0, 1, 0, BRASS_X], [-1, 0, 0, BRASS_H], [0, 0, 1, BRASS_Z], [0, 0, 0, 1]], float)
    return Thing("glare", [mesh], frame, extras={"behaviors": [{"kind": "swing", "degrees": GLARE_SWING, "seconds": SWAY_SECONDS}]})


BOOK_LENGTHS = 6            # it's cut so many times along, for the light to fade over


def book_meshes(points):
    """The book: as much of its near side and its cover as the set takes in."""
    foot = points_between_line(points, *BOOK_FOOT)
    a, b = (np.array([p[0], p[2]]) for p in (foot[0], foot[-1]))
    length = float(np.linalg.norm(b - a))
    left = np.array([b[1] - a[1], a[0] - b[0]]) / length
    left = left if left[0] < 0 else -left
    h = BOOK_HEIGHTS
    shares = [k / BOOK_LENGTHS for k in range(BOOK_LENGTHS + 1)]

    def at(share, y, across=0.0):
        p = a + share * (b - a) + across * left
        return float(p[0]), float(y), float(p[1])
    # It's up off the table, and pale: it keeps some of the light.
    light = lambda x, z: 0.42 + 0.58 * pool(x, z)
    def lit(p, colour):
        return tuple(float(c) for c in shade(colour, light(p[0], p[2]), PAPER_SHADOW))
    def band(mesh, high, low):
        for t in strip(high, low):
            mesh.add(*[(high, low)[line][k] for line, k in t])
    def lying(paint):
        """A paint of the book's own (length along, and height or distance
        across), in the light where it is."""
        def lit_paint(s, t):
            x, z = a[0] + s / length * (b - a)[0], a[1] + s / length * (b - a)[1]
            return shade(paint(s, t), light(x, z), PAPER_SHADOW)
        return lit_paint

    yellow = np.array([228.0, 192.0, 62.0])
    def line(y, much):
        return [(p, lit(p, yellow * much), None) for p in (at(s, y) for s in shares)]
    edges = Mesh("book edges")
    band(edges, line(h[1], 0.98), [(p, lit(p, yellow * 0.62), None) for p in foot])     # the lower cover's
    band(edges, line(h[3], 1.0), line(h[2], 0.80))                                      # the upper's

    pages = Mesh("book pages", Texture("book pages", lying(page_colour), (0, length), (h[2], h[1]), height=32))
    band(pages, *[[pages.flat([at(s, y)], [(s * length, y)])[0] for s in shares] for y in (h[2], h[1])])

    # The cover, as far across as the set goes.
    near = [(p[0], p[2]) for p in (at(s, h[3]) for s in shares)]
    across = lambda p: float((np.array(p) - a) @ left)
    corners = [tuple(q) for q in (a, b, b + 200 * left, a + 200 * left)]
    far = [p for p in within_set(corners) if across(p) > 1e-6]
    middle = np.mean(near + far, 0)
    outline = sorted(near + far, key=lambda p: math.atan2(p[1] - middle[1], p[0] - middle[0]))
    flat = [(float((np.array(p) - a) @ (b - a)) / length, across(p)) for p in outline]
    top = Mesh("book cover", Texture("book cover", lying(cover_colour), (0, length), (0, max(w for _, w in flat))))
    for t in triangulate(outline):
        top.add(*top.flat([(p[0], h[3], p[1]) for p in t], [flat[outline.index(p)] for p in t]))
    return [edges, pages, top]


def points_between_line(points, a, b):
    """The table's vertices along the whole line through a and b, in order."""
    d = (b - a) / np.linalg.norm(b - a)
    found = []
    for p in points:
        q = np.array([p[0], p[2]]) - a
        if abs(q[0] * d[1] - q[1] * d[0]) < 1e-4:
            found.append((float(q @ d), p))
    return [p for _, p in sorted(found)]


def trimmed(thing, reach=15.0, scale=2):
    """The thing without the triangles that no view sees (they face away, or
    are behind the rest of it), wherever it's turned to: as it stands, and as
    far either way as something might push it."""
    parts = [(m, k) for m in thing.meshes for k in range(len(m.triangles))]
    corners = np.array([[c[0] for c in m.triangles[k]] for m, k in parts])
    seen = np.zeros(len(parts), bool)
    for more in (-reach, -reach / 2, 0.0, reach / 2, reach):
        moved = thing.where(corners, more)
        for seen_from in FRAMED:
            seen |= visible(to_screen(moved, seen_from) * (scale, scale, 1))
    for mesh in thing.meshes:
        mesh.triangles = [mesh.triangles[k] for (m, k), s in zip(parts, seen) if m is mesh and s]
    return thing


def visible(corners):
    """Which of some triangles, (x, y, depth) at each corner, aren't hidden by
    the others."""
    low, high = corners[..., :2].min((0, 1)), corners[..., :2].max((0, 1))
    corners = corners - (math.floor(low[0]), math.floor(low[1]), 0)
    w, h = (int(v) + 3 for v in high - low)
    depth, who = np.full((h, w), np.inf), np.full((h, w), -1)
    for n, p in enumerate(corners):
        x, y, inverse = p[:, 0], p[:, 1], 1 / p[:, 2]
        x0, x1, y0, y1 = int(x.min()), int(x.max()) + 1, int(y.min()), int(y.max()) + 1
        whole = (y[1] - y[2]) * (x[0] - x[2]) + (x[2] - x[1]) * (y[0] - y[2])
        if abs(whole) < 1e-9:
            continue
        px, py = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
        a = ((y[1] - y[2]) * (px - x[2]) + (x[2] - x[1]) * (py - y[2])) / whole
        b = ((y[2] - y[0]) * (px - x[2]) + (x[0] - x[2]) * (py - y[2])) / whole
        c = 1 - a - b
        z = 1 / np.maximum(a * inverse[0] + b * inverse[1] + c * inverse[2], 1e-9)
        window = depth[y0:y1 + 1, x0:x1 + 1]
        nearer = (a >= 0) & (b >= 0) & (c >= 0) & (z < window)
        window[nearer] = z[nearer]
        who[y0:y1 + 1, x0:x1 + 1][nearer] = n
    seen = np.zeros(len(corners), bool)
    seen[np.unique(who[who >= 0])] = True
    # A sliver can fall between the samples: it's seen if its middle is in
    # front of whatever was drawn there.
    middle = corners.mean(1)
    seen |= middle[:, 2] < depth[middle[:, 1].astype(int), middle[:, 0].astype(int)] * 1.0005
    return seen


# ---------------------------------------------------------------------------
# 8. The .glb


def to_linear(colour):
    c = np.asarray(colour, float).clip(0, 255) / 255
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def write_glb(things, path):
    binary, views, accessors = bytearray(), [], []

    def view(data, target=None):
        while len(binary) % 4:
            binary.append(0)
        views.append({"buffer": 0, "byteOffset": len(binary), "byteLength": len(data), **({"target": target} if target else {})})
        binary.extend(data)
        return len(views) - 1

    def accessor(values, kind, form, component, target):
        values = np.asarray(values, form)
        entry = {"bufferView": view(values.tobytes(), target), "componentType": component, "count": len(values), "type": kind}
        if kind == "VEC3":
            entry["min"], entry["max"] = values.min(0).tolist(), values.max(0).tolist()
        accessors.append(entry)
        return len(accessors) - 1

    gltf = {"asset": {"version": "2.0", "generator": "make_type_scene.py"}, "scene": 0,
            "extensionsUsed": ["KHR_materials_unlit"], "materials": [], "meshes": [], "nodes": [],
            "textures": [], "images": [], "samplers": []}
    slots = {}

    def add_mesh(mesh, frame):
        """One mesh, its points in the frame it hangs from: its number."""
        material = {"name": mesh.name, "doubleSided": True, "extensions": {"KHR_materials_unlit": {}},
                    "pbrMetallicRoughness": {"baseColorFactor": [1.0, 1.0, 1.0, 1.0 if mesh.alpha is None else mesh.alpha],
                                             "metallicFactor": 0.0}}
        if mesh.alpha is not None:
            material["alphaMode"] = "BLEND"
        if mesh.texture is not None:
            if mesh.texture.name not in slots:
                slots[mesh.texture.name] = len(gltf["textures"])
                gltf["samplers"].append({"magFilter": 9729, "minFilter": 9729, "wrapS": mesh.texture.wrap, "wrapT": mesh.texture.wrap})
                gltf["images"].append({"name": mesh.texture.name, "mimeType": "image/png", "bufferView": view(mesh.texture.png)})
                gltf["textures"].append({"source": len(gltf["images"]) - 1, "sampler": len(gltf["samplers"]) - 1})
            material["pbrMetallicRoughness"]["baseColorTexture"] = {"index": slots[mesh.texture.name]}
        gltf["materials"].append(material)
        vertices, indices = {}, []
        for triangle in mesh.triangles:
            for p, colour, uv in triangle:
                k = (key(p), tuple(round(c, 2) for c in colour), None if uv is None else key(uv))
                vertices.setdefault(k, (len(vertices), p, colour, uv))
                indices.append(vertices[k][0])
        ordered = sorted(vertices.values(), key=lambda v: v[0])
        # Rounded to a tenth of a micron, so shared corners are the same number.
        undo = np.linalg.inv(frame)
        own = lambda p: [round(float(c) * METRES, 7) for c in (undo @ (*p, 1.0))[:3]]
        attributes = {"POSITION": accessor([own(v[1]) for v in ordered], "VEC3", "<f4", 5126, 34962)}
        if mesh.alpha is None:
            attributes["COLOR_0"] = accessor([to_linear(v[2]) for v in ordered], "VEC3", "<f4", 5126, 34962)
        else:
            attributes["COLOR_0"] = accessor([[*to_linear(v[2][:3]), v[2][3]] for v in ordered], "VEC4", "<f4", 5126, 34962)
        if mesh.texture is not None:
            attributes["TEXCOORD_0"] = accessor([v[3] for v in ordered], "VEC2", "<f4", 5126, 34962)
        gltf["meshes"].append({"name": mesh.name, "primitives": [{
            "attributes": attributes, "indices": accessor(indices, "SCALAR", "<u2", 5123, 34963),
            "material": len(gltf["materials"]) - 1, "mode": 4}]})
        return len(gltf["meshes"]) - 1

    roots = []
    for thing in things:
        placed = thing.placed()
        placed[:3, 3] *= METRES
        node = {"name": thing.name, "children": []}
        if not np.allclose(placed, np.eye(4)):
            node["matrix"] = placed.T.reshape(-1).tolist()
        if thing.extras:
            node["extras"] = thing.extras
        gltf["nodes"].append(node)
        roots.append(len(gltf["nodes"]) - 1)
        for mesh in thing.meshes:
            if mesh.triangles:
                gltf["nodes"].append({"name": mesh.name, "mesh": add_mesh(mesh, thing.frame)})
                node["children"].append(len(gltf["nodes"]) - 1)

    m = np.eye(4)
    m[:3, :3], m[:3, 3] = PHOTO_TURN.T, EYE * METRES
    u, _, vt = np.linalg.svd(m[:3, :3])                     # exactly a rotation
    m[:3, :3] = u @ vt
    gltf["cameras"] = [{"type": "perspective", "perspective": {
        "yfov": 2 * math.atan(SCREEN_H / 2 / FOCAL), "aspectRatio": 1.3333, "znear": 20 * METRES, "zfar": 400 * METRES}}]
    gltf["nodes"].append({"name": "camera", "camera": 0, "matrix": m.T.reshape(-1).tolist()})
    gltf["nodes"].append({"name": "focus", "translation": (FOCUS * METRES).tolist()})
    roots += [len(gltf["nodes"]) - 2, len(gltf["nodes"]) - 1]
    gltf["scenes"] = [{"name": "type", "nodes": roots, "extras": {"background": "#2a0c22"}}]
    while len(binary) % 4:
        binary.append(0)
    gltf.update(bufferViews=views, accessors=accessors, buffers=[{"byteLength": len(binary)}])
    text = json.dumps(gltf, separators=(",", ":")).encode()
    text += b" " * (-len(text) % 4)
    with open(path, "wb") as f:
        f.write(struct.pack("<III", 0x46546C67, 2, 28 + len(text) + len(binary)))
        f.write(struct.pack("<II", len(text), 0x4E4F534A) + text)
        f.write(struct.pack("<II", len(binary), 0x004E4942) + binary)


def main():
    table, points = table_meshes()
    # The set, which nothing gets behind: drawn in this order, each over the last.
    behind = {"background": True}
    things = [Thing("table", table, extras=behind), Thing("book", book_meshes(points), extras=behind),
              Thing("brass", brass_meshes(points), extras=behind)]
    # The type. The nearer first: a pixel hidden behind what's drawn costs less than one drawn over.
    things.append(type_thing(F, letter_meshes(F, [F_OUTLINE], f_face, f_shoulder) + body_meshes(F), 1, turned=F_LEAN,
                             extras={"behaviors": [{"kind": "swing", "degrees": F_LEAN, "seconds": F_SECONDS}]}))
    things.append(type_thing(A, letter_meshes(A, [A_OUTLINE, A_HOLE], a_face, a_shoulder) + body_meshes(A), -1))
    things.append(glare_thing())
    write_glb(things, OUT)
    meshes = [m for t in things for m in t.meshes if m.triangles]
    print(f"{OUT}: {sum(len(m.triangles) for m in meshes)} triangles in {len(meshes)} meshes, "
          f"{len({m.texture.name for m in meshes if m.texture})} textures")


if __name__ == "__main__":
    main()
