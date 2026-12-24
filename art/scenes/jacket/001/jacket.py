"""The jacket, for the title screen: a character after Nelson's photo of
Alex and his Vine of 2013-10-30. An oversized head peers out of a
patterned windbreaker, its zipper undone from the top into a V that closes
just under the nose; hands grip the jacket's open corners; the head tilts
slowly, peering. Not Alex's face, but made to his proportions: the high
forehead, straight dark brows, wide-open eyes, the long straight nose. As
a 1998 game would have had it. Lit from the front, in the dark.

    cd art && uv run --group render scenes/jacket/001/jacket.py

writes scene.glb beside it (REQUIREMENTS.md), and its textures in
build/scenes/jacket-001/ to look at.

The head is a shell like the mask's (mask 001): one surface, triangulated
with the eyes' and brows' outlines as edges, each triangle skin or paint;
only where the V shows it, and a little under the panels' edges. The print
is a 32 by 32 colour texture, sized so a texel is about a pixel where the
camera sees it (no mipmaps on the N64: finer, and it shimmers).

In metres. Blender's axes: X to the right, Y away from the camera, Z up.
The scene's own frame: x across (to the viewer's right), y up, z toward
the camera; the eyes at the origin."""

import math
from pathlib import Path

import bpy
import numpy as np
from PIL import Image

ART = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent / "scene.glb"
BUILD = ART / "build" / "scenes" / "jacket-001"
BUILD.mkdir(parents=True, exist_ok=True)

np.random.seed(2013_10_30)

# ---------------------------------------------------------------------------
# Where things are

H = 1.50                                # the eyes above the floor
CAMERA = (0.0, -1.05, H - 0.02)
LOOK_AT = (0.0, 0.0, H - 0.050)
FOCUS = (0.0, 0.0, H - 0.05)
FOV_DEGREES = 27

TILT_DEGREES = 3.0                      # the head, side to side, about the neck
TILT_SECONDS = 5.5
NECK = (0.0, -0.30)

BACKGROUND = "1e041a"

# The V: the zipper done up from JUNCTION down, its two tapes running up and
# out to the corners, where the hands hold them.
JUNCTION = (0.0, -0.147)
CORNER = (0.255, 0.070)                 # the right one; the left is mirrored
FRAME_X = 0.46                          # past the view's edges
FRAME_BOTTOM = -0.36

PATTERN_REPEAT = 0.092                  # metres of cloth to the texture's 32 texels

# ---------------------------------------------------------------------------
# Colours (sRGB as written)


def srgb(hex_colour):
    out = []
    for i in (0, 2, 4):
        s = int(hex_colour[i:i + 2], 16) / 255
        out.append(s / 12.92 if s <= 0.04045 else ((s + 0.055) / 1.055) ** 2.4)
    return np.array(out)


WHITE = (232, 236, 234)
NAVY = (30, 24, 70)
RED = (190, 30, 40)

PLAIN = {
    "skin": srgb("e2a698"),
    "sclera": srgb("ece6e0"),
    "iris": srgb("3a2418"),
    "pupil": srgb("0e0608"),
    "shine": srgb("ffffff"),
    "brow": srgb("3a2426"),
    "tape_blue": srgb("3448a0"),
    "tape_red": srgb("c0202c"),
    "teeth": srgb("5868b8"),
    "pull": srgb("b01828"),
    "hand": srgb("8a5a52"),
}

# ---------------------------------------------------------------------------
# The print


def save_texture(name, pixels):
    pixels = np.clip(np.round(pixels), 0, 255).astype(np.uint8)
    path = BUILD / f"{name}.png"
    Image.fromarray(pixels, "RGB").save(path)
    Image.fromarray(pixels, "RGB").resize((pixels.shape[1] * 8, pixels.shape[0] * 8), Image.NEAREST).save(
        BUILD / f"{name}-8x.png")
    return path


def print_texture():
    """A check of diamonds, navy and off-white (a checkerboard turned 45
    degrees), each diamond 8 texels corner to corner; a red one in place of
    a navy one now and then, along a diagonal."""
    t = np.zeros((32, 32, 3))
    for y in range(32):
        for x in range(32):
            a = (x + y) // 8
            b = (x - y + 32) // 8
            navy = (a + b) % 2 == 0
            red = navy and (a - b) % 8 == 0 and a % 4 == 0
            t[y, x] = RED if red else NAVY if navy else WHITE
    return save_texture("print", t)


# ---------------------------------------------------------------------------
# The head: a shell over (x, y), its depth z toward the camera


def head_outline_point(t):
    """The head: wide at the eyes, a high dome above, narrowing below."""
    c, s = math.cos(t), math.sin(t)
    x = 0.168 * c * (1 - 0.03 * max(0.0, s)) * (1 - 0.22 * max(0.0, -s))
    y = (0.205 if s > 0 else 0.280) * s
    return x, y


def head_depth(x, y):
    ax = abs(x)
    u = (x / 0.172) ** 2 + ((y - 0.01) / (0.215 if y > 0 else 0.29)) ** 2
    z = 0.11 * max(0.0, 1 - u) ** 0.55
    # the long straight nose, from between the eyes to its tip, and under it
    ramp = min(1.0, max(0.0, (0.015 - y) / 0.115))
    under = min(1.0, max(0.0, (y + 0.118) / 0.016))
    width = 0.016 + 0.010 * ramp
    z += 0.050 * math.exp(-(x / width) ** 2) * ramp ** 0.8 * under
    z -= 0.012 * math.exp(-((ax - 0.068) / 0.030) ** 2 - (y / 0.026) ** 2)               # sockets
    z += 0.007 * math.exp(-((y - 0.045) / 0.014) ** 2 - ((ax - 0.07) / 0.05) ** 2)       # brows
    z += 0.006 * math.exp(-((ax - 0.085) / 0.030) ** 2 - ((y + 0.07) / 0.03) ** 2)       # cheeks
    return z


def ellipse(cx, cy, rx, ry, n):
    return [(cx + rx * math.cos(2 * math.pi * k / n), cy + ry * math.sin(2 * math.pi * k / n)) for k in range(n)]


EYE_X = 0.068


def eye_parts(side):
    """Each eye, wide open: the white, the iris (large), the pupil, a
    shine. Nested rings, each its part; the innermost listed first."""
    cx = side * EYE_X
    sclera = ellipse(cx, 0.0, 0.034, 0.025, 16)
    iris = ellipse(cx + side * 0.002, 0.001, 0.0175, 0.0175, 12)
    pupil = ellipse(cx + side * 0.002, 0.001, 0.0080, 0.0080, 8)
    shine = ellipse(cx + side * 0.002 - 0.007, 0.007, 0.0038, 0.0038, 5)
    return [("shine", shine), ("pupil", pupil), ("iris", iris), ("sclera", sclera)]


def brow(side):
    """Straight, thick, dark; the inner end a little lower."""
    pts = [(0.028, 0.040), (0.070, 0.048), (0.112, 0.047), (0.126, 0.040),
           (0.112, 0.033), (0.070, 0.035), (0.030, 0.028)]
    return [(side * x, y) for x, y in pts]


def v_line(side, f):
    """A point along the V's edge, from the junction (0) to the corner (1)."""
    return (JUNCTION[0] + (side * CORNER[0] - JUNCTION[0]) * f, JUNCTION[1] + (CORNER[1] - JUNCTION[1]) * f)


def v_height(x):
    """The V's edge's height at x (and on out past the corners)."""
    cx = CORNER[0] if x >= 0 else -CORNER[0]
    t = (x - JUNCTION[0]) / (cx - JUNCTION[0])
    return JUNCTION[1] + (CORNER[1] - JUNCTION[1]) * t


# ---------------------------------------------------------------------------
# Triangulating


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


def to_world(x, y, z):
    return (x, -z, H + y)


def head_mesh():
    """The head where it can be seen, and a margin under the panels: its
    outline above the V (lowered by the margin), the V below; the eyes and
    brows as loops."""
    margin = 0.035
    top = []
    for k in range(65):
        t = math.pi * k / 64 - 0.0                       # the upper half, right to left
        t = -0.55 + (math.pi + 1.1) * k / 64             # a little past each side
        x, y = head_outline_point(t)
        if y > v_height(x) - margin:
            top.append((x, y))
    right, left = top[0], top[-1]
    bottom = []
    for x in np.linspace(left[0], right[0], 17)[1:-1]:
        bottom.append((float(x), v_height(float(x)) - margin))
    # a point at the V's bottom itself, so the outline follows it
    bottom = [p for p in bottom if abs(p[0]) > 0.004] + [(0.0, JUNCTION[1] - margin)]
    bottom.sort(key=lambda p: p[0])
    outline = top + bottom

    regions = []
    loops = [outline]
    for side in (-1, 1):
        for name, ring in eye_parts(side):
            regions.append((name, ring))
            loops.append(ring)
        regions.append(("brow", brow(side)))
        loops.append(brow(side))

    points = Points()
    index_loops = [points.loop(loop) for loop in loops]
    spacing = 0.017
    for x in np.arange(-0.17, 0.171, spacing):
        for y in np.arange(-0.25, 0.21, spacing):
            p = (float(x), float(y))
            if not inside(p, outline) or edge_distance(p, outline) < 0.007:
                continue
            if any(inside(p, loop) or edge_distance(p, loop) < 0.006 for loop in loops[1:]):
                continue
            points.add(p)
    # more along the nose, so it holds its shape
    for y in np.arange(0.005, -0.125, -0.012):
        for x in (-0.012, 0.0, 0.012):
            p = (x, float(y))
            if inside(p, outline) and all(edge_distance(p, loop) > 0.005 for loop in loops):
                points.add(p)
    xy, triangles = triangulate(points.points, index_loops)
    kept, parts = [], []
    for t in triangles:
        m = tuple(np.mean([xy[k] for k in t], axis=0))
        if not inside(m, outline):
            continue
        part = next((name for name, ring in regions if inside(m, ring)), "skin")
        kept.append(t)
        parts.append(part)
    return xy, kept, parts


def panel_depth(x, y):
    """The jacket's panels billow toward the camera, most at the bottom in
    the middle, where it's done up; they lie back toward the corners."""
    ax = abs(x)
    puff = 0.13 * math.exp(-((ax / 0.26) ** 2) - ((y - JUNCTION[1] + 0.07) / 0.16) ** 2)
    base = 0.075 + 0.02 * (1 - min(1.0, ax / FRAME_X))
    folds = 0.008 * math.sin(ax * 30 + y * 12) + 0.005 * math.sin(ax * 61 - y * 20)
    return base + puff + folds


RED_END = JUNCTION[1] - 0.009
BLUE_END = JUNCTION[1] - 0.030


def panel_mesh(side):
    """One front panel: from the V's edge (the tapes along it) out past
    the view, down past the view's bottom, in to the zipper."""
    edge = [v_line(side, f) for f in np.linspace(0.0, 1.0, 10)]          # junction to corner
    edge[0] = (side * 0.007, JUNCTION[1])
    outline = edge + [(side * FRAME_X, CORNER[1]), (side * FRAME_X, FRAME_BOTTOM),
                      (side * 0.007, FRAME_BOTTOM), (side * 0.007, -0.27), (side * 0.007, -0.21),
                      (side * 0.007, BLUE_END), (side * 0.007, RED_END)]

    def offset(line, d):
        """The line moved down into the panel by d."""
        out = []
        for k, p in enumerate(line):
            a = np.array(line[max(k - 1, 0)])
            b = np.array(line[min(k + 1, len(line) - 1)])
            n = np.array([b[1] - a[1], -(b[0] - a[0])])
            n /= np.linalg.norm(n)
            if n[1] > 0:
                n = -n
            out.append(tuple(np.array(p) + n * d))
        return out
    red_line = offset(edge, 0.006)
    blue_line = offset(edge, 0.020)
    # their ends at the junction lie on the zipper's line, where the teeth
    # have vertices too
    red_line[0] = (side * 0.007, RED_END)
    blue_line[0] = (side * 0.007, BLUE_END)
    red_band = edge + list(reversed(red_line))
    blue_band = red_line + list(reversed(blue_line))
    points = Points()
    loops = [points.loop(outline), points.loop(red_band), points.loop(blue_band)]
    for x in np.arange(-FRAME_X, FRAME_X + 0.001, 0.045):
        for y in np.arange(FRAME_BOTTOM, CORNER[1] + 0.001, 0.045):
            p = (float(x), float(y))
            if not inside(p, outline) or edge_distance(p, outline) < 0.015:
                continue
            if inside(p, red_band) or inside(p, blue_band) or edge_distance(p, blue_band) < 0.012:
                continue
            points.add(p)
    xy, triangles = triangulate(points.points, loops)
    kept, parts = [], []
    for t in triangles:
        m = tuple(np.mean([xy[k] for k in t], axis=0))
        if not inside(m, outline):
            continue
        part = "tape_red" if inside(m, red_band) else "tape_blue" if inside(m, blue_band) else "print"
        kept.append(t)
        parts.append(part)
    return xy, kept, parts


def hand(side):
    """A fist round the corner of the jacket, blocky."""
    cx, cy = side * (CORNER[0] + 0.012), CORNER[1] + 0.032
    z0 = panel_depth(CORNER[0], CORNER[1]) - 0.01
    w, h, d = 0.050, 0.075, 0.050
    turn = side * math.radians(-18)
    c, s = math.cos(turn), math.sin(turn)
    corners = []
    for dz in (0.0, d):
        for dx, dy in ((-w, -h), (w, -h), (w, h), (-w, h)):
            x, y = dx * c - dy * s, dx * s + dy * c
            corners.append(to_world(cx + x / 2, cy + y / 2, z0 + dz))
    faces = [[4, 5, 6, 7], [0, 1, 5, 4], [1, 2, 6, 5], [2, 3, 7, 6], [3, 0, 4, 7]]
    return corners, faces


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
    scene["background"] = BACKGROUND

    world = bpy.data.worlds.new("world")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.5, 0.3, 0.5, 1.0)
    world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.10
    scene.world = world
    # A light in front, a little above: the face bright, the jacket's
    # edges falling into the dark, as in the photo.
    data = bpy.data.lights.new("lamp", type="AREA")
    data.size = 0.6
    data.energy = 80.0
    data.color = (1.0, 0.94, 0.92)
    lamp = bpy.data.objects.new("lamp", data)
    lamp.location = (-0.10, -0.85, H + 0.55)
    lamp.rotation_euler = (Vector(LOOK_AT) - lamp.location).to_track_quat("-Z", "Y").to_euler()
    scene.collection.objects.link(lamp)

    camera_data = bpy.data.cameras.new("camera")
    camera_data.sensor_fit = "VERTICAL"
    camera_data.angle_y = math.radians(FOV_DEGREES)
    camera_data.clip_start = 0.3
    camera_data.clip_end = 3.0
    camera = bpy.data.objects.new("camera", camera_data)
    camera.location = CAMERA
    camera.rotation_euler = (Vector(LOOK_AT) - Vector(CAMERA)).to_track_quat("-Z", "Y").to_euler()
    scene.collection.objects.link(camera)
    scene.camera = camera

    focus = bpy.data.objects.new("focus", None)
    focus.location = FOCUS
    scene.collection.objects.link(focus)

    # The head tilts about the neck, side to side: the swing turns about the
    # empty's X axis, so that points at the camera.
    neck = bpy.data.objects.new("neck", None)
    neck.location = to_world(NECK[0], NECK[1], 0.0)
    neck.rotation_euler = (0.0, 0.0, -math.pi / 2)
    neck["swing_degrees"] = TILT_DEGREES
    neck["swing_seconds"] = TILT_SECONDS
    scene.collection.objects.link(neck)
    return scene, neck


def main():
    scene, neck = setup_scene()
    print_path = print_texture()
    bakes = {name: bake_material(name, albedo) for name, albedo in PLAIN.items()}
    bakes["print"] = bake_material("print", srgb("9a98a8"))

    # The head
    xy, triangles, parts = head_mesh()
    head_names = ["skin", "sclera", "iris", "pupil", "shine", "brow"]
    head = new_object("head", [to_world(x, y, head_depth(x, y)) for x, y in xy], triangles)
    for n in head_names:
        head.data.materials.append(bakes[n])
    for polygon, part in zip(head.data.polygons, parts):
        polygon.material_index = head_names.index(part)
        polygon.use_smooth = True

    # The panels, the zipper's teeth below the junction, the pull
    vertices, faces, face_parts, uvs = [], [], [], []
    for side in (-1, 1):
        pxy, ptris, pparts = panel_mesh(side)
        first = len(vertices)
        for x, y in pxy:
            vertices.append(to_world(x, y, panel_depth(x, y)))
            uvs.append((x / PATTERN_REPEAT, y / PATTERN_REPEAT))
        faces += [[first + k for k in t] for t in ptris]
        face_parts += pparts
    ys = [FRAME_BOTTOM, -0.27, -0.21, BLUE_END, RED_END, JUNCTION[1]]
    first = len(vertices)
    for y in ys:
        for x in (-0.007, 0.007):
            vertices.append(to_world(x, y, panel_depth(x, y)))
            uvs.append((0, 0))
    for k in range(len(ys) - 1):
        a = first + 2 * k
        faces += [[a, a + 1, a + 3], [a, a + 3, a + 2]]
        face_parts += ["teeth", "teeth"]
    # the slider and its pull: on the cloth, 8 mm in front of it all along
    def above(x, y):
        return to_world(x, y, panel_depth(x, y) + 0.008)
    for (x0, y0, x1, y1), part in (((-0.012, JUNCTION[1] - 0.026, 0.012, JUNCTION[1] + 0.004), "teeth"),
                                   ((-0.007, JUNCTION[1] - 0.10, 0.007, JUNCTION[1] - 0.026), "pull")):
        first = len(vertices)
        vertices += [above(x0, y0), above(x1, y0), above(x1, y1), above(x0, y1)]
        uvs += [(0, 0)] * 4
        faces += [[first, first + 1, first + 2], [first, first + 2, first + 3]]
        face_parts += [part, part]
    jacket_names = ["print", "tape_red", "tape_blue", "teeth", "pull"]
    jacket = new_object("jacket", vertices, faces, uvs)
    for n in jacket_names:
        jacket.data.materials.append(bakes[n])
    for polygon, part in zip(jacket.data.polygons, face_parts):
        polygon.material_index = jacket_names.index(part)
        polygon.use_smooth = part == "print"

    # The hood: the jacket's fabric behind the head, in shadow, rising
    # round it above the corners, so the head is in the jacket.
    hood_outline = [(-0.34, 0.03), (0.34, 0.03), (0.34, 0.20)] + \
        [(0.34 * math.cos(a), 0.20 + 0.13 * math.sin(a)) for a in np.linspace(0.0, math.pi, 12)[1:-1]] + \
        [(-0.34, 0.20)]
    hpoints = Points()
    hloop = hpoints.loop(hood_outline)
    for x in np.arange(-0.30, 0.31, 0.06):
        for y in np.arange(0.07, 0.31, 0.06):
            p = (float(x), float(y))
            if inside(p, hood_outline) and edge_distance(p, hood_outline) > 0.02:
                hpoints.add(p)
    hxy, htris = triangulate(hpoints.points, [hloop])
    htris = [t for t in htris if inside(tuple(np.mean([hxy[k] for k in t], axis=0)), hood_outline)]
    hood = new_object("hood", [to_world(x, y, -0.06 + 0.03 * math.exp(-(x / 0.3) ** 2)) for x, y in hxy], htris,
                      [(x / PATTERN_REPEAT, y / PATTERN_REPEAT) for x, y in hxy])
    hood.data.materials.append(bakes["print"])

    # The hands
    hv, hf = [], []
    for side in (-1, 1):
        corners, faces_ = hand(side)
        first = len(hv)
        hv += corners
        hf += [[first + k for k in f] for f in faces_]
    hands = new_object("hands", hv, hf)
    hands.data.materials.append(bakes["hand"])

    objects = [head, jacket, hood, hands]
    print("triangles:", {o.name: sum(len(p.vertices) - 2 for p in o.data.polygons) for o in objects})
    bpy.ops.object.select_all(action="DESELECT")
    for obj in objects:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = head
    bpy.ops.object.bake(type="DIFFUSE", pass_filter={"DIRECT", "INDIRECT"}, target="VERTEX_COLORS")

    # Each corner at its light, against the forehead's: the skin comes out
    # its colour there. Round the eyes, the photo's tired shadows.
    light = {obj.name: loop_colours(obj)[:, :3] for obj in objects}
    typical = float(np.percentile(luminance(light["head"]), 85))
    for obj in objects:
        colours = np.ones((len(obj.data.loops), 4))
        for polygon in obj.data.polygons:
            material = obj.data.materials[polygon.material_index].name.replace("_bake", "")
            own = np.ones(3) * (0.09 if obj is hood else 0.95) if material == "print" else PLAIN[material]
            for li in polygon.loop_indices:
                lit = light[obj.name][li] / typical
                colour = own * lit
                if obj is head and material == "skin":
                    x, y = xy[obj.data.loops[li].vertex_index]
                    shadow = max(math.exp(-((x - s * EYE_X) / 0.035) ** 2 - ((y + 0.024) / 0.014) ** 2)
                                 for s in (-1, 1))
                    colour = colour * (1 - 0.5 * shadow) + srgb("6a3a48") * 0.5 * shadow * lit
                colours[li, :3] = np.clip(colour, 0, 1)
        set_loop_colours(obj, colours)

    # What's exported: the print (its texture), and plain.
    printed = export_material("print", print_path)
    plain = export_material("plain")
    for obj in objects:
        kinds = [obj.data.materials[p.material_index].name.replace("_bake", "") == "print"
                 for p in obj.data.polygons]
        obj.data.materials.clear()
        obj.data.materials.append(printed)
        obj.data.materials.append(plain)
        for polygon, is_print in zip(obj.data.polygons, kinds):
            polygon.material_index = 0 if is_print else 1

    head.parent = neck
    head.matrix_parent_inverse = neck.matrix_world.inverted()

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
