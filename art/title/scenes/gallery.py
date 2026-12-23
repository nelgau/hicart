"""The gallery, for the title screen: the white room of Alex's Vine of
2013-05-16, where the rainbow umbrella spins, built as an N64 game would
have it. Few polygons, three small grey textures, and the light baked into
the vertex colours with Blender's Cycles beforehand, as 1998's tools did.

    cd art && uv run --group render title/scenes/gallery.py

writes title/scenes/gallery.glb, by SCENES.md's requirements, and its textures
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

ART = Path(__file__).resolve().parents[2]
OUT = ART / "title" / "scenes" / "gallery.glb"
BUILD = ART / "build" / "scenes"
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
    "walls": srgb("cdd0d4"),
    "side_walls": srgb("cdd0d4"),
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


def wall_texture():
    """Paint on board: a soft mottle, and a fine grain."""
    size = 32
    t = 246 + 8 * (smooth_noise(size, size, 4) - 0.5) + 2 * (np.random.rand(size, size) - 0.5)
    return save_grey("wall", t)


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

    def __init__(self, name, texture, albedo, uv_axes, uv_scale):
        self.name = name
        self.texture = texture          # a key in TEXTURES, or None
        self.albedo = albedo
        self.uv_axes = uv_axes          # which two coordinates map to (u, v)
        self.uv_scale = uv_scale        # metres for one repeat of the texture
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
        return 2 * len(self.faces)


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


def build_walls():
    walls = Surface("walls", "wall", WALL, (0, 2), 1.0)
    side_walls = Surface("side_walls", "wall", WALL, (1, 2), 1.0)

    # The back wall, two panels with the seam between.
    left_panel = spaced(ALCOVE_EDGE_X, SEAM_X - SEAM_HALF, near_a=(0.08,), near_b=(0.06,), middle=2)
    walls.grid(left_panel, WALL_ZS, lambda x, z: (x, BACK_WALL_Y, z), FACING_CAMERA)
    right_panel = spaced(SEAM_X + SEAM_HALF, BACK_WALL_END_X, near_a=(0.06,), near_b=(0.06,), middle=2)
    walls.grid(right_panel, WALL_ZS, lambda x, z: (x, BACK_WALL_Y, z), FACING_CAMERA)

    # The seam: the gap's floor, set back, and its two sides.
    walls.grid([SEAM_X - SEAM_HALF, SEAM_X + SEAM_HALF], WALL_ZS,
               lambda x, z: (x, BACK_WALL_Y + SEAM_DEPTH, z), FACING_CAMERA)
    side_walls.grid([BACK_WALL_Y, BACK_WALL_Y + SEAM_DEPTH], WALL_ZS,
                    lambda y, z: (SEAM_X - SEAM_HALF, y, z), FACING_RIGHT)
    side_walls.grid([BACK_WALL_Y, BACK_WALL_Y + SEAM_DEPTH], WALL_ZS,
                    lambda y, z: (SEAM_X + SEAM_HALF, y, z), FACING_LEFT)

    # The alcove to the left: its deeper wall, and the back wall's end.
    alcove = spaced(-3.2, ALCOVE_EDGE_X, near_b=(0.08,), middle=2)
    walls.grid(alcove, WALL_ZS, lambda x, z: (x, ALCOVE_Y, z), FACING_CAMERA)
    side_walls.grid(spaced(BACK_WALL_Y, ALCOVE_Y, near_b=(0.08,)), WALL_ZS,
                    lambda y, z: (ALCOVE_EDGE_X, y, z), FACING_LEFT)

    # The right wall, coming forward from the corner.
    right = spaced(-1.2, BACK_WALL_Y - 0.05, near_b=(0.08, 0.3), middle=1)
    side_walls.grid(right, WALL_ZS, lambda y, z: (RIGHT_WALL_X, y, z), FACING_LEFT)

    # The freestanding panel on the left: its face, and its end.
    slab_zs = [z for z in WALL_ZS if z < SLAB_HEIGHT] + [SLAB_HEIGHT]
    walls.grid(spaced(SLAB_X0, SLAB_X1, near_b=(0.1,), middle=1), slab_zs,
               lambda x, z: (x, SLAB_Y0, z), FACING_CAMERA)
    side_walls.grid([SLAB_Y0, SLAB_Y1], slab_zs, lambda y, z: (SLAB_X1, y, z), FACING_RIGHT)
    return [walls, side_walls]


def under_sheet(x, y):
    """Whether a point of the floor is surely under the drop sheet (the
    sheet's edges wander by up to SHEET_RAGGED)."""
    margin = SHEET_RAGGED + 0.04
    return (SHEET_X0 + margin < x < SHEET_X1 - margin) and (SHEET_Y0 + margin < y < SHEET_Y1 - margin)


def build_floor():
    floor = Surface("floor", "boards", BOARDS, (0, 1), (0.48, 1.6))
    margin = SHEET_RAGGED + 0.04
    xs = [-3.2, -2.6, -2.0, SHEET_X0 - 0.1, SHEET_X0 + margin, 0.0,
          SHEET_X1 - margin, SHEET_X1 + 0.06, RIGHT_WALL_X - 0.08, RIGHT_WALL_X]
    xs = sorted(set(xs + [ALCOVE_EDGE_X]))
    ys = [-1.2, SHEET_Y0 + margin, -0.2, SHEET_Y1 - margin, SHEET_Y1 + 0.03, BACK_WALL_Y]
    floor.grid(xs, ys, lambda x, y: (x, y, 0.0), FACING_UP, keep=lambda x, y: not under_sheet(x, y))
    alcove_xs = [x for x in xs if x <= ALCOVE_EDGE_X]
    floor.grid(alcove_xs, spaced(BACK_WALL_Y, ALCOVE_Y, near_b=(0.08,)), lambda x, y: (x, y, 0.0), FACING_UP)
    return floor


def sheet_height(x, y):
    """The drop sheet: lying on the floor, rucked into a few long folds, and
    flat where the plinth stands on it."""
    h = LAYER_GAP + 0.004
    for fx, fy, angle, height, width in SHEET_FOLDS:
        d = abs((x - fx) * math.sin(angle) - (y - fy) * math.cos(angle))
        if d < width:
            h += height * (1 - d / width)
    # flatter under and around the plinth
    px = max(0.0, abs(x) - PLINTH_X)
    py = max(0.0, PLINTH_Y0 - y, y - PLINTH_Y1)
    near_plinth = math.hypot(px, py)
    if near_plinth < 0.25:
        h = LAYER_GAP + 0.004 + (h - LAYER_GAP - 0.004) * (near_plinth / 0.25)
    return h


# Each fold: a point on its ridge, the ridge's direction, its height, and
# how far to either side it reaches.
SHEET_FOLDS = [
    (-0.9, 0.1, 1.1, 0.08, 0.28),
    (0.7, 0.4, 2.2, 0.07, 0.25),
    (-0.2, 0.75, 0.2, 0.09, 0.22),       # bunched toward the wall
    (1.0, -0.5, 1.7, 0.06, 0.22),
    (-1.2, -0.6, 2.6, 0.05, 0.2),
    (0.5, -0.95, 0.4, 0.05, 0.2),
]


SHEET_X0, SHEET_X1 = -1.6, 1.4
SHEET_Y0, SHEET_Y1 = -1.15, 0.93
SHEET_RAGGED = 0.06

# How far one surface lying on another must sit above it, for the N64's
# depth buffer to keep them apart at this distance (a few millimetres is
# its limit at 3 m).
LAYER_GAP = 0.015


def under_plinth(x, y):
    return -PLINTH_X < x < PLINTH_X and PLINTH_Y0 < y < PLINTH_Y1


def on_plinth_outline(x, y):
    return ((x in (-PLINTH_X, PLINTH_X) and PLINTH_Y0 <= y <= PLINTH_Y1)
            or (y in (PLINTH_Y0, PLINTH_Y1) and -PLINTH_X <= x <= PLINTH_X))


def build_sheet():
    """The sheet's grid has lines along the plinth's foot, and nothing under
    it."""
    sheet = Surface("sheet", "plastic", SHEET, (0, 1), 1.0)
    us = [SHEET_X0, -1.35, -1.1, -0.85, -0.6, -0.45, -PLINTH_X, -0.1, 0.1, PLINTH_X, 0.45, 0.65,
          0.85, 1.1, SHEET_X1]
    vs = [SHEET_Y0, -0.9, -0.7, -0.5, -0.3, -0.12, PLINTH_Y0, 0.28, PLINTH_Y1, 0.7, SHEET_Y1]

    def place(x, y):
        if x in (us[0], us[-1]) or y in (vs[0], vs[-1]):
            # ragged edges, lying flat on the boards: 1.5 cm up, enough for
            # the N64's depth buffer to keep it in front of them
            x += random.uniform(-SHEET_RAGGED, SHEET_RAGGED)
            y += random.uniform(-SHEET_RAGGED, SHEET_RAGGED)
            return (x, y, LAYER_GAP)
        if on_plinth_outline(x, y):
            return (x, y, sheet_height(x, y))
        x += random.uniform(-0.03, 0.03)
        y += random.uniform(-0.03, 0.03)
        return (x, y, sheet_height(x, y) + random.uniform(0, 0.025))

    sheet.grid(us, vs, place, FACING_UP, keep=lambda x, y: not under_plinth(x, y))
    return sheet


def build_tape(sheet):
    """The scrap of pink tape, lying on the sheet: each corner set just above
    the sheet's surface beneath it."""
    from mathutils.bvhtree import BVHTree
    surface = BVHTree.FromPolygons(sheet.vertices, sheet.faces)

    tape = Surface("tape", None, TAPE, (0, 1), 1.0)
    cx, cy, angle = -1.0, -0.62, math.radians(20)
    ux, uy = 0.07 * math.cos(angle), 0.07 * math.sin(angle)
    vx, vy = -0.02 * math.sin(angle), 0.02 * math.cos(angle)

    def place(a, b):
        x, y = cx + a * ux + b * vx, cy + a * uy + b * vy
        hit, _, _, _ = surface.ray_cast((x, y, 1.0), (0.0, 0.0, -1.0))
        return (x, y, hit.z + LAYER_GAP)

    tape.grid([-1, 1], [-1, 1], place, FACING_UP)
    return tape


def build_plinth():
    plinth = Surface("plinth", None, PLINTH, (0, 2), 1.0)
    xs = [-PLINTH_X, -PLINTH_X + 0.08, PLINTH_X - 0.08, PLINTH_X]
    zs = [0.0, 0.05, 0.18, 0.4, PLINTH_HEIGHT]
    ys = [PLINTH_Y0, PLINTH_Y0 + 0.08, PLINTH_Y1 - 0.08, PLINTH_Y1]
    plinth.grid(xs, zs, lambda x, z: (x, PLINTH_Y0, z), FACING_CAMERA)
    plinth.grid(ys, zs, lambda y, z: (PLINTH_X, y, z), FACING_RIGHT)
    plinth.grid(ys, zs, lambda y, z: (-PLINTH_X, y, z), FACING_LEFT)
    plinth.grid(xs, ys, lambda x, y: (x, y, PLINTH_HEIGHT), FACING_UP)
    plinth.grid([-PLINTH_X, PLINTH_X], [0.0, PLINTH_HEIGHT], lambda x, z: (x, PLINTH_Y1, z), FACING_BACK)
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


def make_object(surface):
    mesh = bpy.data.meshes.new(surface.name)
    mesh.from_pydata(surface.vertices, [], surface.faces)
    mesh.update()
    uv = mesh.uv_layers.new(name="UVMap")
    a, b = surface.uv_axes
    scale = surface.uv_scale if isinstance(surface.uv_scale, tuple) else (surface.uv_scale,) * 2
    for loop in mesh.loops:
        p = surface.vertices[loop.vertex_index]
        u = p[a] / scale[0]
        if a == 1 and surface.name == "side_walls":
            u = -u
        uv.data[loop.index].uv = (u, p[b] / scale[1])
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


def bake(objects):
    bpy.ops.object.select_all(action="DESELECT")
    for obj in objects:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = objects[0]
    bpy.ops.object.bake(type="DIFFUSE", pass_filter={"DIRECT", "INDIRECT"}, target="VERTEX_COLORS")


def loop_colours(obj):
    attribute = obj.data.color_attributes["Col"]
    values = np.zeros(len(attribute.data) * 4)
    attribute.data.foreach_get("color", values)
    return values.reshape(-1, 4)


def set_loop_colours(obj, colours):
    obj.data.color_attributes["Col"].data.foreach_set("color", colours.reshape(-1))


def main():
    clear_blender()
    scene = setup_scene()

    textures = {
        "wall": wall_texture(),
        "boards": boards_texture(),
        "plastic": plastic_texture(),
    }

    sheet = build_sheet()
    surfaces = build_walls() + [build_floor(), sheet, build_tape(sheet), build_plinth(), build_light()]
    print("triangles:", {s.name: s.triangle_count() for s in surfaces},
          "total", sum(s.triangle_count() for s in surfaces))

    surfaces_by_name = {surface.name: surface for surface in surfaces}
    objects = {}
    for surface in surfaces:
        obj = make_object(surface)
        emission = 4.0 if surface.name == "light" else 0.0
        obj.data.materials.append(bake_material(surface.name, surface.albedo, emission))
        objects[surface.name] = obj

    # The light at every corner of every surface, with everything there but
    # the tape: so close to the sheet, it would tint it pink all round.
    objects["tape"].hide_render = True
    bake([obj for name, obj in objects.items() if name != "tape"])
    light_with_sheet = {name: loop_colours(obj) for name, obj in objects.items() if name != "tape"}
    objects["tape"].hide_render = False
    bake([objects["tape"]])
    light_with_sheet["tape"] = loop_colours(objects["tape"])

    # The feet of the walls and the plinth stand under the sheet, where no
    # light reaches; but those corners' colours run up the faces above the
    # sheet. So for them, the light as if the sheet weren't there: the
    # corner's own shadow, without the sheet's.
    sheet_objects = [objects["sheet"], objects["tape"]]
    for obj in sheet_objects:
        obj.hide_render = True
    standing = [obj for obj in objects.values() if obj not in sheet_objects]
    bake(standing)
    light_without_sheet = {obj.name: loop_colours(obj) for obj in standing}
    for obj in sheet_objects:
        obj.hide_render = False

    from mathutils.bvhtree import BVHTree
    sheet_surface = BVHTree.FromPolygons(sheet.vertices, sheet.faces)

    def covered(point):
        hit, _, _, _ = sheet_surface.ray_cast((point[0], point[1], 1.0), (0.0, 0.0, -1.0))
        return hit is not None and hit.z > point[2]

    for surface in surfaces:
        if surface.name not in light_without_sheet:
            continue
        obj = objects[surface.name]
        for loop in obj.data.loops:
            if covered(surface.vertices[loop.vertex_index]):
                light_with_sheet[surface.name][loop.index] = light_without_sheet[surface.name][loop.index]

    # The bake is the light falling on each corner. Each surface's colour is
    # its TARGET, made lighter or darker as its light is more or less than
    # its typical light (the median), and lifted where a texture will darken
    # it again.
    def luminance(light):
        return light[:, :3] @ np.array([0.2126, 0.7152, 0.0722])

    walls = objects["walls"]
    back_wall_loops = [loop.index for loop in walls.data.loops
                       if surfaces_by_name["walls"].vertices[loop.vertex_index][1] == BACK_WALL_Y]
    typical = {name: float(np.median(luminance(light))) for name, light in light_with_sheet.items()}
    typical["walls"] = typical["side_walls"] = float(np.median(luminance(light_with_sheet["walls"][back_wall_loops])))

    for surface in surfaces:
        obj = objects[surface.name]
        light = light_with_sheet[surface.name]
        colours = np.ones_like(light)
        if surface.name == "light":
            colours[:, :3] = 1.0
        else:
            texture_mean = textures[surface.texture][1] if surface.texture else 1.0
            relative = light[:, :3] / typical[surface.name]
            colours[:, :3] = np.clip(relative * np.array(TARGETS[surface.name]) / texture_mean, 0.0, 1.0)
        set_loop_colours(obj, colours)

        obj.data.materials.clear()
        image = textures[surface.texture][0] if surface.texture else None
        obj.data.materials.append(export_material(surface.texture or "plain", image))

    # One mesh for each material: fewer draws on the N64.
    by_material = {}
    for surface in surfaces:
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
        image = textures[name][0] if name in textures else None
        group[0].data.materials.append(export_material(name, image))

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
