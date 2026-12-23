"""The gallery, for the title screen: 001's room, with its light baked
into textures instead of into many vertices. The walls are a few big
quads and the sheet a coarse version of 001's, each with a small grey
texture of its own holding the light that fell on it (baked from 001's
full sheet), multiplied by one colour; the floor and the plinth keep
their light in vertex colours. About a third of 001's triangles.

    cd art && uv run --group render scenes/gallery/004/gallery.py

writes scene.glb beside it, by REQUIREMENTS.md, and its textures
in build/scenes/ to look at.

Blender's axes: X to the right, Y into the room, Z up (the .glb is Y up;
the exporter turns it). The camera stands at y = -3 and looks into the
room; the umbrella's centre is at the origin's x and y."""

import math
import random
from pathlib import Path

import bpy
import numpy as np
from PIL import Image

ART = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent / "scene.glb"
BUILD = ART / "build" / "scenes" / "gallery-004"
BUILD.mkdir(parents=True, exist_ok=True)

random.seed(2013_05_16)
np.random.seed(2013_05_16)

# ---------------------------------------------------------------------------
# The room's measurements, in metres

WALL_HEIGHT = 3.0
BACK_WALL_Y = 1.0           # behind the umbrella
ALCOVE_Y = 1.4              # the deeper wall, to the left
ALCOVE_EDGE_X = -0.8        # where the back wall ends and the alcove begins
SEAM_X = 0.45               # the seam between the back wall's two panels
SEAM_HALF = 0.02            # a 4 cm gap
SEAM_DEPTH = 0.04
RIGHT_WALL_X = 1.6
BACK_WALL_END_X = 1.55      # leaves a slit at the corner, with light behind
SLAB_X0, SLAB_X1 = -2.8, -1.35   # the freestanding panel on the left
SLAB_Y0, SLAB_Y1 = -0.14, -0.06
SLAB_HEIGHT = 2.6
PLINTH_X = 0.3              # half its width
# Just behind the umbrella's rim: the umbrella rests in front of it,
# covering its top, as in the Vine.
PLINTH_Y0, PLINTH_Y1 = 0.06, 0.5
PLINTH_HEIGHT = 0.65

UMBRELLA_Z = 0.98           # the canopy's centre: low enough to hide the plinth's top
UMBRELLA_SCALE = 1.05       # 1.05 m across

CAMERA = (0.0, -3.0, 1.15)
LOOK_AT = (0.0, 0.0, 1.0)

# Heights along the walls: closer together near the floor, where the
# corners darken.
WALL_ZS = [0.0, 0.06, 0.2, 0.5, 1.1, 2.0, WALL_HEIGHT]

# ---------------------------------------------------------------------------
# Colours (linear, as glTF and Cycles want them)


def srgb(hex_colour):
    """A colour as a designer writes it, in linear terms."""
    out = []
    for i in (0, 2, 4):
        s = int(hex_colour[i:i + 2], 16) / 255
        out.append(s / 12.92 if s <= 0.04045 else ((s + 0.055) / 1.055) ** 2.4)
    return tuple(out)


WALL = srgb("eef0f4")       # white paint, a little cool
SHEET = srgb("dcdcd8")      # the drop sheet: plastic, a little grey
BOARDS = srgb("d2bc9a")     # pale floorboards
PLINTH = srgb("f4f4f2")
TAPE = srgb("e8508c")       # the scrap of pink tape
LIGHT = (1.0, 1.0, 1.0)

# What a typical point of each surface comes out as, on the screen: taken
# from the Vine's frame. The bake decides only how the light varies across
# a surface (its corners, folds and seams), not how bright each one is.
# The walls all follow the back wall, so the alcove and the panel keep
# their shade relative to it.
TARGETS = {
    "back_wall": srgb("cdd0d4"),
    "alcove": srgb("cdd0d4"),
    "right_wall": srgb("cdd0d4"),
    "panel": srgb("cdd0d4"),
    "edges": srgb("cdd0d4"),
    "floor": srgb("c2b89e"),
    "sheet": srgb("b6b8b2"),
    "tape": srgb("d84a84"),
    "plinth": srgb("bfc2c1"),
}

# ---------------------------------------------------------------------------
# Textures: grey, small, multiplied by the vertex colours on the N64


def save_grey(name, pixels):
    pixels = np.clip(np.round(pixels), 0, 255).astype(np.uint8)
    path = BUILD / f"{name}.png"
    Image.fromarray(pixels, "L").save(path)
    big = Image.fromarray(pixels, "L").resize((pixels.shape[1] * 8, pixels.shape[0] * 8), Image.NEAREST)
    big.save(BUILD / f"{name}-8x.png")
    return path, float(pixels.mean()) / 255


def smooth_noise(height, width, cells):
    """Noise that wraps at the edges (so the texture tiles), from a coarse
    grid of random values, blended between them."""
    grid = np.random.rand(cells, cells)
    ys = np.arange(height) * cells / height
    xs = np.arange(width) * cells / width
    y0 = np.floor(ys).astype(int)
    x0 = np.floor(xs).astype(int)
    fy = (ys - y0)[:, None]
    fx = (xs - x0)[None, :]
    fy = fy * fy * (3 - 2 * fy)
    fx = fx * fx * (3 - 2 * fx)
    y1 = (y0 + 1) % cells
    x1 = (x0 + 1) % cells
    a = grid[y0][:, x0]
    b = grid[y0][:, x1]
    c = grid[y1][:, x0]
    d = grid[y1][:, x1]
    return a * (1 - fx) * (1 - fy) + b * fx * (1 - fy) + c * (1 - fx) * fy + d * fx * fy


def boards_texture():
    """Four boards across (32 texels, 0.48 m), 1.6 m of their length (64
    texels): each its own tone, a grain along it, a dark gap between, and a
    butt joint somewhere along each."""
    width, height = 32, 64
    t = np.zeros((height, width))
    for board in range(4):
        x0 = board * 8
        tone = 238 + random.uniform(-10, 8)
        # the grain: streaks along the board, a few texels long
        streaks = np.repeat(np.random.rand(height // 4), 4)
        for x in range(8):
            column = tone + 10 * (streaks - 0.5) + 6 * (smooth_noise(height, 1, 8)[:, 0] - 0.5)
            t[:, x0 + x] = column + random.uniform(-2, 2)
        t[:, x0] = 175                                  # the gap
        joint = random.randrange(4, height - 4)
        t[joint, x0 + 1:x0 + 8] = 200
    return save_grey("boards", t)


def plastic_texture():
    """Thin plastic sheeting: bright, with creases: a thin bright line and a
    darker one beside it."""
    size = 32
    t = np.full((size, size), 240.0)
    for _ in range(6):
        angle = random.uniform(0, math.pi)
        dx, dy = math.cos(angle), math.sin(angle)
        cx, cy = random.uniform(0, size), random.uniform(0, size)
        for y in range(size):
            for x in range(size):
                # distance to the crease's line, wrapping so the texture tiles
                nearest = 99.0
                for oy in (-size, 0, size):
                    for ox in (-size, 0, size):
                        d = abs((x + ox - cx) * dy - (y + oy - cy) * dx)
                        nearest = min(nearest, d)
                if nearest < 0.7:
                    t[y, x] += 12
                elif nearest < 1.8:
                    t[y, x] -= 22
    return save_grey("plastic", t + 2 * (np.random.rand(size, size) - 0.5))


# ---------------------------------------------------------------------------
# Building surfaces


class Surface:
    """One part of the room: its polygons, its colour, its texture."""

    def __init__(self, name, texture, albedo, uv_axes, uv_scale, uv_rect=None):
        self.name = name
        self.texture = texture          # a key in the textures, or None
        self.albedo = albedo
        self.uv_axes = uv_axes          # which two coordinates map to (u, v)
        self.uv_scale = uv_scale        # metres for one repeat of the texture
        # For a baked texture: the rectangle it covers, ((u0, u1), (v0, v1))
        # in metres, along uv_axes; the texture spans it exactly, once.
        self.uv_rect = uv_rect
        self.vertices = []
        self.faces = []

    def grid(self, us, vs, place, facing, keep=None):
        """A grid of quads: place(u, v) gives each point; facing is the way
        the surface should face (into the room). keep(u, v), given a quad's
        middle, leaves out the quads it says no to (ones nobody will see)."""
        first = len(self.vertices)
        for v in vs:
            for u in us:
                self.vertices.append(place(u, v))
        row = len(us)
        for j in range(len(vs) - 1):
            for i in range(len(us) - 1):
                if keep is not None and not keep((us[i] + us[i + 1]) / 2, (vs[j] + vs[j + 1]) / 2):
                    continue
                a = first + j * row + i
                quad = [a, a + 1, a + row + 1, a + row]
                if np.dot(normal_of(self.vertices, quad), facing) < 0:
                    quad.reverse()
                self.faces.append(quad)

    def triangle_count(self):
        return sum(len(face) - 2 for face in self.faces)


def normal_of(vertices, quad):
    p0, p1, p2 = (np.array(vertices[k]) for k in quad[:3])
    n = np.cross(p1 - p0, p2 - p0)
    if np.linalg.norm(n) < 1e-9:
        p3 = np.array(vertices[quad[3]])
        n = np.cross(p2 - p0, p3 - p0)
    return n


def spaced(a, b, near_a=(), near_b=(), middle=0):
    """Points from a to b: some close to a, some close to b (where corners
    darken), and a few evenly between."""
    points = [a] + [a + d for d in near_a]
    if middle:
        lo = points[-1]
        hi = b - (near_b[-1] if near_b else 0)
        points += [lo + (hi - lo) * k / (middle + 1) for k in range(1, middle + 1)]
    points += [b - d for d in reversed(near_b)] + [b]
    return points


FACING_CAMERA = (0, -1, 0)      # toward -Y
FACING_LEFT = (-1, 0, 0)
FACING_RIGHT = (1, 0, 0)
FACING_UP = (0, 0, 1)
FACING_BACK = (0, 1, 0)


# The walls' baked textures: each covers one flat rectangle of wall, once.
BACK_WALL_RECT = ((ALCOVE_EDGE_X, BACK_WALL_END_X), (0.0, WALL_HEIGHT))
ALCOVE_RECT = ((-3.2, ALCOVE_EDGE_X), (0.0, WALL_HEIGHT))
RIGHT_WALL_RECT = ((-1.2, BACK_WALL_Y - 0.05), (0.0, WALL_HEIGHT))
PANEL_RECT = ((SLAB_X0, SLAB_X1), (0.0, SLAB_HEIGHT))

# The narrow faces (the seam's sides, the alcove's end, the panel's end)
# keep their light in vertex colours, as single quads: they meet the big
# quads along whole edges, so no vertex sits partway along another's edge
# (a T-junction, which leaves a crack of missing pixels).
EDGE_ZS = [0.0, WALL_HEIGHT]


def build_walls():
    """The walls as big quads, their light to come from their textures: the
    back wall's two panels and the seam's floor between them share one
    texture, and the alcove, the right wall and the panel each have their
    own. The narrow faces are in `edges`, lit by their vertices."""
    back_wall = Surface("back_wall", "back_wall", WALL, (0, 2), 1.0, BACK_WALL_RECT)
    alcove = Surface("alcove", "alcove", WALL, (0, 2), 1.0, ALCOVE_RECT)
    right_wall = Surface("right_wall", "right_wall", WALL, (1, 2), 1.0, RIGHT_WALL_RECT)
    panel = Surface("panel", "panel", WALL, (0, 2), 1.0, PANEL_RECT)
    edges = Surface("edges", None, WALL, (1, 2), 1.0)
    tall = [0.0, WALL_HEIGHT]

    # The back wall, two panels with the seam between: the seam's floor is
    # set back, but seen straight on, in the same texture.
    back_wall.grid([ALCOVE_EDGE_X, SEAM_X - SEAM_HALF], tall, lambda x, z: (x, BACK_WALL_Y, z), FACING_CAMERA)
    back_wall.grid([SEAM_X + SEAM_HALF, BACK_WALL_END_X], tall, lambda x, z: (x, BACK_WALL_Y, z), FACING_CAMERA)
    back_wall.grid([SEAM_X - SEAM_HALF, SEAM_X + SEAM_HALF], tall,
                   lambda x, z: (x, BACK_WALL_Y + SEAM_DEPTH, z), FACING_CAMERA)
    edges.grid([BACK_WALL_Y, BACK_WALL_Y + SEAM_DEPTH], EDGE_ZS,
               lambda y, z: (SEAM_X - SEAM_HALF, y, z), FACING_RIGHT)
    edges.grid([BACK_WALL_Y, BACK_WALL_Y + SEAM_DEPTH], EDGE_ZS,
               lambda y, z: (SEAM_X + SEAM_HALF, y, z), FACING_LEFT)

    # The alcove to the left: its deeper wall, and the back wall's end.
    alcove.grid([-3.2, ALCOVE_EDGE_X], tall, lambda x, z: (x, ALCOVE_Y, z), FACING_CAMERA)
    edges.grid([BACK_WALL_Y, ALCOVE_Y], EDGE_ZS, lambda y, z: (ALCOVE_EDGE_X, y, z), FACING_LEFT)

    # The right wall, coming forward from the corner.
    right_wall.grid([-1.2, BACK_WALL_Y - 0.05], tall, lambda y, z: (RIGHT_WALL_X, y, z), FACING_LEFT)

    # The freestanding panel on the left: its face, and its end.
    panel.grid([SLAB_X0, SLAB_X1], [0.0, SLAB_HEIGHT], lambda x, z: (x, SLAB_Y0, z), FACING_CAMERA)
    slab_zs = [z for z in EDGE_ZS if z < SLAB_HEIGHT] + [SLAB_HEIGHT]
    edges.grid([SLAB_Y0, SLAB_Y1], slab_zs, lambda y, z: (SLAB_X1, y, z), FACING_RIGHT)
    return [back_wall, alcove, right_wall, panel, edges]


# ---------------------------------------------------------------------------
# Where surfaces meet: shared edges, never one through or on another
#
# The N64's depth buffer can't tell apart surfaces a few millimetres apart,
# so nothing here passes through or lies on anything else (REQUIREMENTS.md).
# The floor is triangulated around the walls' feet, the panel's foot and the
# sheet's edge, so it meets each of them along an edge they share. The sheet
# is triangulated around the plinth's foot and the tape: the plinth stands
# on the sheet's own vertices, and the tape is a piece of the sheet.


def inside(point, polygon):
    """Whether a point is inside a polygon (a list of (x, y)), by counting
    the edges a ray from it crosses."""
    x, y = point
    crossings = 0
    for (x0, y0), (x1, y1) in zip(polygon, polygon[1:] + polygon[:1]):
        if (y0 > y) != (y1 > y):
            if x < x0 + (y - y0) * (x1 - x0) / (y1 - y0):
                crossings += 1
    return crossings % 2 == 1


def distance_to_outline(point, polygon):
    x, y = point
    nearest = 99.0
    for (x0, y0), (x1, y1) in zip(polygon, polygon[1:] + polygon[:1]):
        dx, dy = x1 - x0, y1 - y0
        t = max(0.0, min(1.0, ((x - x0) * dx + (y - y0) * dy) / (dx * dx + dy * dy)))
        nearest = min(nearest, math.hypot(x - (x0 + t * dx), y - (y0 + t * dy)))
    return nearest


def triangulate(points, loops):
    """Triangles over points (a list of (x, y)), each loop (a list of
    indices into points, closed) kept as edges. Returns the points as the
    triangulation has them, the triangles as triples of indices into them,
    and for each point, the indices of the points given that it came from."""
    from mathutils import Vector
    from mathutils.geometry import delaunay_2d_cdt
    edges = []
    for loop in loops:
        edges += [(a, b) for a, b in zip(loop, loop[1:] + loop[:1])]
    out_points, _, triangles, origins, _, _ = delaunay_2d_cdt([Vector(p) for p in points], edges, [], 0, 1e-6)
    return [(p.x, p.y) for p in out_points], [list(t) for t in triangles], [set(o) for o in origins]


class Points:
    """Points for a triangulation, each added once."""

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


def add_triangles(surface, vertices, triangles, facing):
    """Triangles into a surface, each turned to face the given way."""
    first = len(surface.vertices)
    surface.vertices += vertices
    for t in triangles:
        face = [first + k for k in t]
        if np.dot(normal_of(surface.vertices, face + face[:1]), facing) < 0:
            face.reverse()
        surface.faces.append(face)


def ring(x0, y0, x1, y1, step):
    """A rectangle's outline, anticlockwise, with points along its sides at
    most `step` apart."""
    corners = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    out = []
    for (ax, ay), (bx, by) in zip(corners, corners[1:] + corners[:1]):
        n = max(1, math.ceil(math.hypot(bx - ax, by - ay) / step))
        out += [(ax + (bx - ax) * k / n, ay + (by - ay) * k / n) for k in range(n)]
    return out


# ---------------------------------------------------------------------------
# The sheet, the plinth on it, the tape in it

SHEET_X0, SHEET_X1 = -1.25, 1.4    # clear of the panel's foot on the left
SHEET_Y0, SHEET_Y1 = -1.15, 0.93
SHEET_RAGGED = 0.06

# Where the sheet isn't folded, how far it stands off the boards (its edge
# is on them); and the plinth stands on it there.
SHEET_BASE = 0.008

# Each fold: a point on its ridge, the ridge's direction, its height, and
# how far to either side it reaches.
SHEET_FOLDS = [
    (-0.9, 0.1, 1.1, 0.08, 0.28),
    (0.7, 0.4, 2.2, 0.07, 0.25),
    (-0.2, 0.75, 0.2, 0.09, 0.22),       # bunched toward the wall
    (1.0, -0.5, 1.7, 0.06, 0.22),
    (-1.0, -0.6, 2.6, 0.05, 0.2),
    (0.5, -0.95, 0.4, 0.05, 0.2),
]

PLINTH_OUTLINE = ring(-PLINTH_X, PLINTH_Y0, PLINTH_X, PLINTH_Y1, 0.22)

TAPE_CENTRE = (-0.95, -0.62)
TAPE_ANGLE = math.radians(20)
TAPE_HALF = (0.07, 0.02)


def tape_outline():
    cx, cy = TAPE_CENTRE
    c, s = math.cos(TAPE_ANGLE), math.sin(TAPE_ANGLE)
    hx, hy = TAPE_HALF
    return [(cx + a * hx * c - b * hy * s, cy + a * hx * s + b * hy * c)
            for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]


def sheet_outline():
    """The sheet's ragged edge, where it lies on the boards."""
    # Kept inside the room's front edge (y = -1.2), so the floor's edge
    # there isn't crossed.
    return [(x + random.uniform(-SHEET_RAGGED, SHEET_RAGGED), max(-1.19, y + random.uniform(-SHEET_RAGGED, SHEET_RAGGED)))
            for x, y in ring(SHEET_X0, SHEET_Y0, SHEET_X1, SHEET_Y1, 0.25)]


def sheet_height(x, y, outline):
    """The drop sheet: down on the boards at its edge, rucked into a few long
    folds, and flat where the plinth stands on it."""
    folds = 0.0
    for fx, fy, angle, height, width in SHEET_FOLDS:
        d = abs((x - fx) * math.sin(angle) - (y - fy) * math.cos(angle))
        if d < width:
            folds += height * (1 - d / width)
    # flat round the plinth's foot
    px = max(0.0, abs(x) - PLINTH_X)
    py = max(0.0, PLINTH_Y0 - y, y - PLINTH_Y1)
    folds *= min(1.0, math.hypot(px, py) / 0.25)
    # and coming down to the boards at the edge
    lift = min(1.0, distance_to_outline((x, y), outline) / 0.2)
    lift = lift * lift * (3 - 2 * lift)
    return lift * (SHEET_BASE + folds)


SHEET_RECT = ((SHEET_X0 - SHEET_RAGGED, SHEET_X1 + SHEET_RAGGED), (SHEET_Y0 - SHEET_RAGGED, SHEET_Y1 + SHEET_RAGGED))


def build_sheet(outline, columns, rows, name="sheet"):
    """The sheet, and the tape that's a piece of it: its inside points on a
    loose grid of columns by rows. The sheet's light is baked into an image
    over SHEET_RECT; the sheet drawn has 001's plastic, repeating, and the
    tape no texture."""
    sheet = Surface(name, "plastic", SHEET, (0, 1), 1.0)
    tape = Surface(name + "_tape", None, TAPE, (0, 1), 1.0)
    sheet.bake_rect = tape.bake_rect = SHEET_RECT
    tape_ring = tape_outline()

    points = Points()
    edge = points.loop(outline)
    foot = points.loop(PLINTH_OUTLINE)
    piece = points.loop(tape_ring)
    fixed = set(edge) | set(foot) | set(piece)

    # The sheet's own points, inside: a loose grid, a little shaken.
    for j in range(rows):
        for i in range(columns):
            x = SHEET_X0 + (SHEET_X1 - SHEET_X0) * (i + 0.5) / columns + random.uniform(-0.04, 0.04)
            y = SHEET_Y0 + (SHEET_Y1 - SHEET_Y0) * (j + 0.5) / rows + random.uniform(-0.04, 0.04)
            clear = min(distance_to_outline((x, y), outline), distance_to_outline((x, y), PLINTH_OUTLINE),
                        distance_to_outline((x, y), tape_ring))
            if inside((x, y), outline) and not inside((x, y), PLINTH_OUTLINE) and clear > 0.1:
                points.add((x, y))

    xy, triangles, origins = triangulate(points.points, [edge, foot, piece])

    # Each point's height, once, so the sheet and the tape agree on it.
    edge, foot = set(edge), set(foot)
    heights = []
    for (x, y), origin in zip(xy, origins):
        if origin & edge:
            heights.append(0.0)
        elif origin & foot:
            heights.append(SHEET_BASE)
        else:
            jitter = 0.0 if origin & fixed else random.uniform(0, 0.02)
            heights.append(sheet_height(x, y, outline) + jitter * min(1.0, distance_to_outline((x, y), outline) / 0.2))
    vertices = [(x, y, z) for (x, y), z in zip(xy, heights)]

    sheet_triangles, tape_triangles = [], []
    for t in triangles:
        centre = (sum(xy[k][0] for k in t) / 3, sum(xy[k][1] for k in t) / 3)
        if not inside(centre, outline) or inside(centre, PLINTH_OUTLINE):
            continue
        (tape_triangles if inside(centre, tape_ring) else sheet_triangles).append(t)
    add_triangles(sheet, vertices, sheet_triangles, FACING_UP)
    add_triangles(tape, vertices, tape_triangles, FACING_UP)
    return sheet, tape


def build_floor(walls, outline):
    """The boards: everywhere the walls, the panel and the sheet leave, and
    meeting each of them on their own vertices."""
    floor = Surface("floor", "boards", BOARDS, (0, 1), (0.48, 1.6))
    room = [(-3.2, -1.2), (RIGHT_WALL_X, -1.2), (RIGHT_WALL_X, BACK_WALL_Y - 0.05),
            (BACK_WALL_END_X, BACK_WALL_Y),
            (SEAM_X + SEAM_HALF, BACK_WALL_Y), (SEAM_X + SEAM_HALF, BACK_WALL_Y + SEAM_DEPTH),
            (SEAM_X - SEAM_HALF, BACK_WALL_Y + SEAM_DEPTH), (SEAM_X - SEAM_HALF, BACK_WALL_Y),
            (ALCOVE_EDGE_X, BACK_WALL_Y), (ALCOVE_EDGE_X, ALCOVE_Y), (-3.2, ALCOVE_Y)]
    panel_foot = [(SLAB_X0, SLAB_Y0), (SLAB_X1, SLAB_Y0), (SLAB_X1, SLAB_Y1), (SLAB_X0, SLAB_Y1)]

    points = Points()
    loops = [points.loop(room), points.loop(panel_foot), points.loop(outline)]
    # The walls' feet, so the floor's edge has a vertex wherever theirs do.
    for surface in walls:
        for x, y, z in surface.vertices:
            if z == 0.0:
                points.add((x, y))

    # Inside: closer together toward the walls, where the corners darken.
    xs = [-2.9, -2.4, -1.9, -1.5, -0.9, -0.3, 0.3, 0.9, 1.25, 1.43, 1.52]
    ys = [-1.0, -0.6, -0.2, 0.2, 0.55, 0.78, 0.92, 1.1, 1.3]
    holes = [panel_foot, outline]
    for y in ys:
        for x in xs:
            p = (x, y)
            near = min(distance_to_outline(p, loop) for loop in [room] + holes)
            if inside(p, room) and not any(inside(p, h) for h in holes) and near > 0.05:
                points.add(p)

    xy, triangles, _ = triangulate(points.points, loops)
    vertices = [(x, y, 0.0) for x, y in xy]
    kept = []
    for t in triangles:
        centre = (sum(xy[k][0] for k in t) / 3, sum(xy[k][1] for k in t) / 3)
        if inside(centre, room) and not any(inside(centre, h) for h in holes):
            kept.append(t)
    add_triangles(floor, vertices, kept, FACING_UP)
    return floor


def build_plinth():
    """Standing on the sheet: its foot is the sheet's own outline round it,
    at the sheet's height there."""
    plinth = Surface("plinth", None, PLINTH, (0, 2), 1.0)
    xs = sorted({x for x, y in PLINTH_OUTLINE})
    ys = sorted({y for x, y in PLINTH_OUTLINE})
    zs = [SHEET_BASE, 0.06, 0.25, PLINTH_HEIGHT]
    plinth.grid(xs, zs, lambda x, z: (x, PLINTH_Y0, z), FACING_CAMERA)
    plinth.grid(ys, zs, lambda y, z: (PLINTH_X, y, z), FACING_RIGHT)
    plinth.grid(ys, zs, lambda y, z: (-PLINTH_X, y, z), FACING_LEFT)
    plinth.grid(xs, ys, lambda x, y: (x, y, PLINTH_HEIGHT), FACING_UP)
    plinth.grid(xs, zs, lambda x, z: (x, PLINTH_Y1, z), FACING_BACK)     # rows as its sides', no T-junctions
    return plinth


def build_light():
    """The slit of light at the right-hand corner: a bright strip behind the
    gap, white whatever the bake says."""
    light = Surface("light", None, LIGHT, (0, 2), 1.0)
    light.grid([BACK_WALL_END_X - 0.1, RIGHT_WALL_X + 0.1], [0.0, WALL_HEIGHT],
               lambda x, z: (x, BACK_WALL_Y + 0.1, z), FACING_CAMERA)
    return light


# ---------------------------------------------------------------------------
# Blender: objects, materials, the bake, the export


def clear_blender():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def make_object(surface, for_bake=False):
    mesh = bpy.data.meshes.new(surface.name)
    mesh.from_pydata(surface.vertices, [], surface.faces)
    mesh.update()
    uv = mesh.uv_layers.new(name="UVMap")
    a, b = surface.uv_axes
    scale = surface.uv_scale if isinstance(surface.uv_scale, tuple) else (surface.uv_scale,) * 2
    for loop in mesh.loops:
        p = surface.vertices[loop.vertex_index]
        rect = surface.uv_rect
        if for_bake and rect is None:
            rect = getattr(surface, "bake_rect", None)
        if rect is not None:
            (u0, u1), (v0, v1) = rect
            uv.data[loop.index].uv = ((p[a] - u0) / (u1 - u0), (p[b] - v0) / (v1 - v0))
        else:
            uv.data[loop.index].uv = (p[a] / scale[0], p[b] / scale[1])
    colours = mesh.color_attributes.new(name="Col", type="FLOAT_COLOR", domain="CORNER")
    mesh.color_attributes.active_color = colours
    obj = bpy.data.objects.new(surface.name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def bake_material(name, albedo, emission=0.0):
    material = bpy.data.materials.new(name + "_bake")
    material.use_nodes = True
    nodes = material.node_tree.nodes
    bsdf = nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (*albedo, 1.0)
    bsdf.inputs["Roughness"].default_value = 1.0
    if emission:
        bsdf.inputs["Emission Color"].default_value = (*albedo, 1.0)
        bsdf.inputs["Emission Strength"].default_value = emission
    return material


def export_material(name, image_path):
    """What the .glb carries: a grey texture (or none), white otherwise; the
    colour is all in the vertex colours."""
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    nodes = material.node_tree.nodes
    bsdf = nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (1.0, 1.0, 1.0, 1.0)
    if image_path is not None:
        image = bpy.data.images.load(str(image_path))
        image.colorspace_settings.name = "sRGB"
        node = nodes.new("ShaderNodeTexImage")
        node.image = image
        node.interpolation = "Linear"
        material.node_tree.links.new(node.outputs["Color"], bsdf.inputs["Base Color"])
    return material


def setup_scene():
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 256
    scene.render.resolution_x = 320
    scene.render.resolution_y = 240

    # Flat, cool, fluorescent: a sky-like light from everywhere above and in
    # front (the room has no ceiling or fourth wall), and a broad panel of
    # light overhead.
    world = bpy.data.worlds.new("world")
    world.use_nodes = True
    background = world.node_tree.nodes["Background"]
    background.inputs["Color"].default_value = (0.93, 0.96, 1.0, 1.0)
    background.inputs["Strength"].default_value = 1.0
    scene.world = world

    light_data = bpy.data.lights.new("overhead", type="AREA")
    light_data.shape = "RECTANGLE"
    light_data.size = 3.0
    light_data.size_y = 2.0
    light_data.energy = 400.0
    light_data.color = (0.95, 0.98, 1.0)
    light = bpy.data.objects.new("overhead", light_data)
    light.location = (0.0, 0.2, 3.4)
    scene.collection.objects.link(light)

    camera_data = bpy.data.cameras.new("camera")
    camera_data.sensor_fit = "VERTICAL"
    camera_data.angle_y = math.radians(50)
    camera_data.clip_start = 0.1
    camera_data.clip_end = 30.0
    camera = bpy.data.objects.new("camera", camera_data)
    camera.location = CAMERA
    direction = np.array(LOOK_AT) - np.array(CAMERA)
    from mathutils import Vector
    camera.rotation_euler = Vector(direction).to_track_quat("-Z", "Y").to_euler()
    scene.collection.objects.link(camera)
    scene.camera = camera

    umbrella = bpy.data.objects.new("umbrella", None)
    umbrella.location = (0.0, 0.0, UMBRELLA_Z)
    # The exporter turns Blender's local -Y into glTF's local +Z: unrotated,
    # the anchor faces the camera, as the brief wants.
    umbrella.scale = (UMBRELLA_SCALE,) * 3
    scene.collection.objects.link(umbrella)
    return scene


# The baked textures: 64 by 64 texels of grey (4 KB, all the N64's texture
# memory holds), baked four times finer and averaged down.
BAKED_SIZE = 64
BAKE_FINER = 4
BAKE_SAMPLES = 64           # each texel averages 16 of them: 1,024 samples
VERTEX_SAMPLES = 256


def bake(objects, target):
    bpy.ops.object.select_all(action="DESELECT")
    for obj in objects:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = objects[0]
    bpy.ops.object.bake(type="DIFFUSE", pass_filter={"DIRECT", "INDIRECT"}, target=target, margin=8 * BAKE_FINER)


def loop_colours(obj):
    attribute = obj.data.color_attributes["Col"]
    values = np.zeros(len(attribute.data) * 4)
    attribute.data.foreach_get("color", values)
    return values.reshape(-1, 4)


def set_loop_colours(obj, colours):
    obj.data.color_attributes["Col"].data.foreach_set("color", colours.reshape(-1))


def luminance(light):
    return light[..., :3] @ np.array([0.2126, 0.7152, 0.0722])


def to_srgb(v):
    v = np.clip(v, 0.0, 1.0)
    return np.where(v <= 0.0031308, v * 12.92, 1.055 * np.power(v, 1 / 2.4) - 0.055)


def bake_image(name):
    """An image for a texture's bake, at BAKE_FINER times its size."""
    size = BAKED_SIZE * BAKE_FINER
    image = bpy.data.images.new(name + "_bake", size, size, float_buffer=True)
    return image


def give_bake_image(obj, image):
    """The object's bake material, with the image as its active node: where
    Cycles writes the bake."""
    material = obj.data.materials[0]
    node = material.node_tree.nodes.new("ShaderNodeTexImage")
    node.image = image
    material.node_tree.nodes.active = node


def image_light(image):
    """The baked light, averaged down to the texture's size: rows from the
    bottom (as Blender keeps them) turned to rows from the top."""
    size = BAKED_SIZE * BAKE_FINER
    pixels = np.zeros(size * size * 4, dtype=np.float32)
    image.pixels.foreach_get(pixels)
    light = luminance(pixels.reshape(size, size, 4))
    light = light.reshape(BAKED_SIZE, BAKE_FINER, BAKED_SIZE, BAKE_FINER).mean(axis=(1, 3))
    return light[::-1]


def texel_centres(rect):
    """Where each texel's centre is, in metres along the rectangle's axes,
    rows from the top (v1) down."""
    (u0, u1), (v0, v1) = rect
    us = u0 + (np.arange(BAKED_SIZE) + 0.5) / BAKED_SIZE * (u1 - u0)
    vs = v1 - (np.arange(BAKED_SIZE) + 0.5) / BAKED_SIZE * (v1 - v0)
    return us, vs


def mottle(rect):
    """The walls' paint: a soft mottle, about 25 cm across, a few percent."""
    (u0, u1), (v0, v1) = rect
    cells = max(2, round(4 * max(u1 - u0, v1 - v0)))
    return 1.0 + 0.03 * (smooth_noise(BAKED_SIZE, BAKED_SIZE, cells) - 0.5) * 2


def creases(rect):
    """The sheet's plastic, as 001's texture has it (6 creases to its square
    metre; a thin bright line and a darker one beside each), drawn across
    the whole sheet at the texture's size."""
    (u0, u1), (v0, v1) = rect
    metres_per_texel = (u1 - u0) / BAKED_SIZE
    scale = 0.03125 / metres_per_texel        # 001's texels, in these
    t = np.full((BAKED_SIZE, BAKED_SIZE), 240.0)
    ys, xs = np.mgrid[0:BAKED_SIZE, 0:BAKED_SIZE] + 0.5
    count = round(6 * (u1 - u0) * (v1 - v0))
    for _ in range(count):
        angle = random.uniform(0, math.pi)
        dx, dy = math.cos(angle), math.sin(angle)
        cx, cy = random.uniform(0, BAKED_SIZE), random.uniform(0, BAKED_SIZE)
        d = np.abs((xs - cx) * dy - (ys - cy) * dx)
        t[d < 0.7 * scale] += 12
        t[(d >= 0.7 * scale) & (d < 1.8 * scale)] -= 22
    t += 2 * (np.random.rand(BAKED_SIZE, BAKED_SIZE) - 0.5)
    return t / 240.0


def baked_texture(name, light, typical, target, detail=None, mask=None):
    """A grey texture and the one colour it's multiplied by, so that each
    texel comes out as the target made lighter or darker as its light is
    more or less than the typical light. The texture's brightest texels are
    near white; the colour is the target at that brightness."""
    relative = light / typical
    if detail is not None:
        relative = relative * detail
    seen = relative[mask] if mask is not None else relative.ravel()
    brightest = float(np.percentile(seen, 99.5))
    target = np.array(target)
    y = float(luminance(target))
    grey = to_srgb(y * relative) / to_srgb(y * brightest)
    path, _ = save_grey(name, 255 * np.clip(grey, 0.0, 1.0))
    colour = np.clip(target * brightest, 0.0, 1.0)
    return path, colour


def main():
    clear_blender()
    scene = setup_scene()
    boards = boards_texture()
    plastic = plastic_texture()

    walls = build_walls()
    outline = sheet_outline()
    # Two sheets: 001's, finely folded, for the bake to light; and a coarse
    # one to draw, onto which that light goes as a texture. They share the
    # outline, the plinth's foot and the tape, so the floor and the plinth
    # meet either.
    state = random.getstate()
    fine_sheet, fine_tape = build_sheet(outline, 14, 11, "fine_sheet")
    random.setstate(state)
    sheet, tape = build_sheet(outline, 7, 5)
    floor = build_floor(walls, outline)
    plinth = build_plinth()
    light = build_light()

    drawn = walls + [floor, sheet, tape, plinth, light]
    lit = walls + [floor, fine_sheet, fine_tape, plinth, light]
    print("triangles:", {s.name: s.triangle_count() for s in drawn},
          "total", sum(s.triangle_count() for s in drawn))

    objects = {}
    for surface in lit:
        obj = make_object(surface, for_bake=True)
        emission = 4.0 if surface.name == "light" else 0.0
        obj.data.materials.append(bake_material(surface.name, surface.albedo, emission))
        objects[surface.name] = obj

    # The light. Into vertex colours, for what's lit by its vertices: the
    # floor, the plinth, the narrow faces, the light. Into images, for the
    # walls and the sheet (and the tape, part of the sheet's).
    by_vertices = ["edges", "floor", "plinth", "light"]
    by_texture = {"back_wall": ["back_wall"], "alcove": ["alcove"], "right_wall": ["right_wall"],
                  "panel": ["panel"], "sheet": ["fine_sheet", "fine_sheet_tape"]}
    scene.cycles.samples = VERTEX_SAMPLES
    bake([objects[name] for name in by_vertices], "VERTEX_COLORS")
    vertex_light = {name: loop_colours(objects[name]) for name in by_vertices}

    images = {}
    for texture, names in by_texture.items():
        images[texture] = bake_image(texture)
        for name in names:
            give_bake_image(objects[name], images[texture])
    scene.cycles.samples = BAKE_SAMPLES
    bake([objects[name] for names in by_texture.values() for name in names], "IMAGE_TEXTURES")
    image_lights = {texture: image_light(image) for texture, image in images.items()}

    # How bright each surface typically is, against which its light is
    # measured: for all the walls, the back wall's middle light (as in
    # 001), so the alcove and the panel keep their shade relative to it.
    us, vs = texel_centres(SHEET_RECT)
    on_sheet = np.array([[inside((u, v), outline) and not inside((u, v), PLINTH_OUTLINE) for u in us] for v in vs])
    walls_typical = float(np.median(image_lights["back_wall"]))
    typical = {"back_wall": walls_typical, "alcove": walls_typical, "right_wall": walls_typical,
               "panel": walls_typical, "edges": walls_typical,
               "sheet": float(np.median(image_lights["sheet"][on_sheet]))}
    for name in ("floor", "plinth"):
        typical[name] = float(np.median(luminance(vertex_light[name])))

    # The textures, and the colour each is multiplied by.
    rects = {"back_wall": BACK_WALL_RECT, "alcove": ALCOVE_RECT, "right_wall": RIGHT_WALL_RECT,
             "panel": PANEL_RECT, "sheet": SHEET_RECT}
    textures = {"boards": boards[0], "plastic": plastic[0]}
    texture_colours = {}
    for texture, light in image_lights.items():
        if texture == "sheet":
            continue        # its light goes into the drawn sheet's vertices
        detail = creases(rects[texture]) if texture == "sheet" else mottle(rects[texture])
        mask = on_sheet if texture == "sheet" else None
        path, colour = baked_texture(texture, light, typical[texture], TARGETS[texture], detail, mask)
        textures[texture] = path
        texture_colours[texture] = colour
    # The drawn sheet's light, at each of its corners, from the bake's
    # image of the fine sheet's light.
    def sheet_light_at(x, y):
        us, vs = texel_centres(SHEET_RECT)
        light = image_lights["sheet"]
        fx = np.interp(x, us, np.arange(BAKED_SIZE))
        fy = np.interp(y, vs[::-1], np.arange(BAKED_SIZE)[::-1])
        x0, y0 = int(fx), int(fy)
        x1, y1 = min(x0 + 1, BAKED_SIZE - 1), min(y0 + 1, BAKED_SIZE - 1)
        tx, ty = fx - x0, fy - y0
        top = light[y0, x0] * (1 - tx) + light[y0, x1] * tx
        bottom = light[y1, x0] * (1 - tx) + light[y1, x1] * tx
        return top * (1 - ty) + bottom * ty

    # What's drawn: the fine sheet and its tape go, the coarse come in.
    for name in ("fine_sheet", "fine_sheet_tape"):
        bpy.data.objects.remove(objects.pop(name))
    for surface in (sheet, tape):
        objects[surface.name] = make_object(surface)
        objects[surface.name].data.materials.append(bake_material(surface.name, surface.albedo))

    for surface in drawn:
        obj = objects[surface.name]
        colours = np.ones((len(obj.data.loops), 4))
        if surface.name == "light":
            pass
        elif surface.name in vertex_light:
            texture_mean = boards[1] if surface.texture == "boards" else 1.0
            relative = vertex_light[surface.name][:, :3] / typical[surface.name]
            colours[:, :3] = np.clip(relative * np.array(TARGETS[surface.name]) / texture_mean, 0.0, 1.0)
        elif surface.name in ("sheet", "sheet_tape"):
            texture_mean = plastic[1] if surface.texture == "plastic" else 1.0
            target = np.array(TARGETS["sheet" if surface.name == "sheet" else "tape"])
            for loop in obj.data.loops:
                x, y, _ = surface.vertices[loop.vertex_index]
                relative = sheet_light_at(x, y) / typical["sheet"]
                colours[loop.index, :3] = np.clip(relative * target / texture_mean, 0.0, 1.0)
        else:
            colours[:, :3] = texture_colours[surface.texture]
        set_loop_colours(obj, colours)

    # One mesh for each material: fewer draws on the N64.
    by_material = {}
    for surface in drawn:
        by_material.setdefault(surface.texture or "plain", []).append(objects[surface.name])
    for name, group in by_material.items():
        bpy.ops.object.select_all(action="DESELECT")
        for obj in group:
            obj.select_set(True)
        bpy.context.view_layer.objects.active = group[0]
        if len(group) > 1:
            bpy.ops.object.join()
        group[0].name = name
        group[0].data.materials.clear()
        material = export_material(name, textures.get(name))
        if name not in ("boards", "plastic"):
            for node in material.node_tree.nodes:
                if node.type == "TEX_IMAGE":
                    node.extension = "EXTEND"       # once, not repeating
        group[0].data.materials.append(material)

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
    )
    print("wrote", OUT)


main()
