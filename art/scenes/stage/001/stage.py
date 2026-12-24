"""Alex's fishing stage, for the title screen: the little shed on stilts at
the water's edge near his house on Fogo Island, from his Vine of
2016-12-11, in snow and mist; choppy water rolling in. Built as an N64
game would have it.

    cd art && uv run --group render scenes/stage/001/stage.py

writes scene.glb beside it (REQUIREMENTS.md), and its textures in
build/scenes/stage-001/ to look at.

Two new things: moving water, and a waterline. The sea is a tiled plane,
its whitecaps a texture, that slides toward the shore by one tile and
starts over (a mover, as the escalator's steps): the waves roll in
forever, seamlessly. The land drops steeply into the water at its edge, so
the two surfaces cross at a sharp angle there, which the depth buffer
holds (a shallow one would flicker). Fog for the mist, as house 002.

In metres. Blender's axes: X to the right (east), Y away from the camera
(north), Z up; the sea at z = 0."""

import math
import random
from pathlib import Path

import bpy
import numpy as np
from PIL import Image

ART = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent / "scene.glb"
BUILD = ART / "build" / "scenes" / "stage-001"
BUILD.mkdir(parents=True, exist_ok=True)

random.seed(2016_12_11)
np.random.seed(2016_12_11)

# ---------------------------------------------------------------------------
# Where things are

CAMERA_XY = (1.5, 0.0)
CAMERA_HEIGHT = 2.6                     # above the ground there: up on the rocks
LOOK_AT = (-3.4, 24.0, 0.6)
FOCUS = (-2.0, 20.0, 1.0)
FOV_DEGREES = 34

FOG_NEAR = 12.0
FOG_FAR = 160.0
FOG_COLOUR = "b6bec4"

STAGE = (-3.0, 24.0)                    # its middle
STAGE_YAW = math.radians(-50)           # its long axis, toward the door's end
STAGE_LENGTH = 6.0
STAGE_DEPTH = 3.6
FLOOR_Z = 0.9
WALL_HEIGHT = 2.0
ROOF_PITCH = math.radians(16)
EAVE = 0.25

SEA_TILE = 5.0                          # the whitecaps' texture, once across this
SEA_SECONDS = 4.0                       # to roll in one tile

# The land, at sea level round its edge (counterclockwise); it rises inland.
LAND = [(-40.0, -10.0), (45.0, -10.0), (45.0, 42.0), (18.0, 34.0), (8.0, 30.0), (1.5, 27.4), (-1.2, 26.4),
        (-5.6, 22.6), (-5.0, 18.5), (-2.2, 15.2), (-0.8, 11.0), (-2.6, 7.4), (-7.5, 4.6), (-18.0, 3.2),
        (-40.0, 2.6)]

ROCKS = [
    # centre, half-size across and along, height, turn
    ((-1.6, 22.4), (1.1, 0.8), 0.9, 0.3), ((0.6, 24.8), (1.0, 0.8), 0.8, 1.0), ((2.8, 26.6), (1.2, 0.8), 0.7, 2.0),
    ((-4.6, 20.6), (0.9, 0.7), 0.7, 1.4), ((5.2, 24.4), (1.3, 0.9), 0.8, 0.6), ((8.4, 25.6), (1.4, 0.9), 0.7, 2.2),
    ((11.6, 27.4), (1.5, 1.0), 0.8, 1.1), ((14.6, 28.6), (1.4, 0.9), 0.7, 0.2), ((7.0, 21.4), (1.0, 0.7), 0.6, 1.7),
    ((3.2, 19.4), (0.9, 0.6), 0.5, 0.8), ((1.0, 15.8), (1.7, 1.2), 1.1, 0.4), ((0.6, 11.6), (0.9, 0.6), 0.5, 2.6),
    ((4.4, 12.2), (1.1, 0.8), 0.6, 1.3), ((-0.4, 9.2), (1.4, 1.0), 0.9, 0.9), ((-1.2, 13.4), (1.1, 0.8), 0.7, 2.3),
    ((3.0, 8.2), (1.4, 0.9), 0.8, 0.5), ((5.6, 9.6), (1.3, 0.9), 0.7, 1.9), ((-2.8, 17.0), (1.0, 0.7), 0.6, 0.1),
    ((-14.0, 14.0), (1.2, 0.8), 0.6, 1.2), ((-5.0, 25.4), (1.2, 0.9), 1.0, 0.7), ((-3.0, 26.8), (1.0, 0.8), 0.9, 1.9),
]
ROCK_SIDES = 6

# ---------------------------------------------------------------------------
# Colours (sRGB as written)


def srgb(hex_colour):
    out = []
    for i in (0, 2, 4):
        s = int(hex_colour[i:i + 2], 16) / 255
        out.append(s / 12.92 if s <= 0.04045 else ((s + 0.055) / 1.055) ** 2.4)
    return np.array(out)


PLAIN = {
    "red_side": srgb("7a4a46"),
    "grey_end": srgb("5a5250"),
    "window_frame": srgb("e0dcd8"),
    "window_glass": srgb("1e2228"),
    "door": srgb("4e4644"),
    "porthole": srgb("c8ccd0"),
    "roof": srgb("e8eef2"),
    "underside": srgb("2a2422"),
    "post": srgb("2e2624"),
    "pole": srgb("8a8280"),
    "rock": srgb("4a3e36"),
    "rock_snow": srgb("d8d6da"),
    "shingle": srgb("2c2420"),
}

# ---------------------------------------------------------------------------
# Textures


def save_texture(name, pixels):
    pixels = np.clip(np.round(pixels), 0, 255).astype(np.uint8)
    mode = "L" if pixels.ndim == 2 else "RGB"
    path = BUILD / f"{name}.png"
    Image.fromarray(pixels, mode).save(path)
    Image.fromarray(pixels, mode).resize((pixels.shape[1] * 8, pixels.shape[0] * 8), Image.NEAREST).save(
        BUILD / f"{name}-8x.png")
    return path, float(pixels.mean()) / 255


def smooth_noise(height, width, cells_y, cells_x=None):
    cells_x = cells_x or cells_y
    grid = np.random.rand(cells_y, cells_x)
    ys = np.arange(height) * cells_y / height
    xs = np.arange(width) * cells_x / width
    y0 = np.floor(ys).astype(int)
    x0 = np.floor(xs).astype(int)
    fy = (ys - y0)[:, None]
    fx = (xs - x0)[None, :]
    fy = fy * fy * (3 - 2 * fy)
    fx = fx * fx * (3 - 2 * fx)
    y1 = (y0 + 1) % cells_y
    x1 = (x0 + 1) % cells_x
    a, b = grid[y0][:, x0], grid[y0][:, x1]
    c, d = grid[y1][:, x0], grid[y1][:, x1]
    return a * (1 - fx) * (1 - fy) + b * fx * (1 - fy) + c * (1 - fx) * fy + d * fx * fy


def siding_texture():
    """Clapboard, grey (multiplied by each wall's colour): 8 boards to the
    repeat, 4 texels each, a shadow under each."""
    t = np.zeros((32, 32))
    rows = [236, 232, 226, 196]
    for y in range(32):
        t[y, :] = rows[y % 4]
    t += 8 * (smooth_noise(32, 32, 4) - 0.5) + 3 * (np.random.rand(32, 32) - 0.5)
    return save_texture("siding", t)


SIDING_REPEAT = 1.0


def snow_texture():
    """Snow on rock: mostly snow, dark where it's thin."""
    snow = np.array([238, 236, 236], dtype=float)
    earth = np.array([110, 98, 92], dtype=float)
    a = smooth_noise(32, 32, 4)
    thin = 0.5 * np.clip((a - 0.62) * 2.5, 0, 1)[..., None]
    t = snow * (1 - thin) + earth * thin
    t *= 1 + 0.08 * (np.random.rand(32, 32, 1) - 0.5)
    return save_texture("snow", t)


SNOW_REPEAT = 4.0


def sea_texture():
    """The sea, a tile of it: slate, darker troughs, whitecaps in broken
    streaks along the waves (which run across, x)."""
    slate = np.array([88, 96, 104], dtype=float)
    trough = np.array([62, 68, 76], dtype=float)
    foam = np.array([196, 204, 210], dtype=float)
    y = np.arange(32)[:, None]
    wave = 0.5 + 0.5 * np.sin(2 * math.pi * (y / 32 * 3 + 0.25 * smooth_noise(32, 32, 2, 4)))
    t = slate * wave[..., None] + trough * (1 - wave[..., None])
    caps = (wave > 0.95) & (smooth_noise(32, 32, 4, 8) > 0.68)
    t[caps] = foam
    return save_texture("sea", t)


# ---------------------------------------------------------------------------
# Triangulating


class Points:
    def __init__(self):
        self.points = []
        self.index = {}

    def add(self, p):
        key = (round(p[0], 6), round(p[1], 6))
        if key not in self.index:
            self.index[key] = len(self.points)
            self.points.append(key)
        return self.index[key]

    def loop(self, polygon):
        return [self.add(p) for p in polygon]


def triangulate(points, loops):
    from mathutils import Vector
    from mathutils.geometry import delaunay_2d_cdt
    edges = []
    for loop in loops:
        edges += [(a, b) for a, b in zip(loop, loop[1:] + loop[:1])]
    out, _, triangles, _, _, _ = delaunay_2d_cdt([Vector(p) for p in points], edges, [], 0, 1e-9)
    return [(p.x, p.y) for p in out], [list(t) for t in triangles]


def inside(point, polygon):
    x, y = point
    crossings = 0
    for (x0, y0), (x1, y1) in zip(polygon, polygon[1:] + polygon[:1]):
        if (y0 > y) != (y1 > y):
            if x < x0 + (y - y0) * (x1 - x0) / (y1 - y0):
                crossings += 1
    return crossings % 2 == 1


def edge_distance(p, polygon):
    best = math.inf
    for a, b in zip(polygon, polygon[1:] + polygon[:1]):
        a, b, q = np.array(a), np.array(b), np.array(p)
        t = np.clip(np.dot(q - a, b - a) / np.dot(b - a, b - a), 0, 1)
        best = min(best, float(np.linalg.norm(q - (a + t * (b - a)))))
    return best


def ground_height(x, y):
    """The land: under water at its edge (steeply), rising inland to about
    2 m, uneven."""
    d = edge_distance((x, y), LAND) if inside((x, y), LAND) else 0.0
    rise = min(1.1, 0.35 + 0.12 * d) if d > 0.35 else -0.4 + 2.14 * d
    bumps = 0.18 * math.sin(x * 0.7 + y * 0.3) + 0.10 * math.sin(x * 0.31 - y * 0.9 + 2.0)
    return rise + bumps * min(1.0, d / 3.0)


# ---------------------------------------------------------------------------
# Shapes


class Surface:
    def __init__(self, name):
        self.name = name
        self.vertices, self.faces, self.uvs, self.parts = [], [], [], []

    def add(self, vertices, uvs, faces, parts, centre=None):
        first = len(self.vertices)
        self.vertices += [tuple(map(float, v)) for v in vertices]
        self.uvs += [tuple(map(float, uv)) for uv in uvs]
        for f, part in zip(faces, parts if isinstance(parts, list) else [parts] * len(faces)):
            face = [first + k for k in f]
            if centre is not None:
                p = [np.array(self.vertices[k]) for k in face]
                n = np.cross(p[1] - p[0], p[2] - p[0])
                if np.dot(n, np.mean(p, axis=0) - np.array(centre)) < 0:
                    face.reverse()
            self.faces.append(face)
            self.parts.append(part)


def stage_point(u, v, z):
    """The stage's frame: u along its long axis (toward the door's end), v
    across (toward the window's side), z up."""
    c, s = math.cos(STAGE_YAW), math.sin(STAGE_YAW)
    # v's positive side is the long side that faces the camera's left
    return (STAGE[0] + u * c + v * s, STAGE[1] + u * s - v * c, z)


def wall(surface, p0, p1, z0, z1, gable_top, colour_part, openings):
    """A wall from p0 to p1 (u, v), z0 to z1 (and up to a gable's peak at
    gable_top, if it's an end), its openings (rectangles in its own s, h,
    each with its parts) triangulated in as edges."""
    p0, p1 = np.array(p0, float), np.array(p1, float)
    width = float(np.linalg.norm(p1 - p0))
    outline = [(0.0, 0.0), (width, 0.0), (width, z1 - z0)]
    if gable_top is not None:
        outline.append((width / 2, gable_top - z0))
    outline.append((0.0, z1 - z0))
    points = Points()
    loops = [points.loop(outline)]
    regions = []
    for polygon, part in openings:
        loops.append(points.loop(polygon))
        regions.append((polygon, part))
    xy, triangles = triangulate(points.points, loops)
    kept, parts = [], []
    for t in triangles:
        m = tuple(np.mean([xy[k] for k in t], axis=0))
        if not inside(m, outline):
            continue
        part = colour_part
        for polygon, p in regions:
            if inside(m, polygon):
                part = p
        kept.append(t)
        parts.append(part)
    vertices, uvs = [], []
    for s, h in xy:
        u, v = p0 + (p1 - p0) * (s / width)
        vertices.append(stage_point(u, v, z0 + h))
        uvs.append((s / SIDING_REPEAT, h / SIDING_REPEAT))
    centre = stage_point(0.0, 0.0, z0 + 1.0)
    surface.add(vertices, uvs, kept, parts, centre)


def rect(s0, h0, s1, h1):
    return [(s0, h0), (s1, h0), (s1, h1), (s0, h1)]


def build_stage(walls, plain):
    L, D = STAGE_LENGTH / 2, STAGE_DEPTH / 2
    z0, z1 = FLOOR_Z, FLOOR_Z + WALL_HEIGHT
    peak = z1 + D * math.tan(ROOF_PITCH)
    # the long side facing the camera's left (v = +D): the window near its
    # far end
    window = [(rect(4.45, 1.1, 5.0, 1.6), "window_frame"), (rect(4.51, 1.16, 4.94, 1.54), "window_glass")]
    wall(walls, (L, D), (-L, D), z0, z1, None, "red_side", window)
    # its far side
    wall(walls, (-L, -D), (L, -D), z0, z1, None, "red_side", [])
    # the door's end (u = +L), grey: the door left of its middle, a round
    # window in its upper half
    s_door = 1.9
    porthole = [(s_door + 0.375 + 0.13 * math.cos(a), 1.4 + 0.13 * math.sin(a))
                for a in np.linspace(0, 2 * math.pi, 9)[:-1]]
    door = [(rect(s_door, 0.06, s_door + 0.75, 1.8), "door"), (porthole, "porthole")]
    wall(walls, (L, -D), (L, D), z0, z1, peak, "grey_end", door)
    # the far end
    wall(walls, (-L, D), (-L, -D), z0, z1, peak, "grey_end", [])
    # the floor's underside, dark
    corners = [stage_point(-L, -D, z0), stage_point(L, -D, z0), stage_point(L, D, z0), stage_point(-L, D, z0)]
    plain.add(corners, [(0, 0)] * 4, [[0, 3, 2, 1]], "underside")
    # the roof: two slopes, past the walls by the eave, snow on them
    over = EAVE / math.cos(ROOF_PITCH)
    for side in (-1, 1):
        low = side * (D + EAVE)
        zl = z1 - EAVE * math.tan(ROOF_PITCH)
        quad = [stage_point(-L - 0.2, low, zl), stage_point(L + 0.2, low, zl),
                stage_point(L + 0.2, 0.0, peak), stage_point(-L - 0.2, 0.0, peak)]
        centre = stage_point(0.0, side * D * 0.4, peak - 1.0)
        plain.add(quad, [(0, 0)] * 4, [[0, 1, 2, 3]], "roof", centre)
        # its thickness at the eave, so it reads from below
        edge = [stage_point(-L - 0.2, low, zl - 0.08), stage_point(L + 0.2, low, zl - 0.08),
                stage_point(L + 0.2, low, zl), stage_point(-L - 0.2, low, zl)]
        plain.add(edge, [(0, 0)] * 4, [[0, 1, 2, 3]], "roof", stage_point(0.0, 0.0, zl))
    # the stilts: six posts, from the rocks up to the floor
    for u in (-L + 0.3, 0.0, L - 0.3):
        for v in (-D + 0.2, D - 0.2):
            x, y, _ = stage_point(u, v, 0)
            box(plain, (x, y, min(0.0, ground_height(x, y)) - 0.6), (x, y, z0), 0.18, "post")
    # the pole, leaning from the door's side down to the rocks
    v_door = s_door + 0.375 - D
    top = np.array(stage_point(L + 0.05, v_door, z0 + 1.0))
    foot = np.array(stage_point(L + 1.8, v_door - 0.9, 0.0))
    foot[2] = ground_height(foot[0], foot[1]) - 0.1
    box(plain, tuple(top), tuple(foot), 0.09, "pole")


def box(surface, p0, p1, size, part):
    p0, p1 = np.array(p0, float), np.array(p1, float)
    d = p1 - p0
    d /= np.linalg.norm(d)
    hint = np.array([0, 0, 1.0]) if abs(d[2]) < 0.9 else np.array([1.0, 0, 0])
    u = np.cross(d, hint)
    u /= np.linalg.norm(u)
    v = np.cross(u, d)
    corners = []
    for p in (p0, p1):
        for su, sv in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            corners.append(p + (su * u + sv * v) * size / 2)
    quads = [[0, 1, 5, 4], [1, 2, 6, 5], [2, 3, 7, 6], [3, 0, 4, 7], [4, 5, 6, 7], [0, 3, 2, 1]]
    surface.add(corners, [(0, 0)] * 8, quads, part, (p0 + p1) / 2)


def build_rocks(rocks):
    for (cx, cy), (ax, ay), height, turn in ROCKS:
        c, s = math.cos(turn), math.sin(turn)
        rings = []
        base = min(ground_height(cx, cy), 0.0) - 0.4
        height *= 0.75
        for level, (scale, lift) in enumerate(((1.0, 0.0), (0.97, 0.55), (0.8, 0.88), (0.42, 1.0))):
            ring = []
            for k in range(ROCK_SIDES):
                a = 2 * math.pi * (k + 0.5 * level) / ROCK_SIDES
                r = scale * (1 + random.uniform(-0.15, 0.15))
                x, y = ax * r * math.cos(a), ay * r * math.sin(a)
                z = base + (lift * (height + 0.4 + ground_height(cx, cy) - min(ground_height(cx, cy), 0.0))
                            * (1 + random.uniform(-0.1, 0.1)))
                ring.append((cx + x * c - y * s, cy + x * s + y * c, z))
            rings.append(ring)
        top_z = max(p[2] for p in rings[3]) + 0.02
        verts = rings[0] + rings[1] + rings[2] + rings[3] + [(cx, cy, top_z)]
        faces = []
        for level in range(3):
            for k in range(ROCK_SIDES):
                a = level * ROCK_SIDES + k
                b = level * ROCK_SIDES + (k + 1) % ROCK_SIDES
                faces += [[a, b, a + ROCK_SIDES], [a + ROCK_SIDES, b, b + ROCK_SIDES]]
        top = 4 * ROCK_SIDES
        for k in range(ROCK_SIDES):
            faces.append([3 * ROCK_SIDES + k, 3 * ROCK_SIDES + (k + 1) % ROCK_SIDES, top])
        rocks.add(verts, [(x / 1.5, (y + z) / 1.5) for x, y, z in verts], faces, "rock", (cx, cy, base + 0.3))


def build_land(land):
    points = Points()
    loop = points.loop(LAND)
    # inside: denser near the camera's view and the shore, so the fog and
    # the light have vertices to work with
    for y in np.arange(-8.0, 40.0, 2.0):
        for x in np.arange(-38.0, 44.0, 2.4):
            p = (float(x + random.uniform(-0.4, 0.4)), float(y + random.uniform(-0.4, 0.4)))
            dx, dy = p[0] - CAMERA_XY[0], p[1] - CAMERA_XY[1]
            bearing = math.degrees(math.atan2(dx, max(dy, 0.1)))
            seen = -40 < bearing < 40 and dy > -2
            if not inside(p, LAND) or edge_distance(p, LAND) < 0.5:
                continue
            if not seen and (round(x / 2.4) % 2 or round(y / 2.0) % 2):
                continue
            points.add(p)
    # a ring just inside the edge, where it drops into the water
    for (x0, y0), (x1, y1) in zip(LAND, LAND[1:] + LAND[:1]):
        n = max(1, int(math.hypot(x1 - x0, y1 - y0) / 2.0))
        for k in range(n):
            f = k / n
            x, y = x0 + (x1 - x0) * f, y0 + (y1 - y0) * f
            d = np.array([-(y1 - y0), x1 - x0])
            d /= np.linalg.norm(d)
            p = (x + d[0] * 0.4, y + d[1] * 0.4)
            if inside(p, LAND) and edge_distance(p, LAND) > 0.3:
                points.add(p)
    xy, triangles = triangulate(points.points, [loop])
    kept = [t for t in triangles if inside(tuple(np.mean([xy[k] for k in t], axis=0)), LAND)]
    vertices = [(x, y, ground_height(x, y)) for x, y in xy]
    land.add(vertices, [(x / SNOW_REPEAT, y / SNOW_REPEAT) for x, y in xy], kept, "land")
    return xy


def build_sea(sea):
    """A grid, finer near, so the fog has vertices to grade it; past where
    the land is, under it (hidden); one tile further toward the shore than
    it needs, for the slide."""
    ys = [-12.0 - SEA_TILE, -6.0, 0.0, 6.0, 12.0, 18.0, 24.0, 30.0, 40.0, 55.0, 75.0, 105.0, 150.0, 220.0, 320.0]
    xs = [-320.0, -150.0, -70.0, -35.0, -20.0, -10.0, 0.0, 10.0, 25.0, 50.0, 100.0, 220.0, 320.0]
    vertices, uvs = [], []
    for y in ys:
        for x in xs:
            vertices.append((x, y, 0.0))
            uvs.append((x / SEA_TILE, y / SEA_TILE))
    faces = []
    n = len(xs)
    for i in range(len(ys) - 1):
        for j in range(n - 1):
            a = i * n + j
            faces.append([a, a + 1, a + n + 1, a + n])
    sea.add(vertices, uvs, faces, "sea")


def build_far_shore(plain):
    """The far shore: a low ridge across the water, lost in the mist but for
    a paler band."""
    xs = np.linspace(-200.0, -40.0, 6)
    verts = []
    for x in xs:
        h = 6 + 3 * math.sin(x / 40.0) + 2 * math.sin(x / 17.0 + 1) - 5 * max(0.0, (x + 80) / 40)
        verts += [(float(x), 120.0, -1.0), (float(x), 135.0, h)]
    faces = []
    for k in range(len(xs) - 1):
        a = 2 * k
        faces.append([a, a + 2, a + 3, a + 1])
    plain.add(verts, [(0, 0)] * len(verts), faces, "far_shore")


# ---------------------------------------------------------------------------
# Blender


def make_object(surface, names):
    mesh = bpy.data.meshes.new(surface.name)
    mesh.from_pydata(surface.vertices, [], surface.faces)
    mesh.update()
    uv = mesh.uv_layers.new(name="UVMap")
    for loop in mesh.loops:
        uv.data[loop.index].uv = surface.uvs[loop.vertex_index]
    colours = mesh.color_attributes.new(name="Col", type="FLOAT_COLOR", domain="CORNER")
    mesh.color_attributes.active_color = colours
    if surface.name == "rocks":
        mesh.shade_smooth()
    obj = bpy.data.objects.new(surface.name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    for polygon, part in zip(mesh.polygons, surface.parts):
        polygon.material_index = names.index(part)
    return obj


def bake_material(name, albedo):
    material = bpy.data.materials.new(name + "_bake")
    material.use_nodes = True
    bsdf = material.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (*albedo, 1.0)
    bsdf.inputs["Roughness"].default_value = 1.0
    return material


def export_material(name, image_path=None):
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    nodes = material.node_tree.nodes
    bsdf = nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (1.0, 1.0, 1.0, 1.0)
    if image_path is not None:
        node = nodes.new("ShaderNodeTexImage")
        node.image = bpy.data.images.load(str(image_path))
        node.image.colorspace_settings.name = "sRGB"
        node.interpolation = "Linear"
        material.node_tree.links.new(node.outputs["Color"], bsdf.inputs["Base Color"])
    return material


def loop_colours(obj):
    attribute = obj.data.color_attributes["Col"]
    values = np.zeros(len(attribute.data) * 4)
    attribute.data.foreach_get("color", values)
    return values.reshape(-1, 4)


def set_loop_colours(obj, colours):
    obj.data.color_attributes["Col"].data.foreach_set("color", colours.reshape(-1))


def luminance(light):
    return light[..., :3] @ np.array([0.2126, 0.7152, 0.0722])


def setup_scene():
    from mathutils import Vector
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 256
    scene.render.resolution_x, scene.render.resolution_y = 320, 240
    scene["fog_near"] = FOG_NEAR
    scene["fog_far"] = FOG_FAR
    scene["fog_colour"] = FOG_COLOUR
    scene["background"] = FOG_COLOUR

    world = bpy.data.worlds.new("world")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.72, 0.74, 0.76, 1.0)
    world.node_tree.nodes["Background"].inputs["Strength"].default_value = 1.5
    scene.world = world
    sun_data = bpy.data.lights.new("sun", type="SUN")
    sun_data.energy = 0.6
    sun_data.angle = math.radians(30)
    sun = bpy.data.objects.new("sun", sun_data)
    sun.rotation_euler = Vector((0.4, 0.5, -0.7)).to_track_quat("-Z", "Y").to_euler()
    scene.collection.objects.link(sun)

    eye = (CAMERA_XY[0], CAMERA_XY[1], ground_height(*CAMERA_XY) + CAMERA_HEIGHT)
    camera_data = bpy.data.cameras.new("camera")
    camera_data.sensor_fit = "VERTICAL"
    camera_data.angle_y = math.radians(FOV_DEGREES)
    camera_data.clip_start = 1.0
    camera_data.clip_end = 600.0
    camera = bpy.data.objects.new("camera", camera_data)
    camera.location = eye
    camera.rotation_euler = (Vector(LOOK_AT) - Vector(eye)).to_track_quat("-Z", "Y").to_euler()
    scene.collection.objects.link(camera)
    scene.camera = camera

    focus = bpy.data.objects.new("focus", None)
    focus.location = FOCUS
    scene.collection.objects.link(focus)

    # The sea rolls in: it slides one tile toward the shore (its X axis,
    # turned to point at the camera: -Y) and starts over.
    tide = bpy.data.objects.new("tide", None)
    tide.location = (0.0, 0.0, 0.0)
    tide.rotation_euler = (0.0, 0.0, -math.pi / 2)
    tide["slide_metres"] = SEA_TILE
    tide["slide_seconds"] = SEA_SECONDS
    scene.collection.objects.link(tide)
    return scene, tide


def main():
    scene, tide = setup_scene()
    textures = {"siding": siding_texture(), "snow": snow_texture(), "sea": sea_texture()}
    walls, plain, rocks, land, sea = Surface("walls"), Surface("plain"), Surface("rocks"), Surface("land"), \
        Surface("sea")
    build_stage(walls, plain)
    build_rocks(rocks)
    land_xy = build_land(land)
    build_sea(sea)
    build_far_shore(plain)
    surfaces = [walls, plain, rocks, land, sea]
    names = list(PLAIN) + ["land", "sea", "far_shore"]
    albedo = dict(PLAIN, land=srgb("d0ced2"), sea=srgb("586068"), far_shore=srgb("c2cad3"))
    bakes = {n: bake_material(n, albedo[n]) for n in names}
    objects = {}
    for surface in surfaces:
        obj = make_object(surface, names)
        for n in names:
            obj.data.materials.append(bakes[n])
        objects[surface.name] = obj
    print("triangles:", {s.name: sum(len(f) - 2 for f in s.faces) for s in surfaces})

    bpy.ops.object.select_all(action="DESELECT")
    for obj in objects.values():
        obj.select_set(True)
    bpy.context.view_layer.objects.active = objects["land"]
    bpy.ops.object.bake(type="DIFFUSE", pass_filter={"DIRECT", "INDIRECT"}, target="VERTEX_COLORS")

    # Each corner at its light, against the snow's brightest; the land's
    # texture is snow, darkened to wet shingle near the water.
    light = {name: loop_colours(obj)[:, :3] for name, obj in objects.items()}
    bright = float(np.percentile(luminance(light["land"]), 95))
    for name, obj in objects.items():
        colours = np.ones((len(obj.data.loops), 4))
        for polygon in obj.data.polygons:
            part = names[polygon.material_index]
            for li in polygon.loop_indices:
                lit = light[name][li] / bright
                if part == "land":
                    x, y, z = obj.data.vertices[obj.data.loops[li].vertex_index].co
                    wet = min(1.0, max(0.0, (1.4 - z) / 1.2))
                    own = (1 - wet) * np.ones(3) / textures["snow"][1] * 0.95 + wet * PLAIN["shingle"] * 1.2
                elif part == "rock":
                    up = obj.data.vertices[obj.data.loops[li].vertex_index].normal.z
                    snow = min(1.0, max(0.0, (up - 0.62) / 0.14))
                    own = snow * PLAIN["rock_snow"] + (1 - snow) * PLAIN["rock"]
                elif part == "sea":
                    own, lit = np.ones(3) * 0.72, np.ones(3)
                elif part == "far_shore":
                    own = albedo["far_shore"]
                elif part in ("red_side", "grey_end"):
                    own = PLAIN[part] / textures["siding"][1]
                else:
                    own = PLAIN[part]
                colours[li, :3] = np.clip(own * lit, 0, 1)
        set_loop_colours(obj, colours)

    texture_of = {"walls": "siding", "land": "snow", "sea": "sea"}
    for name, obj in objects.items():
        kinds = [names[p.material_index] for p in obj.data.polygons]
        obj.data.materials.clear()
        texture = texture_of.get(name)
        obj.data.materials.append(export_material(name, textures[texture][0] if texture else None))
        if name == "walls":
            obj.data.materials.append(export_material("walls_plain"))
            for polygon, kind in zip(obj.data.polygons, kinds):
                polygon.material_index = 0 if kind in ("red_side", "grey_end") else 1
        else:
            for polygon in obj.data.polygons:
                polygon.material_index = 0

    sea_obj = objects["sea"]
    sea_obj.parent = tide
    sea_obj.matrix_parent_inverse = tide.matrix_world.inverted()

    bpy.ops.object.select_all(action="DESELECT")
    bpy.ops.export_scene.gltf(
        filepath=str(OUT),
        export_format="GLB",
        export_cameras=True,
        export_lights=False,
        export_yup=True,
        export_normals=False,
        export_vertex_color="ACTIVE",
        export_image_format="AUTO",
        export_extras=True,
    )
    print("wrote", OUT)


main()
