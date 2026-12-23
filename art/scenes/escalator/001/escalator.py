"""Alex's escalator, for the title screen: his Vine of 2013-11-16, seen from
the side, its steps moving down to the landing; glass balustrades, black
handrails, light along the foot of the glass, a deep blue wall behind.

    cd art && uv run --group render scenes/escalator/001/escalator.py

writes scene.glb beside it (REQUIREMENTS.md), and its textures in
build/scenes/escalator-001/ to look at.

The first scene with glass (see-through, blended: a material whose base
colour's alpha is under 1) and with something that slides: the steps are
under an empty named steps, along the slope, which slides them down by one
step and starts again, so they move without a seam.

Blender's axes: X to the right (the escalator comes down toward +X), Y away
from the camera, Z up. The landing's floor is at z = 0; the escalator's
centre line is at y = 0."""

import math
import random
from pathlib import Path

import bpy
import numpy as np
from PIL import Image

ART = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent / "scene.glb"
BUILD = ART / "build" / "scenes" / "escalator-001"
BUILD.mkdir(parents=True, exist_ok=True)

random.seed(2013_11_16)
np.random.seed(2013_11_16)

# ---------------------------------------------------------------------------
# Where things are, in metres

CAMERA = (1.3, -6.6, 1.0)
LOOK_AT = (-0.4, 0.6, 1.25)
FOCUS = (-0.5, 0.0, 1.2)

SLOPE = math.radians(30)
CURVE = 1.0                     # the curve from the slope to the landing, along x
TOP_X = -10.0                   # where the escalator runs off, up and to the left
END_X = 2.4                     # the landing's end
STEP_WIDTH = 1.0                # between the skirts
BASE_OUT = 0.72                 # the balustrade's base, out to its cladding
DECK = 0.12                     # the deck, above the steps' line
GLASS_Y = 0.62
GLASS_TOP = 0.95                # above the steps' line
NEWEL = 0.42                    # the handrail's turn at the landing, its radius
NEWEL_X = 1.9
TRUSS = 1.0                     # the escalator's depth, under the steps' line
LIGHT_STRIP = 0.05

TREAD = 0.40                    # the steps, across the floor
RISER = TREAD * math.tan(SLOPE)
PITCH = TREAD / math.cos(SLOPE)     # one step, along the slope
STEP_SECONDS = 0.9              # half a metre a second

WALL_Y = 2.6
ROOM_X = (-12.0, 7.0)
CEILING = 4.6


def profile(x):
    """The height of the steps' line (their noses) at x: the slope, a curve,
    the level landing."""
    t = math.tan(SLOPE)
    if x >= 0.0:
        return 0.0
    if x <= -CURVE:
        return t * (-x - CURVE / 2)
    return t * x * x / (2 * CURVE)


PIT_X = -(TRUSS / math.tan(SLOPE) + CURVE / 2)      # where the escalator's underside meets the floor


def samples():
    """Where along x the escalator's long surfaces have vertices: the same
    for all of them, so they meet without T-junctions."""
    xs = list(np.arange(TOP_X, -CURVE, 1.2)) + list(np.linspace(-CURVE, 0.0, 6)) + [PIT_X] + \
        list(np.linspace(0.0, END_X, 5))
    return sorted(set(round(float(x), 4) for x in xs))


# ---------------------------------------------------------------------------
# Colours (linear)


def srgb(hex_colour):
    out = []
    for i in (0, 2, 4):
        s = int(hex_colour[i:i + 2], 16) / 255
        out.append(s / 12.92 if s <= 0.04045 else ((s + 0.055) / 1.055) ** 2.4)
    return tuple(out)


COLOURS = {
    "wall": srgb("1e2fa4"),
    "ceiling": srgb("3a3a42"),
    "floor": srgb("d0ccc4"),
    "silver": srgb("b8bcc6"),
    "underside": srgb("9aa0aa"),
    "deck": srgb("a8acb6"),
    "light": (1.0, 1.0, 1.0),
    "steps": srgb("9a9ea8"),
    "rail": srgb("16161a"),
    "glass": srgb("c8ecff"),
}
GLASS_ALPHA = 0.22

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


WALL_PANEL = 1.6                # metres: one panel to the repeat, across and up


def wall_texture():
    """Glossy panels: a dark seam two texels wide at the edge, and long soft
    vertical streaks of reflected light."""
    t = 200 + 40 * smooth_noise(32, 32, 2, 6) + 30 * np.clip(np.sin(np.linspace(0, 6 * math.pi, 32)), 0, 1)[None, :]
    t[:, :2] = 120
    return save_texture("wall", t)


def steps_texture():
    """The steps' cleats: grooves along their travel, two texels to each,
    and a yellow-ish band at the nose (lighter here; the colour's grey)."""
    t = np.zeros((32, 32))
    for x in range(32):
        t[:, x] = 235 if x % 4 < 2 else 150
    t[:3, :] = 250
    return save_texture("steps", t)


def floor_texture():
    """Pale stone tiles, a metre across, faint joints."""
    t = 236 + 10 * (smooth_noise(32, 32, 4) - 0.5) + 4 * (np.random.rand(32, 32) - 0.5)
    t[:, 0] = t[0, :] = 196
    return save_texture("floor", t)


# ---------------------------------------------------------------------------
# Surfaces


class Surface:
    def __init__(self, name, texture=None, glass=False, steps=False):
        self.name = name
        self.texture = texture
        self.glass = glass
        self.steps = steps          # on the sliding steps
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

    def strip(self, bottom, top, facing, colour, uv=None):
        """Quads between two lines of points, pairwise."""
        for i in range(len(bottom) - 1):
            uvs = uv[i] if uv else ((0, 0), (1, 0), (1, 1), (0, 1))
            self.quad(bottom[i], bottom[i + 1], top[i + 1], top[i], uvs, facing, colour)

    def triangle_count(self):
        return len(self.faces)


def triangulate(points, loops):
    from mathutils import Vector
    from mathutils.geometry import delaunay_2d_cdt
    edges = []
    for loop in loops:
        edges += [(a, b) for a, b in zip(loop, loop[1:] + loop[:1])]
    out, _, triangles, _, _, _ = delaunay_2d_cdt([Vector(p) for p in points], edges, [], 0, 1e-6)
    return [(p.x, p.y) for p in out], [list(t) for t in triangles]


def inside(point, polygon):
    x, y = point
    crossings = 0
    for (x0, y0), (x1, y1) in zip(polygon, polygon[1:] + polygon[:1]):
        if (y0 > y) != (y1 > y):
            if x < x0 + (y - y0) * (x1 - x0) / (y1 - y0):
                crossings += 1
    return crossings % 2 == 1


# ---------------------------------------------------------------------------
# The escalator


# The near side is open between the cladding and the deck, as in the Vine:
# the steps show there, side on. The cladding comes up to here, under the
# steps' line; the deck is a thin ledge.
OPEN_BELOW = 0.32
FASCIA = 0.07


def build_escalator(s):
    xs = samples()
    half = STEP_WIDTH / 2
    for side in (-1, 1):
        out = side * BASE_OUT
        skirt = side * half
        strip_in = side * (half + LIGHT_STRIP)
        top = [(x, out, profile(x) + DECK) for x in xs]
        bottom = [(x, out, max(profile(x) - TRUSS, 0.0)) for x in xs]
        if side < 0:
            # Near: the cladding up to under the steps; the deck's fascia, a
            # thin band; between them, open.
            open_low = [(x, out, max(profile(x) - OPEN_BELOW, 0.0)) for x in xs]
            s["silver"].strip(bottom, open_low, (0, side, 0), COLOURS["silver"])
            fascia = [(x, out, profile(x) + DECK - FASCIA) for x in xs]
            s["deck"].strip(fascia, top, (0, side, 0), COLOURS["deck"])
            under_deck = [(x, skirt, profile(x) + DECK - FASCIA) for x in xs]
            s["deck"].strip(under_deck, fascia, (0, 0, -1), COLOURS["deck"])
            ledge = [(x, out, max(profile(x) - OPEN_BELOW, 0.0)) for x in xs]
            ledge_in = [(x, skirt, max(profile(x) - OPEN_BELOW, 0.0)) for x in xs]
            s["silver"].strip(ledge, ledge_in, (0, 0, 1), COLOURS["silver"])
        else:
            # Far: the cladding, outside, from the underside (or the floor)
            # up to the deck.
            s["silver"].strip(bottom, top, (0, side, 0), COLOURS["silver"])
        # The deck, on top: a strip of light by the steps, then metal out to
        # the edge. The glass stands on the metal.
        line = [(x, skirt, profile(x) + DECK) for x in xs]
        light = [(x, strip_in, profile(x) + DECK) for x in xs]
        s["light"].strip(line, light, (0, 0, 1), COLOURS["light"])
        s["deck"].strip(light, top, (0, 0, 1), COLOURS["deck"])
        # The skirt, inside, down from the deck past the steps' line: on the
        # far side only (the near side is open).
        if side > 0:
            skirt_low = [(x, skirt, profile(x) - OPEN_BELOW) for x in xs]
            s["deck"].strip(skirt_low, line, (0, -side, 0), COLOURS["deck"])
        # Its end, at the landing.
        s["silver"].quad((END_X, side * half, 0.0), (END_X, out, 0.0),
                         (END_X, out, DECK), (END_X, side * half, DECK), facing=(1, 0, 0), colour=COLOURS["silver"])
    # The underside, between the claddings, where it's above the floor.
    under = [x for x in xs if x <= PIT_X + 1e-6]
    near = [(x, -BASE_OUT, profile(x) - TRUSS) for x in under]
    far = [(x, BASE_OUT, profile(x) - TRUSS) for x in under]
    s["underside"].strip(near, far, (0, 0, -1), COLOURS["underside"])
    # The landing: the steps flattening into it, from the slope's foot on.
    land = [x for x in xs if x >= -CURVE - 1e-6]
    near = [(x, -half, profile(x)) for x in land]
    far = [(x, half, profile(x)) for x in land]
    uv = [((land[i] / 0.4, 0), (land[i + 1] / 0.4, 0), (land[i + 1] / 0.4, 1 / 0.4 * STEP_WIDTH * 0.25),
           (land[i] / 0.4, 1 / 0.4 * STEP_WIDTH * 0.25)) for i in range(len(land) - 1)]
    s["landing"].strip(near, far, (0, 0, 1), COLOURS["steps"], uv)
    return xs


def build_steps(s):
    """The steps on the slope: treads and risers, a sawtooth from beyond the
    top of the picture down under the landing (where they're hidden). They
    slide down by one step and start again."""
    t = math.tan(SLOPE)
    half = STEP_WIDTH / 2
    x = -CURVE + 0.9          # the lowest nose: under the landing's curve
    while x > TOP_X - 1.0:
        z = t * (-x - CURVE / 2)
        back = x - TREAD
        # the tread, level, from its nose back; the riser, up to the next nose
        s["steps"].quad((x, -half, z), (x, half, z), (back, half, z), (back, -half, z),
                        ((0, 0), (1, 0), (1, 1), (0, 1)), facing=(0, 0, 1), colour=COLOURS["steps"])
        s["steps"].quad((back, -half, z), (back, half, z), (back, half, z + RISER), (back, -half, z + RISER),
                        ((0, 0.9), (1, 0.9), (1, 0.95), (0, 0.95)), facing=(1, 0, 0), colour=COLOURS["steps"])
        # its near side, seen through the open side: the step's profile,
        # darker, down to the chain under it
        dark = tuple(c * 0.55 for c in COLOURS["steps"])
        s["steps"].add([(x, -half, z), (back, -half, z + RISER), (back, -half, z)], [(0.5, 0.5)] * 3, [[0, 1, 2]],
                       facing=(0, -1, 0), colour=dark)
        s["steps"].quad((x, -half, z), (back, -half, z), (back, -half, z - 0.18), (x, -half, z - 0.18),
                        ((0.5, 0.5),) * 4, facing=(0, -1, 0), colour=dark)
        x = back


def glass_outline(xs):
    """The glass's shape in its plane (x, z): along the deck, round the
    handrail's turn at the landing, back along the top."""
    lower = [(x, profile(x) + DECK) for x in xs if x <= NEWEL_X]
    upper = [(x, profile(x) + GLASS_TOP) for x in xs if x <= NEWEL_X]
    centre_z = GLASS_TOP - NEWEL
    down_to_deck = math.asin((DECK - centre_z) / NEWEL)
    turn = [(NEWEL_X + NEWEL * math.cos(a), centre_z + NEWEL * math.sin(a))
            for a in np.linspace(math.pi / 2, down_to_deck, 7)]
    return lower, upper, turn


def build_balustrades(s, xs):
    """Glass on each side, its handrail along the top and round the turn."""
    for side in (-1, 1):
        y = side * GLASS_Y
        lower, upper, turn = glass_outline(xs)
        bottom = [(x, y, z) for x, z in lower]
        top = [(x, y, z) for x, z in upper]
        s["glass_far" if side > 0 else "glass_near"].strip(bottom, top, None, COLOURS["glass"])
        # the turn: a fan from the last top point, round, to the deck
        centre = (NEWEL_X, y, GLASS_TOP - NEWEL)
        ring = [(x, y, z) for x, z in turn]
        name = "glass_far" if side > 0 else "glass_near"
        for i in range(len(ring) - 1):
            s[name].add([centre, ring[i], ring[i + 1]], [(0, 0)] * 3, [[0, 1, 2]], colour=COLOURS["glass"])
        s[name].add([centre, ring[-1], bottom[-1]], [(0, 0)] * 3, [[0, 1, 2]], colour=COLOURS["glass"])
        s[name].add([centre, top[-1], ring[0]], [(0, 0)] * 3, [[0, 1, 2]], colour=COLOURS["glass"])
        s[name].add([centre, bottom[-1], top[-1]], [(0, 0)] * 3, [[0, 1, 2]], colour=COLOURS["glass"])
        # the handrail: a flat black band, along the top and round the turn,
        # its edges either side of the glass
        path = [(x, z) for x, z in upper] + turn[1:]
        for i in range(len(path) - 1):
            (x0, z0), (x1, z1) = path[i], path[i + 1]
            dx, dz = x1 - x0, z1 - z0
            n = np.array((-dz, dx)) / math.hypot(dx, dz) * 0.04      # outward, in the glass's plane
            a = (x0 + n[0], y - 0.04, z0 + n[1])
            b = (x1 + n[0], y - 0.04, z1 + n[1])
            c = (x1 + n[0], y + 0.04, z1 + n[1])
            d = (x0 + n[0], y + 0.04, z0 + n[1])
            s["rail"].quad(a, b, c, d, facing=(n[0], 0, n[1]), colour=COLOURS["rail"])
            for yy in (y - 0.04, y + 0.04):
                s["rail"].quad((x0 - n[0] * 0.2, yy, z0 - n[1] * 0.2), (x1 - n[0] * 0.2, yy, z1 - n[1] * 0.2),
                               (x1 + n[0], yy, z1 + n[1]), (x0 + n[0], yy, z0 + n[1]),
                               facing=(0, yy - y, 0), colour=COLOURS["rail"])


# ---------------------------------------------------------------------------
# The room


def build_room(s, xs):
    """The floor, with the escalator's foot cut out of it where it goes into
    the floor; the blue wall; the ceiling."""
    x0, x1 = ROOM_X
    foot_xs = [x for x in xs if x >= PIT_X - 1e-6]
    hole = [(x, -BASE_OUT) for x in foot_xs] + [(x, BASE_OUT) for x in reversed(foot_xs)]
    boundary = [(x0, -8.0), (x1, -8.0), (x1, WALL_Y), (x0, WALL_Y)]
    points, loops = [], []
    index = {}

    def add(p):
        key = (round(p[0], 4), round(p[1], 4))
        if key not in index:
            index[key] = len(points)
            points.append(key)
        return index[key]
    loops.append([add(p) for p in boundary])
    loops.append([add(p) for p in hole])
    for x in np.arange(x0 + 1.5, x1, 2.0):
        for y in np.arange(-7.0, WALL_Y, 1.6):
            p = (float(x), float(y))
            if not inside(p, hole) and min(math.hypot(p[0] - a, p[1] - b) for a, b in hole) > 0.4:
                add(p)
    xy, triangles = triangulate(points, loops)
    kept = [t for t in triangles
            if inside(tuple(np.mean([xy[k] for k in t], axis=0)), boundary)
            and not inside(tuple(np.mean([xy[k] for k in t], axis=0)), hole)]
    s["floor"].add([(x, y, 0.0) for x, y in xy], [(x, y) for x, y in xy], kept, (0, 0, 1), COLOURS["floor"])

    wall_xs = list(np.arange(x0, x1 + 1e-6, WALL_PANEL))
    zs = [0.0, 0.5, 1.5, 3.0, CEILING]
    for i in range(len(zs) - 1):
        bottom = [(x, WALL_Y, zs[i]) for x in wall_xs]
        top = [(x, WALL_Y, zs[i + 1]) for x in wall_xs]
        uv = [((wall_xs[k] / WALL_PANEL, zs[i] / WALL_PANEL), (wall_xs[k + 1] / WALL_PANEL, zs[i] / WALL_PANEL),
               (wall_xs[k + 1] / WALL_PANEL, zs[i + 1] / WALL_PANEL), (wall_xs[k] / WALL_PANEL, zs[i + 1] / WALL_PANEL))
              for k in range(len(wall_xs) - 1)]
        s["wall"].strip(bottom, top, (0, -1, 0), COLOURS["wall"], uv)
    s["ceiling"].quad((x0, -8.0, CEILING), (x1, -8.0, CEILING), (x1, WALL_Y, CEILING), (x0, WALL_Y, CEILING),
                      facing=(0, 0, -1), colour=COLOURS["ceiling"])


# ---------------------------------------------------------------------------
# Blender


def make_object(surface):
    mesh = bpy.data.meshes.new(surface.name)
    mesh.from_pydata(surface.vertices, [], surface.faces)
    mesh.update()
    uv = mesh.uv_layers.new(name="UVMap")
    for loop in mesh.loops:
        uv.data[loop.index].uv = surface.uvs[loop.vertex_index] if surface.uvs else (0, 0)
    colours = mesh.color_attributes.new(name="Col", type="FLOAT_COLOR", domain="CORNER")
    mesh.color_attributes.active_color = colours
    obj = bpy.data.objects.new(surface.name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def bake_material(name, albedo, emission=0.0, alpha=1.0):
    material = bpy.data.materials.new(name + "_bake")
    material.use_nodes = True
    bsdf = material.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (*albedo, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.8
    if emission:
        bsdf.inputs["Emission Color"].default_value = (*albedo, 1.0)
        bsdf.inputs["Emission Strength"].default_value = emission
    if alpha < 1.0:
        bsdf.inputs["Alpha"].default_value = alpha
    return material


IMAGES = {}


def export_material(name, image_path, alpha=1.0):
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    nodes = material.node_tree.nodes
    bsdf = nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (1.0, 1.0, 1.0, 1.0)
    if alpha < 1.0:
        bsdf.inputs["Alpha"].default_value = alpha
        material.surface_render_method = "BLENDED"
    if image_path is not None:
        if image_path not in IMAGES:
            IMAGES[image_path] = bpy.data.images.load(str(image_path))
            IMAGES[image_path].colorspace_settings.name = "sRGB"
        node = nodes.new("ShaderNodeTexImage")
        node.image = IMAGES[image_path]
        node.interpolation = "Linear"
        material.node_tree.links.new(node.outputs["Color"], bsdf.inputs["Base Color"])
    return material


def setup_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 256
    from mathutils import Vector

    world = bpy.data.worlds.new("world")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.6, 0.65, 0.8, 1.0)
    world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.3
    scene.world = world
    # Downlights, along the ceiling, over the escalator and before the wall.
    for x in (-6.0, -3.0, 0.0, 3.0):
        for y in (-2.5, 1.2):
            data = bpy.data.lights.new(f"down_{x}_{y}", type="AREA")
            data.size = 0.6
            data.energy = 260.0
            light = bpy.data.objects.new(data.name, data)
            light.location = (x, y, CEILING - 0.05)
            scene.collection.objects.link(light)

    camera_data = bpy.data.cameras.new("camera")
    camera_data.sensor_fit = "VERTICAL"
    camera_data.angle_y = math.radians(45)
    camera_data.clip_start = 0.2
    camera_data.clip_end = 40.0
    camera = bpy.data.objects.new("camera", camera_data)
    camera.location = CAMERA
    camera.rotation_euler = Vector(np.array(LOOK_AT) - np.array(CAMERA)).to_track_quat("-Z", "Y").to_euler()
    scene.collection.objects.link(camera)
    scene.camera = camera

    focus = bpy.data.objects.new("focus", None)
    focus.location = FOCUS
    scene.collection.objects.link(focus)

    # The steps' slide: down the slope (the empty's X), one step at a time.
    steps = bpy.data.objects.new("steps", None)
    steps.location = (-CURVE, 0.0, profile(-CURVE))
    steps.rotation_euler = (0.0, SLOPE, 0.0)
    steps["slide_metres"] = PITCH
    steps["slide_seconds"] = STEP_SECONDS
    scene.collection.objects.link(steps)
    return scene, steps


def loop_colours(obj):
    attribute = obj.data.color_attributes["Col"]
    values = np.zeros(len(attribute.data) * 4)
    attribute.data.foreach_get("color", values)
    return values.reshape(-1, 4)


def set_loop_colours(obj, colours):
    obj.data.color_attributes["Col"].data.foreach_set("color", colours.reshape(-1))


def luminance(light):
    return light[..., :3] @ np.array([0.2126, 0.7152, 0.0722])


def main():
    scene, steps_empty = setup_scene()
    textures = {"wall": wall_texture(), "steps": steps_texture(), "floor": floor_texture()}
    s = {name: Surface(name, texture) for name, texture in (
        ("wall", "wall"), ("ceiling", None), ("floor", "floor"), ("silver", None), ("underside", None),
        ("deck", None), ("light", None), ("landing", "steps"), ("rail", None))}
    s["steps"] = Surface("steps", "steps", steps=True)
    s["glass_far"] = Surface("glass_far", glass=True)
    s["glass_near"] = Surface("glass_near", glass=True)
    xs = build_escalator(s)
    build_steps(s)
    build_balustrades(s, xs)
    build_room(s, xs)
    print("triangles:", {n: x.triangle_count() for n, x in s.items()},
          "total", sum(x.triangle_count() for x in s.values()))

    albedo = {"wall": COLOURS["wall"], "ceiling": COLOURS["ceiling"], "floor": COLOURS["floor"],
              "silver": COLOURS["silver"], "underside": COLOURS["underside"], "deck": COLOURS["deck"],
              "light": COLOURS["light"], "landing": COLOURS["steps"], "rail": COLOURS["rail"],
              "steps": COLOURS["steps"], "glass_far": COLOURS["glass"], "glass_near": COLOURS["glass"]}
    objects = {}
    for name, surface in s.items():
        obj = make_object(surface)
        obj.data.materials.append(bake_material(name, albedo[name], emission=6.0 if name == "light" else 0.0))
        objects[name] = obj
    # The glass lets the light through (it's mostly clear); it's in no shadow.
    for name in ("glass_far", "glass_near"):
        for attr in ("visible_shadow", "visible_diffuse", "visible_glossy", "visible_transmission"):
            setattr(objects[name], attr, False)

    lit = [objects[n] for n in s if n != "light"]
    bpy.ops.object.select_all(action="DESELECT")
    for obj in lit:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = lit[0]
    bpy.ops.object.bake(type="DIFFUSE", pass_filter={"DIRECT", "INDIRECT"}, target="VERTEX_COLORS")

    # Each corner: its colour, lighter or darker as its light is more or
    # less than the room's typical light (the wall's middle light), divided
    # by its texture's mean. The light strips are light: white.
    typical = float(np.median(luminance(loop_colours(objects["wall"]))))
    for name, surface in s.items():
        obj = objects[name]
        n = len(obj.data.loops)
        colours = np.ones((n, 4))
        if name != "light":
            light = loop_colours(obj)[:, :3]
            own = np.array([surface.colours[loop.vertex_index] for loop in obj.data.loops])
            mean = textures[surface.texture][1] if surface.texture else 1.0
            relative = light / typical
            if surface.glass:
                relative = np.clip(relative, 0.8, 1.4)
            colours[:, :3] = np.clip(relative * own * 0.9 / mean, 0.0, 1.0)
        set_loop_colours(obj, colours)
        obj.data.materials.clear()
        path = textures[surface.texture][0] if surface.texture else None
        obj.data.materials.append(export_material(name, path, GLASS_ALPHA if surface.glass else 1.0))

    objects["steps"].parent = steps_empty
    objects["steps"].matrix_parent_inverse = steps_empty.matrix_world.inverted()

    # The far glass and the near glass in one mesh, far first: drawn in that
    # order, each blended over what's behind it.
    bpy.ops.object.select_all(action="DESELECT")
    objects["glass_far"].select_set(True)
    objects["glass_near"].select_set(True)
    bpy.context.view_layer.objects.active = objects["glass_far"]
    bpy.ops.object.join()
    objects["glass_far"].name = "glass"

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
