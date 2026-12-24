"""Alex's type, for the title screen: two pieces of movable type, A and F,
on a dark wooden desk by a brass dish, close up and warm, as his photo has
them. Built as an N64 game would have it.

    cd art && uv run --group render scenes/type/001/type.py

writes scene.glb beside it (REQUIREMENTS.md), and its textures in
build/scenes/type-001/ to look at.

The letters are geometry: each face is triangulated with the letter's
outline (and the A's counter) as edges, the letter raised from its
shoulder, so the light shapes it. They're drawn with strokes at least six
pixels wide where the camera sees them, so they read at 320 by 240.

The photo's warmth (Instagram's: shadows lifted to purple-maroon,
highlights to cream, the corners darker) is put into the vertex colours
after the bake, as a grade.

Real size, in metres: the sorts are 13 mm by 11 mm, 24 mm high. Blender's
axes: X to the right, Y away from the camera, Z up; the desk at z = 0."""

import math
import random
from pathlib import Path

import bpy
import numpy as np
from PIL import Image

ART = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent / "scene.glb"
BUILD = ART / "build" / "scenes" / "type-001"
BUILD.mkdir(parents=True, exist_ok=True)

random.seed(1984)
np.random.seed(1984)

# ---------------------------------------------------------------------------
# Where things are, in metres

CAMERA = (-0.012, -0.048, 0.060)
LOOK_AT = (0.010, 0.008, 0.010)
FOCUS = (0.003, 0.0, 0.014)
FOV_DEGREES = 48

SORT = (0.0105, 0.0150, 0.0233)     # across, along the letters (taller), up to its shoulder (type-high)
RELIEF = 0.0009                     # the letter above the shoulder
TURN = math.radians(-14)            # both sorts, the same way
# As in the photo: side by side, touching, the F a little toward the
# letters' feet. In the sorts' own frame: across, toward the letters' tops.
F_FROM_A = (SORT[0] + 0.0002, -0.45 * SORT[1])


def sort_centres():
    c, s = math.cos(TURN), math.sin(TURN)
    fx, fy = F_FROM_A
    a = (-fx / 2, -fy / 2)
    f = (fx / 2, fy / 2)
    turned = [(x * c - y * s, x * s + y * c) for x, y in (a, f)]
    return [("A", turned[0], TURN), ("F", turned[1], TURN)]


SORTS = sort_centres()

DISH_CENTRE = (0.105, 0.095)
DISH_RADIUS = 0.115
DISH_HEIGHT = 0.014
DISH_LIP = 0.004
DISH_SIDES = 40

BOOK_CENTRE = (-0.095, 0.045)
BOOK_SIZE = (0.10, 0.16, 0.022)
BOOK_TURN = math.radians(-28)

DESK = 0.35                         # the desk, out from the sorts each way

# ---------------------------------------------------------------------------
# Colours (sRGB as written; linear for glTF and Cycles)


def srgb(hex_colour):
    out = []
    for i in (0, 2, 4):
        s = int(hex_colour[i:i + 2], 16) / 255
        out.append(s / 12.92 if s <= 0.04045 else ((s + 0.055) / 1.055) ** 2.4)
    return tuple(out)


COLOURS = {
    "desk": srgb("6a2c26"),
    "metal": srgb("a08a80"),
    "sort_side": srgb("4a3632"),
    "dish": srgb("e8c890"),
    "dish_rim": srgb("8a4428"),
    "book": srgb("e8b850"),
    "pages": srgb("f0e0b8"),
}

# The grade: each colour, as sRGB, taken from black-and-white to these.
GRADE_BLACK = np.array([0x2c, 0x0a, 0x22]) / 255.0
GRADE_WHITE = np.array([0xff, 0xf4, 0xd8]) / 255.0
VIGNETTE = 0.34                     # how much darker the corners are

# ---------------------------------------------------------------------------
# Textures (grey, multiplying their surfaces' colours)


def save_texture(name, pixels):
    pixels = np.clip(np.round(pixels), 0, 255).astype(np.uint8)
    path = BUILD / f"{name}.png"
    Image.fromarray(pixels, "L").save(path)
    Image.fromarray(pixels, "L").resize((pixels.shape[1] * 8, pixels.shape[0] * 8), Image.NEAREST).save(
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


DESK_REPEAT = 0.08                  # metres of desk to one repeat of its grain


def desk_texture():
    """Dark wood: long soft grain across, a few fine scratches (each two
    texels wide, so they hold), the odd crumb."""
    t = 200 + 40 * smooth_noise(32, 32, 8, 2) + 10 * (np.random.rand(32, 32) - 0.5)
    for _ in range(4):
        y0 = random.randint(0, 31)
        slope = random.uniform(-0.3, 0.3)
        for x in range(32):
            y = int(y0 + slope * x) % 32
            t[y, x] = 246
            t[(y + 1) % 32, x] = 236
    return save_texture("desk", t)


def metal_texture():
    """Worn type metal: mottled, the odd darker fleck of old ink."""
    t = 220 + 30 * (smooth_noise(32, 32, 4) - 0.5) + 16 * (np.random.rand(32, 32) - 0.5)
    t[np.random.rand(32, 32) > 0.93] = 150
    return save_texture("metal", t)


def pages_texture():
    """A book's pages, seen at their edges: fine lines."""
    t = np.zeros((32, 32))
    for y in range(32):
        t[y, :] = 236 if y % 2 else 206
    return save_texture("pages", t)


# ---------------------------------------------------------------------------
# Surfaces


class Surface:
    def __init__(self, name, texture=None):
        self.name = name
        self.texture = texture
        self.vertices = []
        self.uvs = []
        self.colours = []
        self.faces = []

    def add(self, vertices, uvs, triangles, facing=None, colour=(1, 1, 1)):
        first = len(self.vertices)
        self.vertices += [tuple(map(float, v)) for v in vertices]
        self.uvs += [tuple(map(float, uv)) for uv in uvs]
        self.colours += [tuple(colour)] * len(vertices)
        for t in triangles:
            face = [first + k for k in t]
            if facing is not None:
                p0, p1, p2 = (np.array(self.vertices[k]) for k in face)
                f = facing(np.mean([p0, p1, p2], axis=0)) if callable(facing) else np.array(facing)
                if np.dot(np.cross(p1 - p0, p2 - p0), f) < 0:
                    face.reverse()
            self.faces.append(face)

    def quad(self, a, b, c, d, uv=((0, 0), (1, 0), (1, 1), (0, 1)), facing=None, colour=(1, 1, 1)):
        self.add([a, b, c, d], uv, [[0, 1, 2], [0, 2, 3]], facing, colour)

    def triangle_count(self):
        return len(self.faces)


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


def centroid(xy, t):
    return tuple(np.mean([xy[k] for k in t], axis=0))


class Points:
    def __init__(self):
        self.points = []
        self.index = {}

    def add(self, p):
        key = (round(p[0], 7), round(p[1], 7))
        if key not in self.index:
            self.index[key] = len(self.points)
            self.points.append(key)
        return self.index[key]

    def loop(self, polygon):
        return [self.add(p) for p in polygon]


# ---------------------------------------------------------------------------
# The letters, on the face's own square (0 to 1 across, 0 to 1 up the
# face, toward its back; the face is taller than wide): serif capitals
# with thick and thin strokes, as Alex's are, drawn upright and then
# slanted into his italic, which leans left, the reverse of the usual. His
# A has its thick stroke on the left, as a usual A's is on the right. The
# thinnest strokes are 0.07 of the face across (0.7 mm), about four pixels
# where the camera sees them.

SLANT = -0.22       # across, for each unit up: leaning left, about 12 degrees
SQUEEZE = 0.84      # across, so the slanted letter stays on its face


def _A():
    # Legs as lines across the face: the left thin, the right thick, both
    # from the feet (v 0.15) to the apex (v 0.90).
    def left_out(v): return 0.20 + 0.36 * (v - 0.15)
    def left_in(v): return left_out(v) + 0.075
    def right_out(v): return 0.83 - 0.3733 * (v - 0.15)
    def right_in(v): return right_out(v) - 0.15
    bar_low, bar_high = 0.33, 0.40
    meet = 0.15 + (0.68 - 0.275) / (0.36 + 0.3733)    # where the inner edges meet
    outline = [(0.12, 0.10), (0.35, 0.10), (0.35, 0.15), (left_in(0.15), 0.15),
               (left_in(bar_low), bar_low), (right_in(bar_low), bar_low), (right_in(0.15), 0.15),
               (0.62, 0.15), (0.62, 0.10), (0.90, 0.10), (0.90, 0.15), (right_out(0.15), 0.15),
               (right_out(0.90), 0.90), (left_out(0.90), 0.90), (left_out(0.15), 0.15), (0.12, 0.15)]
    counter = [(left_in(bar_high), bar_high), (right_in(bar_high), bar_high), (left_in(meet), meet)]
    return outline, [counter]


def _F():
    # A thick stem, thin arms, the top arm's end serif dropping down.
    outline = [(0.20, 0.10), (0.54, 0.10), (0.54, 0.15), (0.44, 0.15), (0.44, 0.48), (0.64, 0.48),
               (0.64, 0.42), (0.70, 0.42), (0.70, 0.62), (0.64, 0.62), (0.64, 0.55), (0.44, 0.55),
               (0.44, 0.83), (0.74, 0.83), (0.74, 0.70), (0.81, 0.70), (0.81, 0.90), (0.20, 0.90),
               (0.20, 0.85), (0.30, 0.85), (0.30, 0.15), (0.20, 0.15)]
    return outline, []


def _italic(points):
    return [(0.5 + SQUEEZE * (u - 0.5) + SLANT * (v - 0.5), v) for u, v in points]


def _area(points):
    return sum(u0 * v1 - u1 * v0 for (u0, v0), (u1, v1) in zip(points, points[1:] + points[:1])) / 2


def _letter(shape):
    """Slanted; the outline counterclockwise and the holes clockwise, so
    each wall's normal (along the edge, crossed with up) faces out of the
    metal."""
    outline, holes = shape
    outline = _italic(outline)
    holes = [_italic(hole) for hole in holes]
    across = [u for u, v in outline]
    shift = 0.5 - (min(across) + max(across)) / 2      # centred on its face
    outline = [(u + shift, v) for u, v in outline]
    holes = [[(u + shift, v) for u, v in hole] for hole in holes]
    if _area(outline) < 0:
        outline.reverse()
    for hole in holes:
        if _area(hole) > 0:
            hole.reverse()
    return outline, holes


def _mirrored(shape):
    outline, holes = shape
    return [(1 - u, v) for u, v in outline], [[(1 - u, v) for u, v in hole] for hole in holes]


LETTERS = {"A": _letter(_mirrored(_A())), "F": _letter(_F())}


def build_sorts(face, sides):
    """Each sort: its sides, dark; its face, the shoulder and the letter
    raised on it, with the letter's walls between them."""
    feet = []
    w, d, h = SORT
    for letter, (cx, cy), turn in SORTS:
        c, s = math.cos(turn), math.sin(turn)

        def place(u, v, z):
            x, y = (u - 0.5) * w, (v - 0.5) * d
            return (cx + x * c - y * s, cy + x * s + y * c, z)

        corners = [(0, 0), (1, 0), (1, 1), (0, 1)]
        feet.append([place(u, v, 0)[:2] for u, v in corners])
        for i in range(4):
            (u0, v0), (u1, v1) = corners[i], corners[(i + 1) % 4]
            mid = np.array(place((u0 + u1) / 2, (v0 + v1) / 2, 0)) - np.array((cx, cy, 0))
            sides.quad(place(u0, v0, 0), place(u1, v1, 0), place(u1, v1, h), place(u0, v0, h),
                       ((u0 * 0.4, 0), (u1 * 0.4, 0), (u1 * 0.4, 0.8), (u0 * 0.4, 0.8)), facing=mid,
                       colour=COLOURS["sort_side"])
        outline, holes = LETTERS[letter]
        points = Points()
        loops = [points.loop(corners), points.loop(outline)] + [points.loop(hole) for hole in holes]
        xy, triangles = triangulate(points.points, loops)
        for t in triangles:
            m = centroid(xy, t)
            if not inside(m, corners):
                continue
            raised = inside(m, outline) and not any(inside(m, hole) for hole in holes)
            z = h + RELIEF if raised else h
            colour = COLOURS["metal"] if raised else tuple(v * 0.72 for v in COLOURS["metal"])
            face.add([place(*xy[k], z) for k in t], [xy[k] for k in t], [[0, 1, 2]], facing=(0, 0, 1),
                     colour=colour)
        # the letter's walls, from the shoulder up
        for loop in [outline] + holes:
            for i in range(len(loop)):
                (u0, v0), (u1, v1) = loop[i], loop[(i + 1) % len(loop)]
                out = np.array([v1 - v0, -(u1 - u0)])     # out of the metal, on the face
                facing = np.array(place(*(np.array([(u0 + u1) / 2, (v0 + v1) / 2]) + 0.01 * out), 0)) - \
                    np.array(place((u0 + u1) / 2, (v0 + v1) / 2, 0))
                face.quad(place(u0, v0, h), place(u1, v1, h), place(u1, v1, h + RELIEF), place(u0, v0, h + RELIEF),
                          ((u0, v0), (u1, v1), (u1, v1), (u0, v0)), facing=facing, colour=COLOURS["metal"])
    return feet


def build_dish(dish):
    """A big round brass dish: its outside, its lip, its inside, its floor."""
    cx, cy = DISH_CENTRE
    r_out, r_in = DISH_RADIUS, DISH_RADIUS - DISH_LIP
    floor_z = 0.003
    ring = [(math.cos(2 * math.pi * k / DISH_SIDES), math.sin(2 * math.pi * k / DISH_SIDES)) for k in range(DISH_SIDES)]
    centre = np.array((cx, cy, 0))
    for k in range(DISH_SIDES):
        (a0, b0), (a1, b1) = ring[k], ring[(k + 1) % DISH_SIDES]
        out0, out1 = (cx + r_out * a0, cy + r_out * b0), (cx + r_out * a1, cy + r_out * b1)
        in0, in1 = (cx + r_in * a0, cy + r_in * b0), (cx + r_in * a1, cy + r_in * b1)
        dish.quad((*out0, 0), (*out1, 0), (*out1, DISH_HEIGHT), (*out0, DISH_HEIGHT),
                  facing=lambda p: p - centre, colour=COLOURS["dish_rim"])
        dish.quad((*out0, DISH_HEIGHT), (*out1, DISH_HEIGHT), (*in1, DISH_HEIGHT), (*in0, DISH_HEIGHT),
                  facing=(0, 0, 1), colour=COLOURS["dish_rim"])
        dish.quad((*in0, floor_z), (*in1, floor_z), (*in1, DISH_HEIGHT), (*in0, DISH_HEIGHT),
                  facing=lambda p: centre - p, colour=COLOURS["dish"])
        dish.add([(cx, cy, floor_z), (*in0, floor_z), (*in1, floor_z)], [(0, 0)] * 3, [[0, 1, 2]],
                 facing=(0, 0, 1), colour=COLOURS["dish"])
    return [(cx + r_out * a, cy + r_out * b) for a, b in ring]


def build_book(cover, pages):
    """The corner of a book: its yellow cover on top, its pages' edges at
    its sides."""
    cx, cy = BOOK_CENTRE
    w, d, h = BOOK_SIZE
    c, s = math.cos(BOOK_TURN), math.sin(BOOK_TURN)

    def place(x, y, z):
        return (cx + x * c - y * s, cy + x * s + y * c, z)

    corners = [(-w / 2, -d / 2), (w / 2, -d / 2), (w / 2, d / 2), (-w / 2, d / 2)]
    centre = np.array((cx, cy, 0))
    for i in range(4):
        (x0, y0), (x1, y1) = corners[i], corners[(i + 1) % 4]
        length = math.hypot(x1 - x0, y1 - y0)
        mid = np.array(place((x0 + x1) / 2, (y0 + y1) / 2, 0)) - centre
        pages.quad(place(x0, y0, 0), place(x1, y1, 0), place(x1, y1, h), place(x0, y0, h),
                   ((0, 0), (length / 0.02, 0), (length / 0.02, 1), (0, 1)), facing=mid, colour=COLOURS["pages"])
    cover.quad(*[place(x, y, h) for x, y in corners], facing=(0, 0, 1), colour=COLOURS["book"])
    return [place(x, y, 0)[:2] for x, y in corners]


def edge_distance(p, polygon):
    """How far a point is from a polygon's edges."""
    best = math.inf
    for a, b in zip(polygon, polygon[1:] + polygon[:1]):
        a, b, q = np.array(a), np.array(b), np.array(p)
        t = np.clip(np.dot(q - a, b - a) / np.dot(b - a, b - a), 0, 1)
        best = min(best, float(np.linalg.norm(q - (a + t * (b - a)))))
    return best


def build_desk(desk, holes):
    """The desk, round every foot."""
    boundary = [(-DESK, -DESK), (DESK, -DESK), (DESK, DESK), (-DESK, DESK)]
    points = Points()
    loops = [points.loop(boundary)] + [points.loop(h) for h in holes]
    for x in np.linspace(-DESK, DESK, 15)[1:-1]:
        for y in np.linspace(-DESK, DESK, 15)[1:-1]:
            p = (float(x), float(y))
            if not any(inside(p, h) for h in holes) and min(edge_distance(p, h) for h in holes) > 0.01:
                points.add(p)
    # closer round the sorts, where their shadows fall
    for (cx, cy) in ((0.003, 0.0),):
        for r in (0.016, 0.026, 0.04):
            for k in range(12):
                a = 2 * math.pi * k / 12
                p = (cx + r * math.cos(a), cy + r * math.sin(a))
                if not any(inside(p, h) for h in holes) and min(edge_distance(p, h) for h in holes) > 0.002:
                    points.add(p)
    xy, triangles = triangulate(points.points, loops)
    kept = [t for t in triangles if not any(inside(centroid(xy, t), h) for h in holes)]
    desk.add([(x, y, 0.0) for x, y in xy], [(x / DESK_REPEAT, y / DESK_REPEAT) for x, y in xy], kept,
             facing=(0, 0, 1), colour=COLOURS["desk"])


# ---------------------------------------------------------------------------
# Blender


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
    bsdf.inputs["Roughness"].default_value = 0.9
    return material


def export_material(name, image_path):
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


def setup_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 512
    from mathutils import Vector

    world = bpy.data.worlds.new("world")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs["Color"].default_value = (1.0, 0.85, 0.7, 1.0)
    world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.15
    scene.world = world
    # A warm lamp, close, above and behind to the right: the faces bright,
    # the sides in shade, the dish glowing.
    data = bpy.data.lights.new("lamp", type="AREA")
    data.size = 0.12
    data.energy = 9.0
    data.color = (1.0, 0.88, 0.7)
    lamp = bpy.data.objects.new("lamp", data)
    lamp.location = (0.12, 0.16, 0.30)
    lamp.rotation_euler = Vector((-0.12, -0.16, -0.30)).to_track_quat("-Z", "Y").to_euler()
    scene.collection.objects.link(lamp)

    camera_data = bpy.data.cameras.new("camera")
    camera_data.sensor_fit = "VERTICAL"
    camera_data.angle_y = math.radians(FOV_DEGREES)
    camera_data.clip_start = 0.01
    camera_data.clip_end = 2.0
    camera = bpy.data.objects.new("camera", camera_data)
    camera.location = CAMERA
    camera.rotation_euler = Vector(np.array(LOOK_AT) - np.array(CAMERA)).to_track_quat("-Z", "Y").to_euler()
    scene.collection.objects.link(camera)
    scene.camera = camera

    focus = bpy.data.objects.new("focus", None)
    focus.location = FOCUS
    scene.collection.objects.link(focus)
    return scene, camera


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


def to_linear(s):
    s = np.clip(s, 0.0, 1.0)
    return np.where(s <= 0.04045, s / 12.92, ((s + 0.055) / 1.055) ** 2.4)


def screen_distance(camera, points):
    """How far each point is from the middle of the picture: 0 there, about
    1 at the corners."""
    from mathutils import Vector
    from bpy_extras.object_utils import world_to_camera_view
    scene = bpy.context.scene
    out = []
    for p in points:
        v = world_to_camera_view(scene, camera, Vector(p))
        out.append(math.hypot((v.x - 0.5) * 2 * 4 / 3, (v.y - 0.5) * 2) / math.hypot(4 / 3, 1))
    return np.array(out)


def main():
    scene, camera = setup_scene()
    scene.render.resolution_x, scene.render.resolution_y = 320, 240
    textures = {"desk": desk_texture(), "metal": metal_texture(), "pages": pages_texture()}
    s = {
        "faces": Surface("faces", "metal"), "sides": Surface("sides", "metal"), "dish": Surface("dish"),
        "cover": Surface("cover"), "pages": Surface("pages", "pages"), "desk": Surface("desk", "desk"),
    }
    feet = build_sorts(s["faces"], s["sides"])
    holes = feet + [build_dish(s["dish"]), build_book(s["cover"], s["pages"])]
    build_desk(s["desk"], holes)
    print("triangles:", {n: x.triangle_count() for n, x in s.items()},
          "total", sum(x.triangle_count() for x in s.values()))

    objects = {}
    for name, surface in s.items():
        obj = make_object(surface)
        albedo = np.mean(surface.colours, axis=0) if surface.colours else (0.5, 0.5, 0.5)
        obj.data.materials.append(bake_material(name, tuple(albedo)))
        objects[name] = obj
    bpy.ops.object.select_all(action="DESELECT")
    for obj in objects.values():
        obj.select_set(True)
    bpy.context.view_layer.objects.active = objects["desk"]
    bpy.ops.object.bake(type="DIFFUSE", pass_filter={"DIRECT", "INDIRECT"}, target="VERTEX_COLORS")

    # Each corner: its colour at its light (against the faces' typical
    # light), then the photo's grade: as sRGB, from black and white to
    # purple-maroon and cream; darker toward the picture's corners; then
    # linear again, divided by its texture's mean.
    typical = float(np.median(luminance(loop_colours(objects["faces"]))))
    for name, surface in s.items():
        obj = objects[name]
        light = loop_colours(obj)[:, :3] / typical
        own = np.array([surface.colours[loop.vertex_index] for loop in obj.data.loops])
        lit = to_srgb(np.clip(light * own * 0.85, 0, 1))
        graded = GRADE_BLACK + lit * (GRADE_WHITE - GRADE_BLACK)
        world = [obj.matrix_world @ obj.data.vertices[loop.vertex_index].co for loop in obj.data.loops]
        r = screen_distance(camera, [tuple(p) for p in world])
        graded *= (1 - VIGNETTE * np.clip(r, 0, 1.2) ** 2)[:, None]
        mean = textures[surface.texture][1] if surface.texture else 1.0
        colours = np.ones((len(obj.data.loops), 4))
        colours[:, :3] = np.clip(to_linear(graded) / mean, 0, 1)
        set_loop_colours(obj, colours)
        obj.data.materials.clear()
        path = textures[surface.texture][0] if surface.texture else None
        obj.data.materials.append(export_material(name, path))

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
