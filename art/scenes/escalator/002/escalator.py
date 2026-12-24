"""The escalator, close up, for the title screen: Alex's Vine of 2015-05-05
(eZ6ZtaHUe95), looking down through its glass at the moving steps, as an N64
game of 1998 would have had it.

    cd art && uv run --group render scenes/escalator/002/escalator.py

writes scene.glb beside it (REQUIREMENTS.md), and its textures in
build/scenes/escalator-002/ to look at. PREVIEW=1 instead renders the
camera's view, flat, to build/scenes/escalator-002/preview.png, to frame it.

What this one tries: glass over most of the picture, two panes deep (the
cost of blending is in how many pixels it covers), with light caught on it
as streaks (each vertex its own alpha); and fine grooves on steps that move,
close to the camera, where a texture that's too fine would shimmer.

In metres. The escalator rises toward +X at 30 degrees, its steps' line
(their noses) through the origin; Y across it, toward the far side; Z up.
The camera is outside its near balustrade, over the wide deck, looking
down through the glass."""

import math
import os
from pathlib import Path

import bpy
import numpy as np
from PIL import Image

ART = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent / "scene.glb"
BUILD = ART / "build" / "scenes" / "escalator-002"
BUILD.mkdir(parents=True, exist_ok=True)

np.random.seed(2015_05_05)

# ---------------------------------------------------------------------------
# Where things are

SLOPE = math.radians(30)
SLOPE_T = math.tan(SLOPE)


def nose(x):
    """The height of the steps' line at x."""
    return x * SLOPE_T


# The camera: off the near side, as from the next escalator, a little over
# the near handrail's height, looking down through the near glass at the
# steps; over the near handrail, through the far glass, the hall below. The
# Vine's phone saw about 37 degrees, up and across.
CAMERA = (-0.5, -1.2, 1.1)          # 1.1 m over the steps' line where it looks
TURN = math.radians(15)             # from straight across, up the escalator
DOWN = math.radians(31)
LOOK_AT = (CAMERA[0] + math.sin(TURN), CAMERA[1] + math.cos(TURN), CAMERA[2] - math.tan(DOWN))
FOCUS = (0.8, 0.0, nose(0.8))
FOV_DEGREES = 37

X_RANGE = (-4.0, 4.4)               # the escalator, here: beyond the picture both ways
STEP_WIDTH = 1.0
DECK = 0.12                         # the deck, above the steps' line
GLASS_Y = 0.62
GLASS_TOP = 0.95                    # above the steps' line
FAR_OUT = 0.74                      # the far side's cladding
NEAR_OUT = -1.05                    # the near side's deck, wide (between this and the next escalator)
TRUSS = 1.0                         # the escalator's depth under its steps' line
CLAMP = 0.035                       # the dark strip at the glass's foot

TREAD = 0.40
RISER = TREAD * SLOPE_T
PITCH = TREAD / math.cos(SLOPE)     # one step, along the slope
STEP_SECONDS = 0.9

FLOOR_Z = -2.2                      # the floor below
WALL = ((-8.0, 5.0), (14.0, 16.0))  # the brick wall, across the hall, nearer on the left
PILLARS = ((1.3, 2.0, 0.45), (2.9, 2.7, 0.45))     # black pillars: where, and how wide
CHAIR = (2.2, 5.8)
PALLETS = (5.4, 9.9)

# ---------------------------------------------------------------------------
# Colours (linear)


def srgb(hex_colour):
    out = []
    for i in (0, 2, 4):
        s = int(hex_colour[i:i + 2], 16) / 255
        out.append(s / 12.92 if s <= 0.04045 else ((s + 0.055) / 1.055) ** 2.4)
    return tuple(out)


COLOURS = {
    "steps": srgb("b4b8be"),
    "silver": srgb("b8bcc4"),
    "skirt": srgb("9ca0a8"),
    "clamp": srgb("1c1c20"),
    "rail_top": srgb("d8dce0"),          # the Vine's handrails catch the light: pale, a dark seam under
    "rail_side": srgb("6a6e76"),
    "floor": srgb("aca8a0"),
    "brick": srgb("ffffff"),            # its texture has the colour
    "pillar": srgb("1a1a1e"),
    "chair": srgb("eceae6"),
    "pallets": srgb("b08a5c"),
    "glass": srgb("dfe8ec"),
}
GLASS_ALPHA = 0.14                  # where nothing catches the light
STREAK_ALPHA = 0.55                 # where it does: white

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


CLEAT_REPEAT = 0.22                 # metres across the step for the texture's 32 texels


def cleats_texture():
    """The steps' cleats: grooves four texels apart (two light, two dark),
    eight to the repeat, one every 27 mm: three times a real step's, as fine
    as 240 lines show at this distance without beating into moire (at two
    texels apart they did, at 1.5 to 3 m). Along the treads they run with
    the travel; up the risers, up."""
    t = np.zeros((32, 32))
    for u in range(32):
        t[:, u] = 228 if u % 4 < 2 else 150
    return save_texture("cleats", t)


BRICK_REPEAT = 0.8                  # metres, across and up


def brick_texture():
    """Old brick, warm, the mortar pale: courses of four texels (three of
    brick, one of mortar), the bricks eight texels long, every other course
    shifted by half."""
    rng = np.random.default_rng(5)
    mortar = np.array([168, 150, 132], dtype=float)
    t = np.zeros((32, 32, 3))
    for row in range(8):
        shift = 4 if row % 2 else 0
        for b in range(5):
            colour = np.array([128, 78, 58]) * rng.uniform(0.75, 1.15) + rng.uniform(-10, 10, 3)
            x0 = b * 8 - shift
            for x in range(x0, x0 + 8):
                t[row * 4:row * 4 + 3, x % 32] = colour
        t[row * 4 + 3, :] = mortar
    for b in range(5):
        for row in range(8):
            shift = 4 if row % 2 else 0
            t[row * 4:row * 4 + 3, (b * 8 - shift) % 32] = mortar
    t *= 1 + 0.12 * (rng.random((32, 32, 1)) - 0.5)
    return save_texture("brick", t)


FLOOR_REPEAT = 2.0


def floor_texture():
    """Polished concrete: pale, faintly mottled."""
    t = 222 + 18 * (smooth_noise(32, 32, 4) - 0.5) + 6 * (np.random.rand(32, 32) - 0.5)
    return save_texture("floor", t)


# ---------------------------------------------------------------------------
# Surfaces


class Surface:
    def __init__(self, name, texture=None, glass=False, steps=False):
        self.name = name
        self.texture = texture
        self.glass = glass
        self.steps = steps
        self.vertices, self.uvs, self.colours, self.alphas, self.faces = [], [], [], [], []

    def add(self, vertices, uvs, triangles, facing=None, colour=(1, 1, 1), alphas=None):
        first = len(self.vertices)
        self.vertices += [tuple(map(float, v)) for v in vertices]
        self.uvs += [tuple(map(float, uv)) for uv in uvs]
        self.colours += [tuple(colour)] * len(vertices) if not callable(colour) else [colour(v) for v in vertices]
        self.alphas += list(alphas) if alphas is not None else [1.0] * len(vertices)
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

    def grid(self, corner, along, up, nu, nv, facing, colour=(1, 1, 1), uv_scale=None, alpha=None):
        """A panel of nu by nv quads from corner, spanning the vectors along
        and up; uv in metres over uv_scale, if given; alpha(s, t) per vertex,
        s and t from 0 to 1."""
        corner, along, up = (np.array(v, float) for v in (corner, along, up))
        vertices, uvs, alphas = [], [], []
        for j in range(nv + 1):
            for i in range(nu + 1):
                s, t = i / nu, j / nv
                vertices.append(corner + along * s + up * t)
                if uv_scale:
                    uvs.append((s * np.linalg.norm(along) / uv_scale, t * np.linalg.norm(up) / uv_scale))
                else:
                    uvs.append((0, 0))
                alphas.append(alpha(s, t) if alpha else 1.0)
        faces = []
        for j in range(nv):
            for i in range(nu):
                a = j * (nu + 1) + i
                faces += [[a, a + 1, a + nu + 2], [a, a + nu + 2, a + nu + 1]]
        self.add(vertices, uvs, faces, facing, colour, alphas)

    def triangle_count(self):
        return len(self.faces)


def along_slope(x0, x1, y, dz):
    """A line of points up the slope at y, dz above the steps' line."""
    return [(x0, y, nose(x0) + dz), (x1, y, nose(x1) + dz)]


# ---------------------------------------------------------------------------
# The escalator


def build_escalator(s):
    x0, x1 = X_RANGE
    half = STEP_WIDTH / 2
    # The near deck: wide, silver, out to the next escalator; the dark clamp
    # at the glass's foot.
    for y_in, y_out, name in ((-half, -GLASS_Y + CLAMP, "silver"), (-GLASS_Y + CLAMP, -GLASS_Y - CLAMP, "clamp"),
                              (-GLASS_Y - CLAMP, NEAR_OUT, "silver")):
        a, b = along_slope(x0, x1, y_in, DECK)
        c, d = along_slope(x0, x1, y_out, DECK)
        s[name].quad(a, b, d, c, facing=(0, 0, 1), colour=COLOURS[name])
    # its edge, down toward the next escalator (it's there, below the picture)
    a, b = along_slope(x0, x1, NEAR_OUT, DECK)
    c, d = along_slope(x0, x1, NEAR_OUT, DECK - 0.3)
    s["silver"].quad(a, b, d, c, facing=(0, -1, 0), colour=COLOURS["silver"])
    # The far side: the skirt, facing in, from under the steps up to the
    # deck; the deck with its clamp; the cladding, outside, down to the truss.
    a, b = along_slope(x0, x1, half, -0.3)
    c, d = along_slope(x0, x1, half, DECK)
    s["skirt"].quad(a, b, d, c, facing=(0, -1, 0), colour=COLOURS["skirt"])
    for y_in, y_out, name in ((half, GLASS_Y - CLAMP, "silver"), (GLASS_Y - CLAMP, GLASS_Y + CLAMP, "clamp"),
                              (GLASS_Y + CLAMP, FAR_OUT, "silver")):
        a, b = along_slope(x0, x1, y_in, DECK)
        c, d = along_slope(x0, x1, y_out, DECK)
        s[name].quad(a, b, d, c, facing=(0, 0, 1), colour=COLOURS[name])
    a, b = along_slope(x0, x1, FAR_OUT, DECK)
    c, d = along_slope(x0, x1, FAR_OUT, -TRUSS)
    s["silver"].quad(a, b, d, c, facing=(0, 1, 0), colour=COLOURS["silver"])
    # the underside, which the far side's view down can catch
    a, b = along_slope(x0, x1, NEAR_OUT, -TRUSS)
    c, d = along_slope(x0, x1, FAR_OUT, -TRUSS)
    s["silver"].quad(a, b, d, c, facing=(0, 0, -1), colour=COLOURS["skirt"])


def build_steps(s):
    """Treads and risers, a sawtooth up the slope, past the picture both
    ways; they slide up by one step and start again."""
    half = STEP_WIDTH / 2
    x = X_RANGE[0]
    while x < X_RANGE[1]:
        z = nose(x)
        front = x + TREAD
        # the tread, level, its cleats along the travel (u across, v along)
        s["steps"].quad((x, -half, z), (x, half, z), (front, half, z), (front, -half, z),
                        ((-half / CLEAT_REPEAT, x / CLEAT_REPEAT), (half / CLEAT_REPEAT, x / CLEAT_REPEAT),
                         (half / CLEAT_REPEAT, front / CLEAT_REPEAT), (-half / CLEAT_REPEAT, front / CLEAT_REPEAT)),
                        facing=(0, 0, 1), colour=COLOURS["steps"])
        # the riser, up to the next tread, its cleats upright
        s["steps"].quad((front, -half, z), (front, half, z), (front, half, z + RISER), (front, -half, z + RISER),
                        ((-half / CLEAT_REPEAT, 0), (half / CLEAT_REPEAT, 0),
                         (half / CLEAT_REPEAT, RISER / CLEAT_REPEAT), (-half / CLEAT_REPEAT, RISER / CLEAT_REPEAT)),
                        facing=(-1, 0, 0), colour=COLOURS["steps"])
        x = front


def streaks(offset, width):
    """Light caught on the glass: wedges of white, upright, leaning a little
    left, as the Vine's reflections are; a vertex in a band is lit, and the
    big triangles between the rows fade it into wedges."""
    length = X_RANGE[1] - X_RANGE[0]
    def alpha(s, t):
        u = (s * length / math.cos(SLOPE) + t * 0.5 + offset) % 1.7
        return STREAK_ALPHA if u < width else GLASS_ALPHA
    return alpha


def build_balustrades(s):
    x0, x1 = X_RANGE
    for side, name, offset, width in ((1, "glass_far", 0.7, 0.35), (-1, "glass_near", 0.0, 0.5)):
        y = side * GLASS_Y
        corner = (x0, y, nose(x0) + DECK)
        along = (x1 - x0, 0.0, nose(x1) - nose(x0))
        up = (0.0, 0.0, GLASS_TOP - DECK)
        s[name].grid(corner, along, up, 24, 2, facing=(0, -1, 0), colour=COLOURS["glass"],
                     alpha=streaks(offset, width))
        # the handrail: a rounded band on top, its top catching the light,
        # its sides dark (a box, its corners bevelled)
        top = GLASS_TOP + 0.04
        profile = [(-0.03, -0.02, "rail_side"), (-0.03, 0.0, "rail_side"), (-0.015, 0.015, "rail_top"),
                   (0.015, 0.015, "rail_top"), (0.03, 0.0, "rail_side"), (0.03, -0.02, "rail_side")]
        for (dy0, dz0, c0), (dy1, dz1, _) in zip(profile, profile[1:]):
            a, b = along_slope(x0, x1, y + dy0, top + dz0)
            c, d = along_slope(x0, x1, y + dy1, top + dz1)
            outward = np.array((0.0, dy0 + dy1, dz0 + dz1 + 0.02))
            s["rail"].quad(a, b, d, c, facing=tuple(outward),
                           colour=COLOURS["rail_top"] if c0 == "rail_top" else COLOURS["rail_side"])
        # the rail's foot, down to the glass
        for dy in (-0.03, 0.03):
            a, b = along_slope(x0, x1, y + dy, top - 0.02)
            c, d = along_slope(x0, x1, y + dy, GLASS_TOP - 0.02)
            s["rail"].quad(a, b, d, c, facing=(0, dy, 0), colour=COLOURS["rail_side"])


# ---------------------------------------------------------------------------
# The hall below


def box(surface, centre, size, colour, uv_scale=None, skip_bottom=True):
    cx, cy, cz = centre
    sx, sy, sz = (v / 2 for v in size)
    corners = [(cx + dx * sx, cy + dy * sy, cz + dz * sz) for dz in (-1, 1) for dy in (-1, 1) for dx in (-1, 1)]
    quads = [[0, 1, 3, 2], [4, 5, 7, 6], [0, 1, 5, 4], [2, 3, 7, 6], [0, 2, 6, 4], [1, 3, 7, 5]]
    if skip_bottom:
        quads = quads[1:]
    for q in quads:
        p = [corners[k] for k in q]
        centre_q = np.mean(p, axis=0)
        surface.quad(*p, facing=tuple(centre_q - np.array(centre)), colour=colour)


def build_hall(s):
    # The floor, gridded so the light falls in patches on it.
    s["floor"].grid((-10.0, -3.0, FLOOR_Z), (26.0, 0.0, 0.0), (0.0, 21.0, 0.0), 13, 10, facing=(0, 0, 1),
                    colour=COLOURS["floor"], uv_scale=FLOOR_REPEAT)
    # The brick wall across it.
    (wx0, wy0), (wx1, wy1) = WALL
    s["brick"].grid((wx0, wy0, FLOOR_Z), (wx1 - wx0, wy1 - wy0, 0.0), (0.0, 0.0, 10.0), 6, 3, facing=(0.45, -0.9, 0),
                    colour=COLOURS["brick"], uv_scale=BRICK_REPEAT)
    for pillar in PILLARS:
        build_pillar(s, pillar)
    build_chair_and_pallets(s)


def build_pillar(s, pillar):
    """A pillar, black and glossy: a pale line of light down its corner
    toward the camera."""
    px, py, w = pillar
    h = w / 2
    corners = [(px - h, py - h), (px + h, py - h), (px + h, py + h), (px - h, py + h)]
    for (ax, ay), (bx, by) in zip(corners, corners[1:] + corners[:1]):
        mx, my = (ax + bx) / 2, (ay + by) / 2
        normal = (mx - px, my - py, 0)
        for (cx0, cy0), (cx1, cy1), shine in (((ax, ay), (mx, my), 0), ((mx, my), (bx, by), 1)):
            def colour(v, shine=shine):
                near_corner = abs(v[0] - (px - h)) < 1e-6 and abs(v[1] - (py - h)) < 1e-6
                return tuple(np.array(COLOURS["pillar"]) * (6.0 if near_corner else 1.0))
            s["pillar"].add([(cx0, cy0, FLOOR_Z), (cx1, cy1, FLOOR_Z), (cx1, cy1, 8.0), (cx0, cy0, 8.0)],
                            [(0, 0)] * 4, [[0, 1, 2], [0, 2, 3]], facing=normal, colour=colour)


def build_chair_and_pallets(s):
    # The white tub chair: a shell, its back higher, a seat inside.
    cx, cy = CHAIR
    sides = 10
    outer, inner = 0.38, 0.32

    def rim(a):
        back = 0.5 + 0.5 * math.cos(a - math.radians(65))   # 1 at its back (away from the camera)
        return FLOOR_Z + 0.45 + 0.3 * back

    ring = [2 * math.pi * k / sides for k in range(sides)]
    for k in range(sides):
        a0, a1 = ring[k], ring[(k + 1) % sides]
        o0 = (cx + outer * math.cos(a0), cy + outer * math.sin(a0))
        o1 = (cx + outer * math.cos(a1), cy + outer * math.sin(a1))
        i0 = (cx + inner * math.cos(a0), cy + inner * math.sin(a0))
        i1 = (cx + inner * math.cos(a1), cy + inner * math.sin(a1))
        out_dir = (math.cos((a0 + a1) / 2), math.sin((a0 + a1) / 2), 0)
        s["chair"].quad((*o0, FLOOR_Z), (*o1, FLOOR_Z), (*o1, rim(a1)), (*o0, rim(a0)), facing=out_dir,
                        colour=COLOURS["chair"])
        s["chair"].quad((*o0, rim(a0)), (*o1, rim(a1)), (*i1, rim(a1)), (*i0, rim(a0)), facing=(0, 0, 1),
                        colour=COLOURS["chair"])
        seat = FLOOR_Z + 0.42
        s["chair"].quad((*i0, seat), (*i1, seat), (*i1, rim(a1)), (*i0, rim(a0)),
                        facing=(-out_dir[0], -out_dir[1], 0), colour=COLOURS["chair"])
        s["chair"].add([(cx, cy, seat), (*i0, seat), (*i1, seat)], [(0, 0)] * 3, [[0, 1, 2]], facing=(0, 0, 1),
                       colour=COLOURS["chair"])
    # The pallets: three, stacked, each a little turned off the last.
    px, py = PALLETS
    for k, (dx, dy) in enumerate(((0.0, 0.0), (0.12, -0.08), (-0.06, 0.1))):
        box(s["pallets"], (px + dx, py + dy, FLOOR_Z + 0.075 + 0.15 * k), (1.2, 0.8, 0.15), COLOURS["pallets"])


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
    bsdf.inputs["Roughness"].default_value = 0.8
    material.diffuse_color = (*albedo, 1.0)
    return material


IMAGES = {}


def export_material(name, image_path, glass=False):
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    nodes = material.node_tree.nodes
    bsdf = nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (1.0, 1.0, 1.0, 1.0)
    if glass:
        # glass: the material's alpha under 1 marks it; each vertex's own
        # alpha is how much it shows
        bsdf.inputs["Alpha"].default_value = 0.999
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
    from mathutils import Vector
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 256

    world = bpy.data.worlds.new("world")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.85, 0.86, 0.88, 1.0)
    world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.6
    scene.world = world
    # Daylight from high windows behind the camera's left: sun on the
    # floor below in patches, on the steps.
    sun_data = bpy.data.lights.new("sun", type="SUN")
    sun_data.energy = 3.0
    sun_data.angle = math.radians(4)
    sun = bpy.data.objects.new("sun", sun_data)
    sun.rotation_euler = Vector((0.45, 0.55, -0.7)).to_track_quat("-Z", "Y").to_euler()
    scene.collection.objects.link(sun)
    # The window's frame: bars across the sun, so it falls in patches.
    for k in range(4):
        data = bpy.data.meshes.new(f"bar_{k}")
        z = 7.0
        y = -6.0 + k * 1.6
        data.from_pydata([(-12, y, z), (12, y, z), (12, y + 0.5, z), (-12, y + 0.5, z)], [], [[0, 1, 2, 3]])
        bar = bpy.data.objects.new(f"bar_{k}", data)
        scene.collection.objects.link(bar)
        bar.visible_camera = False

    camera_data = bpy.data.cameras.new("camera")
    camera_data.sensor_fit = "VERTICAL"
    camera_data.angle_y = math.radians(FOV_DEGREES)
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

    # The steps' slide: up the slope (the empty's X), one step at a time.
    steps = bpy.data.objects.new("steps", None)
    steps.location = (0.0, 0.0, 0.0)
    steps.rotation_euler = (0.0, -SLOPE, 0.0)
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


def preview(scene, objects):
    """The camera's view, flat colours, to frame it before the bake."""
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.display.shading.light = "FLAT"
    scene.display.shading.color_type = "MATERIAL"
    scene.render.resolution_x, scene.render.resolution_y = 640, 480
    scene.render.filepath = str(BUILD / "preview.png")
    for name in ("glass_far", "glass_near"):
        objects[name].hide_render = True
    bpy.ops.render.render(write_still=True)
    print("wrote", scene.render.filepath)


def main():
    scene, steps_empty = setup_scene()
    textures = {"cleats": cleats_texture(), "brick": brick_texture(), "floor": floor_texture()}
    s = {name: Surface(name, texture) for name, texture in (
        ("silver", None), ("skirt", None), ("clamp", None), ("rail", None), ("floor", "floor"),
        ("brick", "brick"), ("pillar", None), ("chair", None), ("pallets", None))}
    s["steps"] = Surface("steps", "cleats", steps=True)
    s["glass_far"] = Surface("glass_far", glass=True)
    s["glass_near"] = Surface("glass_near", glass=True)
    build_escalator(s)
    build_steps(s)
    build_balustrades(s)
    build_hall(s)
    print("triangles:", {n: x.triangle_count() for n, x in s.items()},
          "total", sum(x.triangle_count() for x in s.values()))

    albedo = {"silver": COLOURS["silver"], "skirt": COLOURS["skirt"], "clamp": COLOURS["clamp"],
              "rail": COLOURS["rail_side"], "floor": COLOURS["floor"], "brick": srgb("8a5a46"),
              "pillar": COLOURS["pillar"], "chair": COLOURS["chair"], "pallets": COLOURS["pallets"],
              "steps": COLOURS["steps"], "glass_far": COLOURS["glass"], "glass_near": COLOURS["glass"]}
    objects = {}
    for name, surface in s.items():
        obj = make_object(surface)
        obj.data.materials.append(bake_material(name, albedo[name]))
        objects[name] = obj
    if os.environ.get("PREVIEW"):
        preview(scene, objects)
        return
    # The glass lets the light through; it's in no shadow.
    for name in ("glass_far", "glass_near"):
        for attr in ("visible_shadow", "visible_diffuse", "visible_glossy", "visible_transmission"):
            setattr(objects[name], attr, False)

    lit = [objects[n] for n in s if not s[n].glass]
    bpy.ops.object.select_all(action="DESELECT")
    for obj in lit:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = lit[0]
    bpy.ops.object.bake(type="DIFFUSE", pass_filter={"DIRECT", "INDIRECT"}, target="VERTEX_COLORS")

    # Each corner: its colour, lighter or darker as its light is more or
    # less than the steps' typical light, over its texture's mean. The glass:
    # its colour as given, its alpha per vertex.
    typical = float(np.percentile(luminance(loop_colours(objects["floor"])), 90))
    for name, surface in s.items():
        obj = objects[name]
        colours = np.ones((len(obj.data.loops), 4))
        own = np.array([surface.colours[loop.vertex_index] for loop in obj.data.loops])
        if surface.steps:
            # The steps move, so what light they carry moves with them:
            # none of the room's (its shadows, the sun's patches), only their
            # own shape's, the same on every step: treads lit, risers less.
            normals = np.array([obj.data.polygons[p].normal for p in range(len(obj.data.polygons))])
            shade = np.ones(len(obj.data.loops))
            for polygon in obj.data.polygons:
                for li in polygon.loop_indices:
                    shade[li] = 1.0 if polygon.normal.z > 0.5 else 0.8
            mean = textures[surface.texture][1]
            colours[:, :3] = np.clip(own * shade[:, None] * 0.95 / mean, 0.0, 1.0)
        elif surface.glass:
            alpha = np.array([surface.alphas[loop.vertex_index] for loop in obj.data.loops])
            lit = (alpha > GLASS_ALPHA)[:, None]
            colours[:, :3] = np.where(lit, 1.0, own * 0.85)
            colours[:, 3] = alpha
        else:
            light = loop_colours(obj)[:, :3]
            mean = textures[surface.texture][1] if surface.texture else 1.0
            colours[:, :3] = np.clip(light / typical * own * 0.8 / mean, 0.0, 1.0)
        set_loop_colours(obj, colours)
        obj.data.materials.clear()
        path = textures[surface.texture][0] if surface.texture else None
        obj.data.materials.append(export_material(name, path, glass=surface.glass))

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

    for k in range(4):
        bpy.data.objects.remove(bpy.data.objects[f"bar_{k}"])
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
