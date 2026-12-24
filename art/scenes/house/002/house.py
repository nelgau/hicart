"""Alex's house on Fogo Island, for the title screen: the winter view of his
Vine of 2015-11-25, in fog and snow, built as an N64 game would have it.
House 001's house, pole, shed and shore, seen from the rocks below the
pole: snow on the roof and the rocks, dry grass to the right, and the sea
lost in fog.

The first scene with fog: the N64's, per vertex, by distance (Tiny3D puts
each vertex's distance in its alpha; the RDP fades the pixel to the fog's
colour by it). The scene's fog and background are the Blender scene's
properties, which the .glb carries; the sky is the background, the fog's
own grey, so there's no sky to draw.

    cd art && uv run --group render scenes/house/002/house.py

writes scene.glb beside it (REQUIREMENTS.md), and its textures in
build/scenes/house-002/ to look at.

Blender's axes: X to the right, Y away from the camera, Z up (the .glb is
Y up; the exporter turns it). The camera stands at the origin's x and y;
the sea is behind the house, to +Y.

Nothing passes through or lies on anything else, and no vertex sits partway
along another triangle's edge (a T-junction, which cracks): every wall is
triangulated with its trim and openings as edges, the roof with the walls'
tops, and the ground round every foot that stands on it."""

import math
import random
from pathlib import Path

import bpy
import numpy as np
from PIL import Image

ART = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent / "scene.glb"
BUILD = ART / "build" / "scenes" / "house-002"
BUILD.mkdir(parents=True, exist_ok=True)

random.seed(2015_11_25)
np.random.seed(2015_11_25)

# ---------------------------------------------------------------------------
# Where things are, in metres

CAMERA_XY = (7.2, -3.0)         # up on the rocks, looking out past the house to sea
CAMERA_HEIGHT = 2.2             # above the ground, at the camera
LOOK_AT = (15.8, 20.5, 0.8)
FOCUS = (10.0, 8.0, 1.0)        # what the camera drifts round

# The fog: from FOG_NEAR to FOG_FAR metres, fading to its grey, which is
# also the sky (from the Vine's sky).
FOG_NEAR = 0.0
FOG_FAR = 30.0
FOG_COLOUR = "c2bbb8"

HOUSE_CENTRE = (6.0, 16.0)
HOUSE_YAW = math.radians(-48)   # turns its gable end toward the camera
HOUSE_LENGTH = 6.5              # the long side, facing the camera
HOUSE_DEPTH = 4.6               # the gable ends
WALL_HEIGHT = 2.6
ROOF_PITCH = math.radians(35)
EAVE = 0.3                      # the roof past the long walls
RAKE = 0.15                     # and past the gable ends
TRIM = 0.18                     # the white corner boards (hinted: real ones are
                                # about 12 cm, under a pixel on the gable end)

SHED_CENTRE = (-4.0, 22.5)
SHED_YAW = math.radians(-15)
SHED_SIZE = (3.0, 2.2, 1.9, 0.6)    # length, depth, wall height, roof rise

POLE = (6.57, 2.97)             # a post on the rocks, at the view's left, braced both ways
POLE_RADIUS = 0.08
POLE_HEIGHT = 3.3
STRUT_TOP = 1.5                 # the braces, from the post down to the ground
STRUTS = [(1.03, -0.38), (-0.94, 0.34)]     # their feet, from the post's: across the view, each way
STRUT_HALF = 0.05

# The shore: where the ground meets the sea, behind the house; the sea runs
# out past where the fog takes everything.
GROUND_X = (-34.0, 34.0)
GROUND_NEAR = -9.0
SEA_FAR = 70.0


def shore(x):
    """How far the grass goes, at x: the shoreline."""
    # A point of land where the shed stands, on the shore.
    point = 5.5 * math.exp(-((x - SHED_CENTRE[0]) / 4.0) ** 2)
    return 21.0 + 1.4 * math.sin(x / 5.0) + 0.9 * math.sin(x / 2.3 + 1.0) + max(0.0, -x - 2.0) * 0.12 + point


def ground_height(x, y):
    """The grass: rising gently from the shore toward the camera, uneven,
    and level where the house and the shed stand."""
    d = max(0.0, shore(x) - y)
    rise = 0.065 * d
    bumps = 0.18 * math.sin(x * 0.9 + y * 0.4) + 0.12 * math.sin(x * 0.37 - y * 1.1 + 2.0)
    bumps *= min(1.0, d / 3.0)
    z = rise + bumps
    for (cx, cy), radius in ((HOUSE_CENTRE, 5.0), (SHED_CENTRE, 2.6)):
        level = pad_height(cx, cy)
        r = math.hypot(x - cx, y - cy)
        k = min(1.0, max(0.0, (r - radius) / 3.0))
        k = k * k * (3 - 2 * k)
        z = level * (1 - k) + z * k
    return z


def pad_height(cx, cy):
    d = max(0.0, shore(cx) - cy)
    return 0.065 * d


# ---------------------------------------------------------------------------
# Colours (linear, as glTF and Cycles want them)


def srgb(hex_colour):
    out = []
    for i in (0, 2, 4):
        s = int(hex_colour[i:i + 2], 16) / 255
        out.append(s / 12.92 if s <= 0.04045 else ((s + 0.055) / 1.055) ** 2.4)
    return tuple(out)


# What each surface comes out as where the light is typical for it: from
# the Vine's frame, the house's red lifted out of its deep shade.
TARGETS = {
    "siding": srgb("742a2c"),
    "trim": srgb("dcd8d6"),
    "openings": srgb("e0dcda"),
    "gable_window": srgb("e0dcda"),
    "roof": srgb("dedad8"),         # snow on it
    "shed": srgb("5c5a5e"),
    "shed_roof": srgb("d8d6d6"),
    "pole": srgb("2e2a30"),
    "grass": (1.0, 1.0, 1.0),       # its colour is its texture's (snow, earth), tinted where it's grass
    "rock": srgb("3c3940"),         # dark; snow on its tops (ROCK_SNOW)
    "sea": srgb("4a5058"),
}
ROCK_SNOW = srgb("d6d0cc")
DRY_GRASS = srgb("9c8670")

# What Cycles sees: roughly the same, so the light bounces as it should.
ALBEDO = {
    "siding": srgb("8a2424"), "trim": srgb("e8e8e4"), "openings": srgb("d8d8d4"), "gable_window": srgb("d8d8d4"),
    "roof": srgb("e0dcd8"), "shed": srgb("5c5a5e"), "shed_roof": srgb("d8d6d6"),
    "pole": srgb("2e2a30"), "grass": srgb("c8c4c0"), "rock": srgb("6a6668"),
    "sea": srgb("4a5058"),
}

# ---------------------------------------------------------------------------
# Textures. Grey ones multiply their surface's colour; the ones in colour
# (the grass, the sky) carry it, and their surface's vertex colour is only
# the light.


def save_texture(name, pixels):
    pixels = np.clip(np.round(pixels), 0, 255).astype(np.uint8)
    mode = "L" if pixels.ndim == 2 else "RGB"
    path = BUILD / f"{name}.png"
    Image.fromarray(pixels, mode).save(path)
    big = Image.fromarray(pixels, mode).resize((pixels.shape[1] * 8, pixels.shape[0] * 8), Image.NEAREST)
    big.save(BUILD / f"{name}-8x.png")
    mean = float(pixels.mean()) / 255 if mode == "L" else 1.0
    return path, mean


def smooth_noise(height, width, cells_y, cells_x=None):
    """Noise that wraps at the edges, from a coarse grid of random values."""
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
    a = grid[y0][:, x0]
    b = grid[y0][:, x1]
    c = grid[y1][:, x0]
    d = grid[y1][:, x1]
    return a * (1 - fx) * (1 - fy) + b * fx * (1 - fy) + c * (1 - fx) * fy + d * fx * fy


# 8 boards to the repeat. Real clapboard shows about 10 cm; at the house's
# distance that's under 2 pixels, and lines that fine shimmer as the camera
# drifts (the N64 doesn't shrink textures smoothly), so the boards here are
# wider and their shadows softer.
SIDING_REPEAT = 1.2


def siding_texture():
    """Clapboard: 8 boards to the repeat, 4 texels each, a shadow under each
    board's lower edge."""
    size = 32
    t = np.zeros((size, size))
    rows = [242, 238, 232, 204]
    for y in range(size):
        t[y, :] = rows[y % 4]
    t += 5 * (smooth_noise(size, size, 4) - 0.5) + 2 * (np.random.rand(size, size) - 0.5)
    return save_texture("siding", t)


ROOF_REPEAT = 1.6


def roof_texture():
    """Pale sheet metal: ribs running down the roof, every 40 cm."""
    size = 32
    t = np.full((size, size), 236.0)
    for x in range(size):
        if x % 8 == 0:
            t[:, x] = 200
        elif x % 8 == 1:
            t[:, x] = 250
    t += 6 * (smooth_noise(size, size, 3) - 0.5)
    return save_texture("roof", t)


# The openings are hinted, as a font's strokes are: each white frame and
# bar is drawn at least a pixel and a half wide where it is on the screen,
# wider than it is, so it doesn't shimmer or vanish as the camera drifts.
# The window on the long side is about 15 pixels across; the door, on the
# gable end, seen edge-on, about 7; the gable's window about 5.
WHITE = np.array([238, 236, 232], dtype=float)
GLASS = np.array([40, 46, 60], dtype=float)
DOOR_RED = np.array([122, 36, 34], dtype=float)


def openings_texture():
    """The long side's window (the top half) and the door (the bottom), in
    colour (32 by 64, all the 16-bit texels the 4 KB holds)."""
    t = np.zeros((64, 32, 3))
    t[:] = WHITE
    # The window: 32 texels over 15 pixels. A frame of 4 texels, a bar of
    # 3 between its four panes.
    for y in range(4, 28):
        for x in range(4, 28):
            if 14 <= x < 17 or 14 <= y < 17:
                continue
            t[y, x] = GLASS + (y < 9) * np.array([30, 36, 50]) + 4 * random.random()
    # The door: 32 texels over 7 pixels. Frame, leaf, bar, leaf, frame,
    # 6, 7, 6, 7, 6 texels: each white a pixel and a half, each leaf red.
    t[35:64, 6:13] = DOOR_RED
    t[35:64, 19:26] = DOOR_RED
    return save_texture("openings", t)


def gable_window_texture():
    """The gable's window: 16 by 32 texels over 5 pixels by 19. At that
    size its four panes can't show: a white frame, the glass, one bar
    across."""
    t = np.zeros((32, 16, 3))
    t[:] = WHITE
    t[3:29, 5:11] = GLASS + np.array([20, 24, 34])
    t[15:18, 5:11] = WHITE
    return save_texture("gable_window", t)


def grass_texture():
    """Snow on rock and earth, in colour: mostly snow, dark where it's thin
    (blotches big enough to hold at a distance), and speckle."""
    size = 32
    snow = np.array([236, 232, 228], dtype=float)
    earth = np.array([118, 110, 106], dtype=float)
    a = smooth_noise(size, size, 8)
    thin = np.clip((a - 0.68) * 4.0, 0, 1)[..., None]
    t = snow * (1 - thin) + earth * thin
    t *= 1 + 0.10 * (np.random.rand(size, size, 1) - 0.5)
    return save_texture("grass", t)


GRASS_REPEAT = 2.0


def rock_texture():
    """Granite, grey: blotches and speckle."""
    size = 32
    t = 220 + 30 * (smooth_noise(size, size, 4) - 0.5) + 24 * (np.random.rand(size, size) - 0.5)
    return save_texture("rock", t)


ROCK_REPEAT = 1.0


# ---------------------------------------------------------------------------
# Surfaces: triangles in groups by material, each vertex with its UV.


class Surface:
    def __init__(self, name, material):
        self.name = name
        self.material = material        # a key in TARGETS (and the textures)
        self.vertices = []
        self.uvs = []
        self.faces = []

    def add(self, vertices, uvs, triangles, facing):
        """Triangles, each turned to face the given way."""
        first = len(self.vertices)
        self.vertices += [tuple(v) for v in vertices]
        self.uvs += [tuple(uv) for uv in uvs]
        for t in triangles:
            face = [first + k for k in t]
            p0, p1, p2 = (np.array(self.vertices[k]) for k in face)
            if np.dot(np.cross(p1 - p0, p2 - p0), facing) < 0:
                face.reverse()
            self.faces.append(face)

    def triangle_count(self):
        return len(self.faces)


def inside(point, polygon):
    x, y = point
    crossings = 0
    for (x0, y0), (x1, y1) in zip(polygon, polygon[1:] + polygon[:1]):
        if (y0 > y) != (y1 > y):
            if x < x0 + (y - y0) * (x1 - x0) / (y1 - y0):
                crossings += 1
    return crossings % 2 == 1


def triangulate(points, loops, lines=()):
    """Triangles over points (x, y), with each loop (closed) and each line
    (open) kept as edges. Returns the points as the triangulation has them
    and the triangles as triples of indices into them."""
    from mathutils import Vector
    from mathutils.geometry import delaunay_2d_cdt
    edges = []
    for loop in loops:
        edges += [(a, b) for a, b in zip(loop, loop[1:] + loop[:1])]
    for line in lines:
        edges += [(a, b) for a, b in zip(line, line[1:])]
    out, _, triangles, _, _, _ = delaunay_2d_cdt([Vector(p) for p in points], edges, [], 0, 1e-6)
    return [(p.x, p.y) for p in out], [list(t) for t in triangles]


class Points:
    def __init__(self):
        self.points = []
        self.index = {}

    def add(self, point):
        key = (round(point[0], 5), round(point[1], 5))
        if key not in self.index:
            self.index[key] = len(self.points)
            self.points.append(key)
        return self.index[key]

    def loop(self, polygon):
        return [self.add(p) for p in polygon]


def centroid(xy, t):
    return (sum(xy[k][0] for k in t) / 3, sum(xy[k][1] for k in t) / 3)


# ---------------------------------------------------------------------------
# The house


def house_point(x, y, z):
    """A point in the house's own frame (x along its long side, y back from
    its front, z up from its foot) in the world."""
    c, s = math.cos(HOUSE_YAW), math.sin(HOUSE_YAW)
    cx, cy = HOUSE_CENTRE
    return (cx + x * c - y * s, cy + x * s + y * c, pad_height(*HOUSE_CENTRE) + z)


def ridge_height():
    return WALL_HEIGHT + HOUSE_DEPTH / 2 * math.tan(ROOF_PITCH)


def wall(surfaces, origin, along, width, gable, openings, facing):
    """One wall, seen from outside: u from its left edge, v up. Its outline
    (a rectangle, or with a gable above), corner boards at both sides up to
    the eaves, and openings (name, u0, v0, u1, v1, texture rectangle). Its
    triangles go to the siding, the trim, and the openings."""
    H, W = WALL_HEIGHT, width
    outline = [(0, 0), (TRIM, 0), (W - TRIM, 0), (W, 0), (W, H)]
    if gable:
        outline += [(W / 2, ridge_height())]
    else:
        outline += [(W - TRIM, H), (TRIM, H)]
    outline += [(0, H)]
    points = Points()
    loops = [points.loop(outline)]
    lines = [[points.add((TRIM, 0)), points.add((TRIM, H))], [points.add((W - TRIM, 0)), points.add((W - TRIM, H))]]
    if gable:       # the corner boards' tops, to the outline's corners
        lines += [[points.add((0, H)), points.add((TRIM, H))], [points.add((W - TRIM, H)), points.add((W, H))]]
    for _, u0, v0, u1, v1, _ in openings:
        loops.append(points.loop([(u0, v0), (u1, v0), (u1, v1), (u0, v1)]))
    xy, triangles = triangulate(points.points, loops, lines)

    def place(u, v):
        return np.array(origin) + u * np.array(along) + v * np.array((0.0, 0.0, 1.0))

    groups = {"siding": [], "trim": [], "openings": [], "gable_window": []}
    for t in triangles:
        c = centroid(xy, t)
        if not inside(c, outline):
            continue
        kind = "siding"
        uv_of = None
        for material, u0, v0, u1, v1, (s0, t0, s1, t1) in openings:
            if u0 < c[0] < u1 and v0 < c[1] < v1:
                kind = material
                uv_of = (u0, v0, u1, v1, s0, t0, s1, t1)
        if kind == "siding" and (c[0] < TRIM or c[0] > W - TRIM) and c[1] < H:
            kind = "trim"
        groups[kind].append((t, uv_of))
    for kind, entries in groups.items():
        for t, uv_of in entries:
            vertices = [place(*xy[k]) for k in t]
            if uv_of is not None:
                u0, v0, u1, v1, s0, t0, s1, t1 = uv_of
                uvs = [(s0 + (xy[k][0] - u0) / (u1 - u0) * (s1 - s0), t0 + (xy[k][1] - v0) / (v1 - v0) * (t1 - t0))
                       for k in t]
            else:
                uvs = [(xy[k][0] / SIDING_REPEAT, xy[k][1] / SIDING_REPEAT) for k in t]
            surfaces[kind].add(vertices, uvs, [[0, 1, 2]], facing)
    return [(u, v) for u, v in outline if v == 0]


# The openings' places in their texture: the window is its top half, the
# door its bottom (u across, v up, as glTF's texture coordinates are
# turned by the exporter).
WINDOW_UV = (0.0, 0.5, 1.0, 1.0)
DOOR_UV = (0.0, 0.0, 1.0, 0.5)


def build_house(surfaces):
    """The walls, the roof; returns the house's foot, in the world (x, y),
    every point where a wall's foot has a vertex, in order round it."""
    L, D, H = HOUSE_LENGTH, HOUSE_DEPTH, WALL_HEIGHT
    corners = [(-L / 2, -D / 2), (L / 2, -D / 2), (L / 2, D / 2), (-L / 2, D / 2)]

    def world_dir(x, y):
        c, s = math.cos(HOUSE_YAW), math.sin(HOUSE_YAW)
        return (x * c - y * s, x * s + y * c, 0.0)

    front = world_dir(0, -1)
    right = world_dir(1, 0)
    back = world_dir(0, 1)
    left = world_dir(-1, 0)
    # front: the long side; a window a little left of its middle
    foot = []
    walls = [
        (corners[0], world_dir(1, 0), L, False, [("openings", 2.9, 0.9, 3.8, 2.1, WINDOW_UV)], front),
        (corners[1], world_dir(0, 1), D, True,
         [("openings", D / 2 - 0.55, 0.12, D / 2 + 0.55, 2.0, DOOR_UV),
          ("gable_window", D / 2 - 0.38, 2.75, D / 2 + 0.38, 3.75, (0.0, 0.0, 1.0, 1.0))], right),
        (corners[2], world_dir(-1, 0), L, False, [], back),
        (corners[3], world_dir(0, -1), D, True, [], left),
    ]
    for (cx, cy), along, width, gable, openings, facing in walls:
        origin = house_point(cx, cy, 0.0)
        bottom = wall(surfaces, origin, along, width, gable, openings, facing)
        for u, _ in bottom[:-1]:
            foot.append((origin[0] + u * along[0], origin[1] + u * along[1]))

    # The roof: two slopes, each triangulated in its own plane (s along the
    # ridge, h across, from the eave) with the long wall's top and the
    # gables' rakes as edges, so they meet the walls on their own vertices.
    run = D / 2 + EAVE
    tan = math.tan(ROOF_PITCH)
    eave_z = H - EAVE * tan
    for side in (-1, 1):
        outline = [(-L / 2 - RAKE, 0), (L / 2 + RAKE, 0), (L / 2 + RAKE, run), (L / 2, run), (-L / 2, run),
                   (-L / 2 - RAKE, run)]
        points = Points()
        loops = [points.loop(outline)]
        wall_line = [points.add((s, EAVE)) for s in (-L / 2, -L / 2 + TRIM, L / 2 - TRIM, L / 2)]
        rakes = [[points.add((-L / 2, EAVE)), points.add((-L / 2, run))],
                 [points.add((L / 2, EAVE)), points.add((L / 2, run))]]
        xy, triangles = triangulate(points.points, loops, [wall_line] + rakes)
        vertices, uvs, kept = [], [], []
        for t in triangles:
            if not inside(centroid(xy, t), outline):
                continue
            kept.append([len(vertices) + k for k in range(3)])
            for k in t:
                s, h = xy[k]
                y = side * (D / 2 + EAVE - h)
                vertices.append(house_point(s, y, eave_z + h * tan))
                uvs.append((s / ROOF_REPEAT, h / ROOF_REPEAT))
        up = np.array(house_point(0, side * 1.0, 1.0)) - np.array(house_point(0, 0, 0))
        surfaces["roof"].add(vertices, uvs, kept, up)
    return foot


# ---------------------------------------------------------------------------
# The shed: a box with a gable roof, no overhang; its roof's edges are its
# walls' tops.


def build_shed(surfaces):
    L, D, H, rise = SHED_SIZE
    c, s = math.cos(SHED_YAW), math.sin(SHED_YAW)
    cx, cy = SHED_CENTRE
    base = pad_height(cx, cy)

    def p(x, y, z):
        return (cx + x * c - y * s, cy + x * s + y * c, base + z)

    def d(x, y):
        return (x * c - y * s, x * s + y * c, 0.0)

    corners = [(-L / 2, -D / 2), (L / 2, -D / 2), (L / 2, D / 2), (-L / 2, D / 2)]
    for i, (x0, y0) in enumerate(corners):
        x1, y1 = corners[(i + 1) % 4]
        gable = i % 2 == 1
        bottom = [p(x0, y0, 0), p(x1, y1, 0)]
        top = [p(x1, y1, H), p(x0, y0, H)]
        width = math.hypot(x1 - x0, y1 - y0)
        verts = bottom + top
        uvs = [(0, 0), (width / SIDING_REPEAT, 0), (width / SIDING_REPEAT, H / SIDING_REPEAT), (0, H / SIDING_REPEAT)]
        tris = [[0, 1, 2], [0, 2, 3]]
        if gable:
            mx, my = (x0 + x1) / 2, (y0 + y1) / 2
            verts.append(p(mx, my, H + rise))
            uvs.append((width / 2 / SIDING_REPEAT, (H + rise) / SIDING_REPEAT))
            tris.append([3, 2, 4])
        normal = d(y1 - y0, -(x1 - x0))
        surfaces["shed"].add(verts, uvs, tris, normal)
    for side in (-1, 1):
        verts = [p(-L / 2, side * D / 2, H), p(L / 2, side * D / 2, H), p(L / 2, 0, H + rise), p(-L / 2, 0, H + rise)]
        slope = math.hypot(D / 2, rise)
        uvs = [(0, 0), (L / ROOF_REPEAT, 0), (L / ROOF_REPEAT, slope / ROOF_REPEAT), (0, slope / ROOF_REPEAT)]
        up = (np.array(p(0, side, 1)) - np.array(p(0, 0, 0)))
        surfaces["shed_roof"].add(verts, uvs, [[0, 1, 2], [0, 2, 3]], up)
    return [p(x, y, 0)[:2] for x, y in corners]


# ---------------------------------------------------------------------------
# The pole, and the rocks: their feet on the ground's own vertices.

POLE_SIDES = 6


def build_pole(surfaces):
    px, py = POLE
    ring = [(px + POLE_RADIUS * math.cos(2 * math.pi * k / POLE_SIDES),
             py + POLE_RADIUS * math.sin(2 * math.pi * k / POLE_SIDES)) for k in range(POLE_SIDES)]
    for k in range(POLE_SIDES):
        (x0, y0), (x1, y1) = ring[k], ring[(k + 1) % POLE_SIDES]
        verts = [(x0, y0, ground_height(x0, y0)), (x1, y1, ground_height(x1, y1)),
                 (x1, y1, POLE_HEIGHT), (x0, y0, POLE_HEIGHT)]
        mx, my = (x0 + x1) / 2 - px, (y0 + y1) / 2 - py
        surfaces["pole"].add(verts, [(0, 0)] * 4, [[0, 1, 2], [0, 2, 3]], (mx, my, 0.0))
    return ring


def build_strut(surfaces, foot_offset):
    """A brace: a square timber from the post, down to the ground beside
    it; its foot stands on the ground (a hole there, like the post's)."""
    px, py = POLE
    fx, fy = px + foot_offset[0], py + foot_offset[1]
    top = np.array([px, py, ground_height(px, py) + STRUT_TOP])
    foot = np.array([fx, fy, ground_height(fx, fy)])
    along = top - foot
    side = np.cross(along, [0.0, 0.0, 1.0])
    side = side / np.linalg.norm(side) * STRUT_HALF
    up = np.cross(side, along)
    up = up / np.linalg.norm(up) * STRUT_HALF
    corners = [-side - up, side - up, side + up, -side + up]
    bottom = []
    for c in corners:
        x, y = fx + c[0], fy + c[1]
        bottom.append((x, y, ground_height(x, y)))
    upper = [tuple(top + c) for c in corners]
    for k in range(4):
        verts = [bottom[k], bottom[(k + 1) % 4], upper[(k + 1) % 4], upper[k]]
        out = corners[k] + corners[(k + 1) % 4]
        surfaces["pole"].add(verts, [(0, 0)] * 4, [[0, 1, 2], [0, 2, 3]], tuple(out))
    surfaces["pole"].add(upper, [(0, 0)] * 4, [[0, 1, 2], [0, 2, 3]], tuple(along))
    return [(x, y) for x, y, _ in bottom]


ROCKS = [
    # centre, half-size across and along, height, turn: the boulders round
    # the camera, as in the Vine, and more toward the shore
    ((6.6, 5.0), (0.9, 0.6), 0.7, 0.4),
    ((10.4, 7.0), (1.0, 0.7), 0.6, 1.2),
    ((11.6, 8.8), (0.8, 0.6), 0.5, 0.3),
    ((9.4, 9.8), (0.7, 0.5), 0.4, 2.1),
    ((12.6, 6.0), (0.9, 0.6), 0.55, 1.7),
    ((8.4, 11.6), (0.6, 0.4), 0.35, 0.9),
    ((13.4, 13.0), (1.2, 0.8), 0.5, 0.2),
    ((12.2, 17.2), (0.9, 0.6), 0.45, 1.4),
    ((15.8, 11.0), (1.0, 0.7), 0.5, 2.6),
    ((4.6, 7.6), (0.5, 0.4), 0.3, 0.6),
    ((7.8, 3.4), (0.5, 0.35), 0.25, 1.9),
    ((17.0, 18.0), (1.5, 1.0), 0.7, 0.8),
    ((10.6, 19.2), (1.2, 0.8), 0.6, 2.3),
    ((19.8, 14.6), (1.3, 0.9), 0.6, 1.1),
    ((5.4, 1.6), (0.8, 0.55), 0.6, 0.5),
    ((9.2, 2.4), (0.6, 0.4), 0.35, 1.3),
    ((11.0, 3.8), (0.7, 0.5), 0.4, 2.2),
    ((8.4, 0.0), (0.4, 0.3), 0.2, 0.7),
    ((13.6, 2.8), (0.9, 0.6), 0.5, 0.1),
    ((10.2, 0.6), (0.5, 0.35), 0.3, 1.8),
    ((6.2, -0.6), (0.35, 0.25), 0.18, 2.5),
]
ROCK_SIDES = 6


def build_rocks(surfaces):
    """Each rock: a ring of points on the ground, a smaller ring above, a
    top: low, rounded, uneven."""
    feet = []
    for (cx, cy), (ax, ay), height, turn in ROCKS:
        c, s = math.cos(turn), math.sin(turn)
        rings = []
        for level, (scale, lift) in enumerate(((1.0, 0.0), (0.82, 0.55), (0.45, 0.95))):
            ring = []
            for k in range(ROCK_SIDES):
                a = 2 * math.pi * (k + 0.5 * level) / ROCK_SIDES
                r = scale * (1 + random.uniform(-0.15, 0.15))
                x, y = ax * r * math.cos(a), ay * r * math.sin(a)
                wx, wy = cx + x * c - y * s, cy + x * s + y * c
                ring.append((wx, wy))
            rings.append((ring, lift))
        foot = rings[0][0]
        feet.append(foot)
        base = min(ground_height(x, y) for x, y in foot)
        verts, uvs, tris = [], [], []
        index = {}

        def vertex(level, k):
            key = (level, k % ROCK_SIDES)
            if key not in index:
                ring, lift = rings[level]
                x, y = ring[k % ROCK_SIDES]
                z = ground_height(x, y) if level == 0 else base + lift * height * (1 + random.uniform(-0.1, 0.1))
                index[key] = len(verts)
                verts.append((x, y, z))
                uvs.append((x / ROCK_REPEAT, (y + z) / ROCK_REPEAT))
            return index[key]

        for level in range(2):
            for k in range(ROCK_SIDES):
                a, b = vertex(level, k), vertex(level, k + 1)
                if level == 0:
                    c0, c1 = vertex(1, k), vertex(1, k + 1)
                    tris += [[a, b, c0], [b, c1, c0]]
                else:
                    c0, c1 = vertex(2, k), vertex(2, k + 1)
                    tris += [[a, b, c0], [b, c1, c0]]
        top = len(verts)
        tx = sum(rings[2][0][k][0] for k in range(ROCK_SIDES)) / ROCK_SIDES
        ty = sum(rings[2][0][k][1] for k in range(ROCK_SIDES)) / ROCK_SIDES
        verts.append((tx, ty, base + height))
        uvs.append((tx / ROCK_REPEAT, (ty + base + height) / ROCK_REPEAT))
        for k in range(ROCK_SIDES):
            tris.append([vertex(2, k), vertex(2, k + 1), top])
        centre = np.array((cx, cy, base))
        for t in tris:
            p = np.mean([verts[k] for k in t], axis=0)
            surfaces["rock"].add([verts[k] for k in t], [uvs[k] for k in t], [[0, 1, 2]], p - centre)
    return feet


# ---------------------------------------------------------------------------
# The ground and the sea


SHORE_STEP = 1.5


def shoreline():
    xs = np.arange(GROUND_X[0], GROUND_X[1] + 1e-6, SHORE_STEP)
    return [(float(x), shore(float(x))) for x in xs]


def build_ground(surfaces, holes):
    """The grass: from the near edge to the shoreline, round every foot."""
    line = shoreline()
    boundary = [(GROUND_X[0], GROUND_NEAR), (GROUND_X[1], GROUND_NEAR)] + line[::-1]
    points = Points()
    loops = [points.loop(boundary)] + [points.loop(h) for h in holes]
    # Inside: a loose grid where the camera sees (its view, and the drift,
    # with room to spare), sparse elsewhere; and rings round the feet,
    # where the light changes.
    look = math.degrees(math.atan2(LOOK_AT[0] - CAMERA_XY[0], LOOK_AT[1] - CAMERA_XY[1]))

    def seen(p):
        dx, dy = p[0] - CAMERA_XY[0], p[1] - CAMERA_XY[1]
        bearing = math.degrees(math.atan2(dx, dy)) - look
        return -40 < bearing < 40 and dy > 0.5

    for y in np.arange(GROUND_NEAR + 1.2, 24.0, 2.2):
        for x in np.arange(GROUND_X[0] + 1.0, GROUND_X[1], 2.6):
            p = (float(x + random.uniform(-0.4, 0.4)), float(y + random.uniform(-0.4, 0.4)))
            if not inside(p, boundary) or shore(p[0]) - p[1] < 0.6:
                continue
            if not seen(p) and (round(x / 2.6) % 3 or round(y / 2.2) % 3):
                continue
            if any(inside(p, h) or min(math.hypot(p[0] - hx, p[1] - hy) for hx, hy in h) < 0.35 for h in holes):
                continue
            points.add(p)
    for h in holes:
        cx = sum(x for x, _ in h) / len(h)
        cy = sum(y for _, y in h) / len(h)
        for grow in (0.6,):
            for x, y in h:
                dx, dy = x - cx, y - cy
                r = math.hypot(dx, dy)
                p = (x + dx / r * grow, y + dy / r * grow)
                if inside(p, boundary) and not any(inside(p, g) for g in holes) and shore(p[0]) - p[1] > 0.6:
                    points.add(p)
    xy, triangles = triangulate(points.points, loops)
    vertices = []
    for x, y in xy:
        on_shore = abs(shore(x) - y) < 1e-4
        vertices.append((x, y, 0.0 if on_shore else ground_height(x, y)))
    kept = [t for t in triangles
            if inside(centroid(xy, t), boundary) and not any(inside(centroid(xy, t), h) for h in holes)]
    uvs = [(x / GRASS_REPEAT, y / GRASS_REPEAT) for x, y in xy]
    surfaces["grass"].add(vertices, uvs, kept, (0, 0, 1))
    return line


def build_sea(surfaces, line):
    """The sea, from the shoreline out past where the fog takes everything."""
    far_xs = np.linspace(-90.0, 90.0, 8)
    far = [(float(x), SEA_FAR) for x in far_xs]
    near_left, near_right = line[0], line[-1]
    sea = [near_right, (far[-1][0], SEA_FAR)] + far[::-1][1:-1] + [(far[0][0], SEA_FAR), near_left] + line[1:-1]
    points = Points()
    loop = points.loop(sea)
    xy, triangles = triangulate(points.points, [loop])
    kept = [t for t in triangles if inside(centroid(xy, t), sea)]
    surfaces["sea"].add([(x, y, 0.0) for x, y in xy], [(0, 0)] * len(xy), kept, (0, 0, 1))



# ---------------------------------------------------------------------------
# Blender: objects, materials, the bake, the export


def make_object(surface):
    mesh = bpy.data.meshes.new(surface.name)
    mesh.from_pydata(surface.vertices, [], surface.faces)
    mesh.update()
    uv = mesh.uv_layers.new(name="UVMap")
    for loop in mesh.loops:
        uv.data[loop.index].uv = surface.uvs[loop.vertex_index]
    colours = mesh.color_attributes.new(name="Col", type="FLOAT_COLOR", domain="CORNER")
    mesh.color_attributes.active_color = colours
    obj = bpy.data.objects.new(surface.name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def bake_material(name, albedo):
    material = bpy.data.materials.new(name + "_bake")
    material.use_nodes = True
    bsdf = material.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (*albedo, 1.0)
    bsdf.inputs["Roughness"].default_value = 1.0
    return material


IMAGES = {}


def export_material(name, image_path, repeat):
    """What the .glb carries: the texture (one image however many use it,
    so it's in the file once), white otherwise; the colour is in the
    vertex colours."""
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    nodes = material.node_tree.nodes
    bsdf = nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (1.0, 1.0, 1.0, 1.0)
    if image_path is not None:
        if image_path not in IMAGES:
            IMAGES[image_path] = bpy.data.images.load(str(image_path))
            IMAGES[image_path].colorspace_settings.name = "sRGB"
        image = IMAGES[image_path]
        node = nodes.new("ShaderNodeTexImage")
        node.image = image
        node.interpolation = "Linear"
        node.extension = "REPEAT" if repeat else "EXTEND"
        material.node_tree.links.new(node.outputs["Color"], bsdf.inputs["Base Color"])
    return material


def setup_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 256
    scene.render.resolution_x = 320
    scene.render.resolution_y = 240

    # An overcast winter sky: the light from everywhere above, a little
    # more from the south-west, where the sun is behind the cloud.
    world = bpy.data.worlds.new("world")
    world.use_nodes = True
    background = world.node_tree.nodes["Background"]
    background.inputs["Color"].default_value = (0.74, 0.72, 0.72, 1.0)
    background.inputs["Strength"].default_value = 1.4
    scene.world = world

    sun_data = bpy.data.lights.new("sun", type="SUN")
    sun_data.energy = 0.8
    sun_data.angle = math.radians(25)
    sun_data.color = (1.0, 0.96, 0.92)
    sun = bpy.data.objects.new("sun", sun_data)
    toward = np.array((-0.5, -0.4, 0.6))
    from mathutils import Vector
    sun.rotation_euler = Vector(-toward).to_track_quat("-Z", "Y").to_euler()
    scene.collection.objects.link(sun)

    # The fog, and the background (the fog's grey), for the title.
    scene["fog_near"] = FOG_NEAR
    scene["fog_far"] = FOG_FAR
    scene["fog_colour"] = FOG_COLOUR
    scene["background"] = FOG_COLOUR

    eye = (CAMERA_XY[0], CAMERA_XY[1], ground_height(*CAMERA_XY) + CAMERA_HEIGHT)
    camera_data = bpy.data.cameras.new("camera")
    camera_data.sensor_fit = "VERTICAL"
    camera_data.angle_y = math.radians(45)
    camera_data.clip_start = 0.5
    camera_data.clip_end = 600.0
    camera = bpy.data.objects.new("camera", camera_data)
    camera.location = eye
    camera.rotation_euler = Vector(np.array(LOOK_AT) - np.array(eye)).to_track_quat("-Z", "Y").to_euler()
    scene.collection.objects.link(camera)
    scene.camera = camera

    focus = bpy.data.objects.new("focus", None)
    focus.location = FOCUS
    scene.collection.objects.link(focus)
    return scene


def loop_colours(obj):
    attribute = obj.data.color_attributes["Col"]
    values = np.zeros(len(attribute.data) * 4)
    attribute.data.foreach_get("color", values)
    return values.reshape(-1, 4)


def set_loop_colours(obj, colours):
    obj.data.color_attributes["Col"].data.foreach_set("color", colours.reshape(-1))


def luminance(light):
    return light[:, :3] @ np.array([0.2126, 0.7152, 0.0722])


def main():
    scene = setup_scene()
    textures = {
        "siding": siding_texture(), "roof": roof_texture(), "openings": openings_texture(),
        "gable_window": gable_window_texture(),
        "grass": grass_texture(), "rock": rock_texture(),
    }
    # Which texture each material draws with, and whether it repeats.
    texture_of = {"siding": ("siding", True), "shed": ("siding", True), "roof": ("roof", True),
                  "shed_roof": ("roof", True), "openings": ("openings", False),
                  "gable_window": ("gable_window", False), "grass": ("grass", True),
                  "rock": ("rock", True)}

    names = ["siding", "trim", "openings", "gable_window", "roof", "shed", "shed_roof", "pole", "grass", "rock", "sea"]
    surfaces = {name: Surface(name, name) for name in names}
    house_foot = build_house(surfaces)
    shed_foot = build_shed(surfaces)
    pole_foot = build_pole(surfaces)
    strut_feet = [build_strut(surfaces, foot) for foot in STRUTS]
    rock_feet = build_rocks(surfaces)
    line = build_ground(surfaces, [house_foot, shed_foot, pole_foot] + strut_feet + rock_feet)
    build_sea(surfaces, line)
    print("triangles:", {name: s.triangle_count() for name, s in surfaces.items()},
          "total", sum(s.triangle_count() for s in surfaces.values()))

    objects = {}
    for name, surface in surfaces.items():
        obj = make_object(surface)
        obj.data.materials.append(bake_material(name, ALBEDO[name]))
        objects[name] = obj
    lit = [objects[name] for name in names]
    bpy.ops.object.select_all(action="DESELECT")
    for obj in lit:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = lit[0]
    bpy.ops.object.bake(type="DIFFUSE", pass_filter={"DIRECT", "INDIRECT"}, target="VERTEX_COLORS")

    # The light on each corner, against the light of the sunlit grass (its
    # brightest twentieth), which comes out at full brightness; each surface
    # its target colour at that light, divided by its texture's mean, which
    # multiplies it again.
    light = {name: loop_colours(objects[name]) for name in names}
    sunlit = float(np.percentile(luminance(light["grass"]), 95))
    # The house's walls face away from the sun: their typical light is their
    # middle one, so they come out as the frame's red there.
    walls_typical = float(np.median(luminance(light["siding"])))
    for name in names:
        obj = objects[name]
        colours = np.ones((len(obj.data.loops), 4))
        on_walls = name in ("siding", "trim", "openings", "gable_window")
        relative = light[name][:, :3] / (walls_typical if on_walls else sunlit)
        texture = texture_of.get(name)
        mean = textures[texture[0]][1] if texture else 1.0
        target = np.tile(np.array(TARGETS[name]), (len(obj.data.loops), 1))
        if name == "rock":
            # snow on whatever faces up
            for polygon in obj.data.polygons:
                if polygon.normal.z > 0.66:
                    for li in polygon.loop_indices:
                        target[li] = ROCK_SNOW
        if name == "grass":
            # dry grass showing through, to the right of the view, as in the Vine
            for loop in obj.data.loops:
                x, y, _ = obj.data.vertices[loop.vertex_index].co
                dx, dy = x - CAMERA_XY[0], y - CAMERA_XY[1]
                bearing = math.degrees(math.atan2(dx, max(dy, 0.1)))
                k = min(1.0, max(0.0, (bearing - 32.0) / 8.0)) * min(1.0, max(0.0, (dy - 2.0) / 2.0))
                target[loop.index] = (1 - k) * np.ones(3) + k * np.array(DRY_GRASS) / 0.72
        colours[:, :3] = np.clip(relative * target / mean, 0.0, 1.0)
        set_loop_colours(obj, colours)
        obj.data.materials.clear()
        texture = texture_of.get(name)
        path = textures[texture[0]][0] if texture else None
        obj.data.materials.append(export_material(name, path, texture[1] if texture else True))

    # One mesh for each texture: the shed's walls with the house's, its roof
    # with the house's, in their own colours.
    for into, other in (("siding", "shed"), ("roof", "shed_roof")):
        bpy.ops.object.select_all(action="DESELECT")
        objects[into].select_set(True)
        objects[other].select_set(True)
        bpy.context.view_layer.objects.active = objects[into]
        bpy.ops.object.join()
        objects[into].data.materials.clear()
        objects[into].data.materials.append(export_material(into, textures[into][0], True))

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
