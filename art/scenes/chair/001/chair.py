"""The chair, for the title screen: after Nelson's photo of Alex upside down
in a little white metal chair, on a backdrop painted pink over green. A
blocky character made to his proportions in that pose (not his likeness):
back on the floor under the seat, hips on it, one leg hooked over the
backrest with its boot up high, the other out to the left; hands flat on
the floor. The high boot kicks a little. As a 1998 game would have had it.

    cd art && uv run --group render scenes/chair/001/chair.py

writes scene.glb beside it (REQUIREMENTS.md), and its textures in
build/scenes/chair-001/ to look at.

The scene for thin things: the chair's tubes are 2.4 cm across, about four
pixels where the camera sees them (hinted: thinner would shimmer and
break up as the camera drifts).

In metres. Blender's axes: X to the right, Y away from the camera, Z up.
The chair's own frame (before it's turned): x across it, y toward its
back, z up; its seat's middle above the origin."""

import math
from pathlib import Path

import bpy
import numpy as np
from PIL import Image

ART = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent / "scene.glb"
BUILD = ART / "build" / "scenes" / "chair-001"
BUILD.mkdir(parents=True, exist_ok=True)

np.random.seed(2019)

# ---------------------------------------------------------------------------
# Where things are

CHAIR_TURN = math.radians(-32)          # its front toward the camera's left
CAMERA = (0.30, -3.9, 1.55)
LOOK_AT = (-0.10, 0.0, 0.60)
FOCUS = (-0.1, 0.0, 0.5)
FOV_DEGREES = 27

SEAT_Z = 0.46
SEAT = (0.42, 0.40)                     # across, front to back
TUBE = 0.012                            # the tubes' radius: 2.4 cm across
BACK_TOP = 0.86

KICK_DEGREES = 7.0                      # the high boot, about its knee
KICK_SECONDS = 1.3

# The sweep: floor and wall in one curve
SWEEP_X = 2.6
SWEEP_NEAR = -2.2
SWEEP_BEND = 1.1                        # where the floor starts to curve up
SWEEP_RADIUS = 0.7
SWEEP_TOP = 3.0

# ---------------------------------------------------------------------------
# Colours (sRGB as written)


def srgb(hex_colour):
    out = []
    for i in (0, 2, 4):
        s = int(hex_colour[i:i + 2], 16) / 255
        out.append(s / 12.92 if s <= 0.04045 else ((s + 0.055) / 1.055) ** 2.4)
    return np.array(out)


PINK = (239, 146, 184)
GREEN = (114, 176, 120)

PLAIN = {
    "chair": srgb("ecebe6"),
    "jeans": srgb("1c1c20"),
    "boot": srgb("242022"),
    "sole": srgb("6e666a"),
    "lace": srgb("c43038"),
    "sock": srgb("2a2a3a"),
    "shirt": srgb("9cb0c8"),
    "vest": srgb("1e2030"),
    "skin": srgb("c88874"),
    "watch": srgb("8a3a2a"),
}

# ---------------------------------------------------------------------------
# The backdrop's paint


def save_texture(name, pixels):
    pixels = np.clip(np.round(pixels), 0, 255).astype(np.uint8)
    path = BUILD / f"{name}.png"
    Image.fromarray(pixels, "RGB").save(path)
    Image.fromarray(pixels, "RGB").resize((pixels.shape[1] * 8, pixels.shape[0] * 8), Image.NEAREST).save(
        BUILD / f"{name}-8x.png")
    return path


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


def paint_texture():
    """The whole sweep, once: 64 across by 32 along it (from the near edge
    of the floor, row 31, to the wall's top, row 0). Pink, with green at
    the top and the bottom in rough brush edges, and a green patch under
    the figure."""
    w, h = 64, 32
    t = np.zeros((h, w, 3))
    rough = smooth_noise(h, w, 4, 12) + 0.5 * smooth_noise(h, w, 8, 24)
    v = np.arange(h)[:, None] / (h - 1)
    green = (v < 0.16 + 0.10 * rough) | (v > 0.86 + 0.08 * (rough - 0.7))
    # under the figure: the floor's middle, a little left
    u = np.arange(w)[None, :] / (w - 1)
    patch = ((u - 0.46) / 0.10) ** 2 + ((v - 0.66) / 0.06) ** 2 < 1.0 + 0.6 * (rough - 0.7)
    green = green | patch
    t[:] = PINK
    t[green] = GREEN
    t *= 1 + 0.04 * (np.random.rand(h, w, 1) - 0.5)
    return save_texture("paint", t)


def sweep_point(x, s):
    """The sweep at x, at s metres along it from its near edge: the floor,
    then a quarter circle up, then the wall."""
    floor = SWEEP_BEND - SWEEP_NEAR
    arc = SWEEP_RADIUS * math.pi / 2
    if s <= floor:
        return (x, SWEEP_NEAR + s, 0.0)
    if s <= floor + arc:
        a = (s - floor) / SWEEP_RADIUS
        return (x, SWEEP_BEND + SWEEP_RADIUS * math.sin(a), SWEEP_RADIUS * (1 - math.cos(a)))
    return (x, SWEEP_BEND + SWEEP_RADIUS, SWEEP_RADIUS + (s - floor - arc))


def sweep_length():
    return (SWEEP_BEND - SWEEP_NEAR) + SWEEP_RADIUS * math.pi / 2 + (SWEEP_TOP - SWEEP_RADIUS)


# ---------------------------------------------------------------------------
# Shapes


class Mesh:
    def __init__(self):
        self.vertices, self.faces, self.parts, self.uvs = [], [], [], []

    def box(self, p0, p1, width, thickness, hint, part, centre=None):
        """A box along p0 to p1, width across (perpendicular to it and to
        hint), thickness the third way; its ends square to it."""
        p0, p1 = np.array(p0, float), np.array(p1, float)
        d = p1 - p0
        d /= np.linalg.norm(d)
        u = np.cross(d, hint)
        u /= np.linalg.norm(u)
        v = np.cross(u, d)
        corners = []
        for p in (p0, p1):
            for su, sv in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                corners.append(p + su * u * width / 2 + sv * v * thickness / 2)
        quads = [[0, 1, 2, 3], [4, 7, 6, 5], [0, 4, 5, 1], [1, 5, 6, 2], [2, 6, 7, 3], [3, 7, 4, 0]]
        self._add(corners, quads, part, centre if centre is not None else (p0 + p1) / 2)

    def tube(self, points, radius, part, sides=6):
        """A tube through points, its rings square to each piece."""
        points = [np.array(p, float) for p in points]
        rings = []
        for k, p in enumerate(points):
            a = points[max(k - 1, 0)]
            b = points[min(k + 1, len(points) - 1)]
            d = b - a
            d /= np.linalg.norm(d)
            hint = np.array([0, 0, 1.0]) if abs(d[2]) < 0.9 else np.array([1.0, 0, 0])
            u = np.cross(d, hint)
            u /= np.linalg.norm(u)
            v = np.cross(u, d)
            rings.append([p + radius * (math.cos(2 * math.pi * j / sides) * u + math.sin(2 * math.pi * j / sides) * v)
                          for j in range(sides)])
        first = len(self.vertices)
        for ring in rings:
            for q in ring:
                self.vertices.append(tuple(q))
                self.uvs.append((0, 0))
        for k in range(len(rings) - 1):
            for j in range(sides):
                a = first + k * sides + j
                b = first + k * sides + (j + 1) % sides
                quad = [a, b, b + sides, a + sides]
                centre = (points[k] + points[k + 1]) / 2
                self._orient(quad, centre)
                self.faces.append(quad)
                self.parts.append(part)

    def _add(self, corners, quads, part, centre):
        first = len(self.vertices)
        for c in corners:
            self.vertices.append(tuple(c))
            self.uvs.append((0, 0))
        for q in quads:
            quad = [first + k for k in q]
            self._orient(quad, centre)
            self.faces.append(quad)
            self.parts.append(part)

    def _orient(self, face, centre):
        """Wind the face so its normal points away from centre."""
        p = [np.array(self.vertices[k]) for k in face]
        n = np.cross(p[1] - p[0], p[2] - p[0])
        mid = np.mean(p, axis=0)
        if np.dot(n, mid - np.array(centre)) < 0:
            face.reverse()


def chair_to_world(x, y, z):
    c, s = math.cos(CHAIR_TURN), math.sin(CHAIR_TURN)
    return (x * c - y * s, x * s + y * c, z)


def W(p):
    return np.array(chair_to_world(*p))


def build_chair(m):
    hx, hy = SEAT[0] / 2 - TUBE, SEAT[1] / 2 - TUBE
    # the front legs, up to the seat
    for sx in (-1, 1):
        m.tube([W((sx * hx, -hy, 0.0)), W((sx * hx, -hy, SEAT_Z - 0.02))], TUBE, "chair")
    # the back legs, on up into the backrest's posts, leaning back a little
    for sx in (-1, 1):
        m.tube([W((sx * hx, hy, 0.0)), W((sx * hx, hy, SEAT_Z - 0.02)), W((sx * hx, hy + 0.05, BACK_TOP))],
               TUBE, "chair")
    # the seat: a plate, 2 cm thick
    m.box(W((0, -SEAT[1] / 2, SEAT_Z - 0.01)), W((0, SEAT[1] / 2, SEAT_Z - 0.01)), SEAT[0], 0.02,
          np.array([0, 0, 1.0]), "chair")
    # the backrest: a plate curved round the back, between the posts' tops,
    # one closed strip (so its pieces share their edges)
    pieces = 4
    half = 0.008
    rings = []
    for k in range(pieces + 1):
        a = -0.5 + k / pieces
        x, y = a * (2 * hx + 0.02), hy + 0.045 + 0.04 * (1 - (2 * a) ** 2)
        dy = -0.04 * 8 * a * (1.0 / (2 * hx + 0.02))         # the curve's slope, for its normal
        n = np.array([-dy, 1.0])
        n /= np.linalg.norm(n)
        rings.append([W((x - n[0] * half, y - n[1] * half, 0.64)), W((x + n[0] * half, y + n[1] * half, 0.64)),
                      W((x + n[0] * half, y + n[1] * half, 0.83)), W((x - n[0] * half, y - n[1] * half, 0.83))])
    first = len(m.vertices)
    for ring in rings:
        for q in ring:
            m.vertices.append(tuple(q))
            m.uvs.append((0, 0))
    for k in range(pieces):
        for j in range(4):
            a = first + 4 * k + j
            b = first + 4 * k + (j + 1) % 4
            quad = [a, b, b + 4, a + 4]
            # away from the strip's middle, there
            axis = np.mean([m.vertices[first + 4 * kk + i] for kk in (k, k + 1) for i in range(4)], axis=0)
            m._orient(quad, axis)
            m.faces.append(quad)
            m.parts.append("chair")
    for k, cap in ((0, [0, 3, 2, 1]), (pieces, [0, 1, 2, 3])):
        quad = [first + 4 * k + i for i in cap]
        m._orient(quad, W((0.0, hy + 0.06, 0.735)))
        m.faces.append(quad)
        m.parts.append("chair")


def build_figure(m, kick):
    """The character: hips on the seat, the torso down to the floor in front
    of it, arms out on the floor; one leg up over the backrest (its shin and
    boot in `kick`, which turns about the knee), the other out to the left."""
    up = np.array([0, 0, 1.0])
    # hips: on the seat, toward its front
    hip_c = (0.0, -0.02, SEAT_Z + 0.08)
    m.box(W((0.0, -0.15, SEAT_Z + 0.075)), W((0.0, 0.08, SEAT_Z + 0.075)), 0.32, 0.13, up, "jeans")
    # the torso: from the seat's front edge down and back under the seat to
    # the floor (his back on it, his head hidden under the chair)
    chest_top = (0.0, -0.15, SEAT_Z - 0.05)
    chest_bottom = (0.0, 0.10, 0.09)
    across = W((1, 0, 0)) - W((0, 0, 0))
    m.box(W(chest_top), W(chest_bottom), 0.30, 0.16, across, "shirt")
    # the vest over it, a little proud, shorter
    m.box(W((0.0, -0.13, SEAT_Z - 0.10)), W((0.0, 0.07, 0.12)), 0.315, 0.17, across, "vest")
    # arms: from the shoulders under the chair, out along the floor in
    # front of it, palms up
    for sx, reach in ((-1, (-0.62, -0.52)), (1, (0.02, -0.70))):
        shoulder = (sx * 0.17, 0.08, 0.08)
        hand_at = (reach[0], reach[1], 0.04)
        elbow = ((shoulder[0] + hand_at[0]) / 2, (shoulder[1] + hand_at[1]) / 2 - 0.02, 0.06)
        m.box(W(shoulder), W(elbow), 0.10, 0.09, up, "shirt")
        wrist = np.array(hand_at) - 0.07 * (np.array(hand_at) - np.array(elbow)) / np.linalg.norm(
            np.array(hand_at) - np.array(elbow))
        m.box(W(elbow), W(tuple(wrist)), 0.085, 0.075, up, "skin")
        if sx < 0:
            # the watch: a band round the wrist
            band0 = np.array(elbow) + 0.82 * (wrist - np.array(elbow))
            m.box(W(tuple(band0)), W(tuple(wrist - 0.002 * (wrist - np.array(elbow)))), 0.095, 0.085, up, "watch")
        m.box(W(tuple(wrist)), W(hand_at), 0.09, 0.035, up, "skin")
    # the leg out to the left: thigh up and out, the shin out further, the
    # boot pointing up-left
    hip_l = (-0.12, -0.02, SEAT_Z + 0.10)
    knee_l = (-0.36, -0.05, SEAT_Z + 0.36)
    ankle_l = (-0.80, -0.12, SEAT_Z + 0.20)
    m.box(W(hip_l), W(knee_l), 0.13, 0.13, W((0, 1, 0)) - W((0, 0, 0)), "jeans")
    m.box(W(knee_l), W(ankle_l), 0.11, 0.11, W((0, 1, 0)) - W((0, 0, 0)), "jeans")
    boot(m, ankle_l, np.array([-0.55, 0.0, 0.84]), np.array([-0.84, -0.12, -0.52]))
    # the leg over the backrest: thigh up to the backrest's top, the knee
    # over it, the shin and boot (kicking) up and back
    hip_r = (0.12, 0.0, SEAT_Z + 0.10)
    knee_r = (0.10, SEAT[1] / 2 + 0.06, BACK_TOP + 0.08)
    m.box(W(hip_r), W(knee_r), 0.13, 0.13, W((1, 0, 0)) - W((0, 0, 0)), "jeans")
    ankle_r = (0.22, SEAT[1] / 2 + 0.06 - 0.05, BACK_TOP + 0.50)
    kick.box(W(knee_r), W(ankle_r), 0.11, 0.11, W((1, 0, 0)) - W((0, 0, 0)), "jeans")
    boot(kick, ankle_r, np.array([0.30, -0.05, 0.95]), np.array([0.92, -0.2, -0.30]))
    return knee_r


def boot(m, ankle, up_dir, toe_dir):
    """A big hiking boot from the ankle: its shaft (the sock showing above
    it), the foot forward to the toe, a grey lugged sole under it, red laces
    up its front. Directions in the chair's frame."""
    up_dir = up_dir / np.linalg.norm(up_dir)
    toe_dir = toe_dir / np.linalg.norm(toe_dir)
    a = np.array(ankle)
    side = np.cross(up_dir, toe_dir)
    side /= np.linalg.norm(side)
    # the sock, a band above the boot
    m.box(W(tuple(a)), W(tuple(a + 0.05 * up_dir)), 0.115, 0.115, W(tuple(side)) - W((0, 0, 0)), "sock")
    # the shaft: from the sock down into the boot
    shaft_top = a + 0.05 * up_dir
    shaft_bottom = a + 0.05 * up_dir + 0.16 * up_dir
    m.box(W(tuple(shaft_top)), W(tuple(shaft_bottom)), 0.13, 0.13, W(tuple(side)) - W((0, 0, 0)), "boot")
    # the foot: from behind the heel to the toe
    heel = shaft_bottom - 0.04 * toe_dir
    toe = shaft_bottom + 0.24 * toe_dir
    m.box(W(tuple(heel)), W(tuple(toe)), 0.125, 0.11, W(tuple(side)) - W((0, 0, 0)), "boot")
    # the sole: under the foot (away from the leg)
    sole_off = 0.07 * up_dir
    m.box(W(tuple(heel + sole_off)), W(tuple(toe + sole_off + 0.01 * toe_dir)), 0.135, 0.035,
          W(tuple(side)) - W((0, 0, 0)), "sole")
    # the laces: a red strip up the front of the foot and the shaft
    lace_from = shaft_bottom + 0.16 * toe_dir - 0.06 * up_dir
    lace_to = shaft_top + 0.068 * toe_dir
    m.box(W(tuple(lace_from)), W(tuple(lace_to)), 0.05, 0.012, W(tuple(side)) - W((0, 0, 0)), "lace")


def build_sweep():
    """The backdrop: rows along the sweep, finer where the chair's shadow
    falls."""
    length = sweep_length()
    # rows: coarse, finer (15 cm) where the shadows fall, round the chair;
    # columns likewise
    ss = sorted(set([round(s, 4) for s in np.arange(0.0, length, 0.45)] +
                    [round(s, 4) for s in np.arange(1.35, 3.2, 0.15)]))
    ss.append(length)
    xs = sorted(set([round(x, 4) for x in np.arange(-SWEEP_X, SWEEP_X + 0.01, 0.65)] +
                    [round(x, 4) for x in np.arange(-1.05, 0.91, 0.15)]))
    vertices, uvs = [], []
    for s in ss:
        for x in xs:
            vertices.append(sweep_point(x, s))
            uvs.append(((x + SWEEP_X) / (2 * SWEEP_X), 1 - s / length))
    faces = []
    n = len(xs)
    for i in range(len(ss) - 1):
        for j in range(n - 1):
            a = i * n + j
            faces.append([a, a + 1, a + n + 1, a + n])
    return vertices, faces, uvs


# ---------------------------------------------------------------------------
# Blender


def new_object(name, vertices, faces, uvs=None):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([tuple(map(float, v)) for v in vertices], [], faces)
    mesh.update()
    if uvs is not None:
        uv = mesh.uv_layers.new(name="UVMap")
        for loop in mesh.loops:
            uv.data[loop.index].uv = uvs[loop.vertex_index]
    colours = mesh.color_attributes.new(name="Col", type="FLOAT_COLOR", domain="CORNER")
    mesh.color_attributes.active_color = colours
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def bake_material(name, albedo):
    material = bpy.data.materials.new(name + "_bake")
    material.use_nodes = True
    bsdf = material.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (*albedo, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.9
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
        node.extension = "EXTEND"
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
    scene["background"] = "ef92b8"

    world = bpy.data.worlds.new("world")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs["Color"].default_value = (1.0, 0.96, 0.96, 1.0)
    world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.35
    scene.world = world
    # Studio light: a big soft box in front, above and to the left.
    data = bpy.data.lights.new("softbox", type="AREA")
    data.size = 1.6
    data.energy = 900.0
    data.color = (1.0, 0.98, 0.96)
    lamp = bpy.data.objects.new("softbox", data)
    lamp.location = (-1.2, -2.6, 2.6)
    lamp.rotation_euler = (Vector(LOOK_AT) - lamp.location).to_track_quat("-Z", "Y").to_euler()
    scene.collection.objects.link(lamp)

    camera_data = bpy.data.cameras.new("camera")
    camera_data.sensor_fit = "VERTICAL"
    camera_data.angle_y = math.radians(FOV_DEGREES)
    camera_data.clip_start = 1.0
    camera_data.clip_end = 8.0
    camera = bpy.data.objects.new("camera", camera_data)
    camera.location = CAMERA
    camera.rotation_euler = (Vector(LOOK_AT) - Vector(CAMERA)).to_track_quat("-Z", "Y").to_euler()
    scene.collection.objects.link(camera)
    scene.camera = camera

    focus = bpy.data.objects.new("focus", None)
    focus.location = FOCUS
    scene.collection.objects.link(focus)
    return scene


def main():
    scene = setup_scene()
    paint_path = paint_texture()
    bakes = {name: bake_material(name, albedo) for name, albedo in PLAIN.items()}
    bakes["paint"] = bake_material("paint", srgb("e898b8"))

    still = Mesh()
    kicking = Mesh()
    build_chair(still)
    knee = build_figure(still, kicking)
    names = list(PLAIN)

    def make(name, mesh):
        obj = new_object(name, mesh.vertices, mesh.faces, mesh.uvs)
        for n in names:
            obj.data.materials.append(bakes[n])
        for polygon, part in zip(obj.data.polygons, mesh.parts):
            polygon.material_index = names.index(part)
        return obj

    figure = make("figure", still)
    kick = make("kick", kicking)
    sv, sf, suv = build_sweep()
    sweep = new_object("sweep", sv, sf, suv)
    sweep.data.materials.append(bakes["paint"])

    objects = [figure, kick, sweep]
    print("triangles:", {o.name: sum(len(p.vertices) - 2 for p in o.data.polygons) for o in objects})
    bpy.ops.object.select_all(action="DESELECT")
    for obj in objects:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = sweep
    bpy.ops.object.bake(type="DIFFUSE", pass_filter={"DIRECT", "INDIRECT"}, target="VERTEX_COLORS")

    # Each corner at its light, against the backdrop's typical light (its
    # middle): the paint comes out its colour there, the shadows under the
    # chair darker.
    light = {obj.name: loop_colours(obj)[:, :3] for obj in objects}
    typical = float(np.percentile(luminance(light["sweep"]), 60))
    for obj in objects:
        colours = np.ones((len(obj.data.loops), 4))
        for polygon in obj.data.polygons:
            material = obj.data.materials[polygon.material_index].name.replace("_bake", "")
            own = np.ones(3) if material == "paint" else PLAIN[material]
            for li in polygon.loop_indices:
                colours[li, :3] = np.clip(own * light[obj.name][li] / typical, 0, 1)
        set_loop_colours(obj, colours)

    painted = export_material("paint", paint_path)
    plain = export_material("plain")
    for obj in objects:
        obj.data.materials.clear()
        obj.data.materials.append(painted if obj is sweep else plain)
        for polygon in obj.data.polygons:
            polygon.material_index = 0

    # The high boot kicks about its knee: the swing turns about the empty's
    # X axis, across the leg.
    hinge = bpy.data.objects.new("knee", None)
    hinge.location = tuple(W(knee))
    hinge.rotation_euler = (0.0, 0.0, CHAIR_TURN)
    hinge["swing_degrees"] = KICK_DEGREES
    hinge["swing_seconds"] = KICK_SECONDS
    scene.collection.objects.link(hinge)
    kick.parent = hinge
    kick.matrix_parent_inverse = hinge.matrix_world.inverted()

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
