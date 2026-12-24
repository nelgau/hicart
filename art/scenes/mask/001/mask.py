"""Alex's mask, for the title screen: the clear plastic face from his Vine
of 2014-07-01, its painted lids, brows, blush and lips, hung by its elastic
from a nail on a warm wall, swinging a little. Built as an N64 game would
have it.

    cd art && uv run --group render scenes/mask/001/mask.py

writes scene.glb beside it (REQUIREMENTS.md).

The first scene that's round all over, and the first where glass and
opaque share one surface: the mask is one shell, triangulated with the
paint's outlines as edges, so the paint is part of it (no layer on a
layer, nothing to flicker), and the rest of it is glass. The glass is
clearer where it faces the camera and whiter where it turns away or
catches the lamp, and pink at the blush: its alpha is per vertex.

Real size, in metres. Blender's axes: X to the right, Y away from the
camera (into the wall), Z up. The mask's own frame: x across (to the
viewer's right), y up, z out of the wall."""

import math
from pathlib import Path

import bpy
import numpy as np

OUT = Path(__file__).resolve().parent / "scene.glb"

# ---------------------------------------------------------------------------
# Where things are

H = 1.50                                # the mask's middle, above the floor
WALL_Y = 0.004                          # the wall's face (the mask hangs in front)
NAIL = (0.0, 0.178)                     # in the mask's frame (x, y)
NAIL_OUT = 0.010                        # how far the nail stands out of the wall

CAMERA = (0.12, -0.60, H + 0.030)
LOOK_AT = (0.0, 0.0, H + 0.018)
FOCUS = (0.0, -0.05, H)
FOV_DEGREES = 31

SWING_DEGREES = 2.5                     # about the nail, in the wall's plane
SWING_SECONDS = 1.6

# ---------------------------------------------------------------------------
# Colours (sRGB as written)


def srgb(hex_colour):
    out = []
    for i in (0, 2, 4):
        s = int(hex_colour[i:i + 2], 16) / 255
        out.append(s / 12.92 if s <= 0.04045 else ((s + 0.055) / 1.055) ** 2.4)
    return np.array(out)


PAINT = {
    "blue": srgb("1a86b5"),
    "black": srgb("161014"),
    "lips": srgb("e8303c"),
    "lips_upper": srgb("c82434"),
}
PLASTIC = srgb("f4f2ec")
BLUSH = srgb("e85a64")
STRING = srgb("ece2d0")
WALL = srgb("b49c84")
TRIM = srgb("e4dccf")
DOORWAY = srgb("8c8287")
NAIL_COLOUR = srgb("5a5650")

GLASS_ALPHA = 1.0           # the material's; each vertex carries its own (below)

# ---------------------------------------------------------------------------
# The mask's shape: a shell over (x, y), its depth z out of the wall


def outline_point(t):
    """The mask's edge: an oval, narrower at the jaw."""
    c, s = math.cos(t), math.sin(t)
    x = 0.084 * c * (1 - 0.16 * max(0.0, -s))
    y = (0.116 if s > 0 else 0.121) * s
    return x, y


def depth(x, y):
    u = (x / 0.088) ** 2 + (y / 0.126) ** 2
    z = 0.012 + 0.055 * max(0.0, 1 - u) ** 0.6
    ax = abs(x)
    # the nose, rising to its tip, then the underside back to the lip
    ramp = min(1.0, max(0.0, (0.030 - y) / 0.062))
    under = min(1.0, max(0.0, (y + 0.046) / 0.012))
    z += 0.022 * math.exp(-(x / 0.011) ** 2) * ramp * under
    z -= 0.010 * math.exp(-((ax - 0.038) / 0.020) ** 2 - ((y - 0.024) / 0.013) ** 2)     # sockets
    z += 0.004 * math.exp(-((y - 0.052) / 0.011) ** 2 - ((ax - 0.032) / 0.032) ** 2)     # brows
    z += 0.006 * math.exp(-((ax - 0.050) / 0.022) ** 2 - ((y + 0.030) / 0.022) ** 2)     # cheekbones
    z += 0.007 * math.exp(-(x / 0.026) ** 2 - ((y + 0.072) / 0.009) ** 2)                # lips
    z += 0.006 * math.exp(-(x / 0.020) ** 2 - ((y + 0.104) / 0.011) ** 2)                # chin
    return z


def normal(x, y):
    e = 0.0005
    dzdx = (depth(x + e, y) - depth(x - e, y)) / (2 * e)
    dzdy = (depth(x, y + e) - depth(x, y - e)) / (2 * e)
    n = np.array([-dzdx, -dzdy, 1.0])
    return n / np.linalg.norm(n)


# The paint, as bands between curves over the same parameter, so the bands
# share their edges exactly. Each eye: its hole, the lash line above it,
# the lid above that, the brow above that.
EYE = (0.038, 0.024)
EYE_SAMPLES = 16


def eye_curves(side):
    cx, cy = side * EYE[0], EYE[1]
    ts = [math.pi * k / EYE_SAMPLES for k in range(EYE_SAMPLES + 1)]

    def arc(a, b, lift=0.0):
        return [(cx + side * a * math.cos(t), cy + lift + b * math.sin(t)) for t in ts]
    hole_top = arc(0.0185, 0.0085)
    hole_bottom = [(cx + side * 0.0185 * math.cos(t), cy - 0.0072 * math.sin(t)) for t in ts]
    lash = arc(0.0208, 0.0128)
    lid = arc(0.0255, 0.0320, 0.004)
    # the brow, thicker toward the outside, as in the Vine
    brow = [(cx + side * (0.0285 + 0.0025 * math.cos(t)) * math.cos(t),
             cy + 0.004 + (0.0375 + 0.0025 * math.cos(t)) * math.sin(t)) for t in ts]
    hole = hole_top + list(reversed(hole_bottom[1:-1]))
    return hole, hole_top, lash, lid, brow


def band(lower, upper):
    return lower + list(reversed(upper))


def lips():
    """The upper lip (cupid's bow down to the seam) and the lower (the seam
    down to its curve), sharing the seam."""
    cy, w = -0.072, 0.028
    corner_l, corner_r = (-w, cy), (w, cy)
    xs = np.linspace(-w, w, 11)[1:-1]

    def upper(x):
        bow = 0.0105 - 0.0028 * math.exp(-(x / 0.0045) ** 2) - 0.0050 * (abs(x) / w) ** 2.2
        return cy + bow * (1 - (abs(x) / w) ** 6)

    def seam(x):
        return cy - 0.0009 + 0.0009 * (abs(x) / w) ** 2

    def lower(x):
        return cy - 0.0128 * (1 - (abs(x) / w) ** 2) ** 0.7

    top = [corner_l] + [(x, upper(x)) for x in xs] + [corner_r]
    mid = [corner_l] + [(x, seam(x)) for x in xs] + [corner_r]
    bottom = [corner_l] + [(x, lower(x)) for x in xs] + [corner_r]
    upper_lip = top + list(reversed(mid[1:-1]))
    lower_lip = mid + list(reversed(bottom[1:-1]))
    return upper_lip, lower_lip


BLUSH_CENTRES = [(-0.052, -0.046), (0.052, -0.046)]
BLUSH_RADIUS = 0.022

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


def mask_mesh():
    """The shell: (x, y) points, triangles, and each triangle's part:
    'glass', or the paint's name."""
    outline = [outline_point(2 * math.pi * k / 56) for k in range(56)]
    regions = []        # (name, polygon), the first that holds a triangle wins
    holes = []
    loops = [outline]
    for side in (-1, 1):
        hole, hole_top, lash, lid, brow = eye_curves(side)
        holes.append(hole)
        regions += [("black", band(hole_top, lash)), ("blue", band(lash, lid)), ("black", band(lid, brow))]
        loops += [hole, band(hole_top, lash), band(lash, lid), band(lid, brow)]
    upper_lip, lower_lip = lips()
    regions += [("lips_upper", upper_lip), ("lips", lower_lip)]
    loops += [upper_lip, lower_lip]

    points = Points()
    index_loops = [points.loop(loop) for loop in loops]
    # inside: a grid, kept off the outlines so nothing is a sliver
    spacing = 0.008
    for x in np.arange(-0.084, 0.085, spacing):
        for y in np.arange(-0.120, 0.117, spacing):
            p = (float(x), float(y))
            if not inside(p, outline) or edge_distance(p, outline) < 0.004:
                continue
            if any(inside(p, loop) or edge_distance(p, loop) < 0.0025 for loop in loops[1:]):
                continue
            points.add(p)
    # a few more where the blush is, for its gradient
    for cx, cy in BLUSH_CENTRES:
        for r, n in ((0.0, 1), (0.010, 6), (0.020, 10)):
            for k in range(n):
                a = 2 * math.pi * (k + 0.5 * (r > 0.01)) / n
                p = (cx + r * math.cos(a), cy + r * math.sin(a))
                if inside(p, outline) and all(edge_distance(p, loop) > 0.0025 for loop in loops):
                    points.add(p)
    xy, triangles = triangulate(points.points, index_loops)
    kept, parts = [], []
    for t in triangles:
        m = tuple(np.mean([xy[k] for k in t], axis=0))
        if not inside(m, outline) or any(inside(m, hole) for hole in holes):
            continue
        part = next((name for name, polygon in regions if inside(m, polygon)), "glass")
        kept.append(t)
        parts.append(part)
    return xy, kept, parts


def to_world(x, y, z):
    return (x, -z, H + y)


# ---------------------------------------------------------------------------
# Blender


def new_object(name, vertices, faces, materials, face_materials, smooth):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([tuple(map(float, v)) for v in vertices], [], faces)
    mesh.update()
    for m in materials:
        mesh.materials.append(m)
    for polygon, m in zip(mesh.polygons, face_materials):
        polygon.material_index = m
        polygon.use_smooth = smooth
    colours = mesh.color_attributes.new(name="Col", type="FLOAT_COLOR", domain="CORNER")
    mesh.color_attributes.active_color = colours
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def bake_material(name, albedo, alpha=1.0):
    material = bpy.data.materials.new(name + "_bake")
    material.use_nodes = True
    bsdf = material.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (*albedo, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.9
    bsdf.inputs["Alpha"].default_value = alpha
    return material


def export_material(name, alpha=1.0):
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    bsdf = material.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (1.0, 1.0, 1.0, 1.0)
    if alpha < 1.0 or name == "glass":
        bsdf.inputs["Alpha"].default_value = min(alpha, 0.999)
        material.surface_render_method = "BLENDED"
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

    world = bpy.data.worlds.new("world")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs["Color"].default_value = (1.0, 0.88, 0.74, 1.0)
    world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.25
    scene.world = world
    # The room's light: above, to the left, in front; warm.
    data = bpy.data.lights.new("lamp", type="AREA")
    data.size = 0.5
    data.energy = 120.0
    data.color = (1.0, 0.86, 0.68)
    lamp = bpy.data.objects.new("lamp", data)
    lamp.location = (-0.55, -0.85, H + 0.85)
    lamp.rotation_euler = (Vector(LOOK_AT) - lamp.location).to_track_quat("-Z", "Y").to_euler()
    scene.collection.objects.link(lamp)

    camera_data = bpy.data.cameras.new("camera")
    camera_data.sensor_fit = "VERTICAL"
    camera_data.angle_y = math.radians(FOV_DEGREES)
    camera_data.clip_start = 0.2
    camera_data.clip_end = 3.0
    camera = bpy.data.objects.new("camera", camera_data)
    camera.location = CAMERA
    camera.rotation_euler = (Vector(LOOK_AT) - Vector(CAMERA)).to_track_quat("-Z", "Y").to_euler()
    scene.collection.objects.link(camera)
    scene.camera = camera

    focus = bpy.data.objects.new("focus", None)
    focus.location = FOCUS
    scene.collection.objects.link(focus)

    # The mask and its elastic hang from the nail, and swing about it in
    # the wall's plane: the swing turns about the empty's own X axis, so
    # that points out of the wall, toward the camera.
    hanger = bpy.data.objects.new("hanger", None)
    hanger.location = to_world(NAIL[0], NAIL[1], NAIL_OUT)
    hanger.rotation_euler = (0.0, 0.0, -math.pi / 2)
    hanger["swing_degrees"] = SWING_DEGREES
    hanger["swing_seconds"] = SWING_SECONDS
    scene.collection.objects.link(hanger)
    return scene, lamp, hanger


def build_mask(glass_bake, paint_bake):
    xy, triangles, parts = mask_mesh()
    vertices = [to_world(x, y, depth(x, y)) for x, y in xy]
    names = ["glass"] + list(PAINT)
    obj = new_object("mask", vertices, triangles, [glass_bake] + [paint_bake] * len(PAINT),
                     [names.index(p) for p in parts], smooth=True)
    return obj, xy, parts


def build_elastic():
    """A thin cream ribbon from each side of the mask up to the nail,
    facing the camera."""
    vertices, faces = [], []
    width = 0.0025
    nail = np.array([NAIL[0], NAIL[1], NAIL_OUT - 0.002])
    for side in (-1, 1):
        x, y = side * 0.0835, 0.012
        start = np.array([x, y, depth(x, y) * 0.5 + 0.002])
        along = nail - start
        across = np.cross(along, [0, 0, 1.0])
        across = across / np.linalg.norm(across) * width / 2
        steps = 6
        first = len(vertices)
        for k in range(steps + 1):
            p = start + along * k / steps
            vertices += [to_world(*(p - across)), to_world(*(p + across))]
        for k in range(steps):
            a = first + 2 * k
            face = [a, a + 1, a + 3, a + 2]
            faces.append(face)      # across, then up: facing out of the wall
    return vertices, faces


def build_room():
    """The wall (finer where the mask's shadow falls), a door frame at the
    left with the doorway's curtain beyond it, and the nail."""
    from mathutils import Vector
    from mathutils.geometry import delaunay_2d_cdt
    left, right, bottom, top = -0.62, 0.62, H - 0.46, H + 0.46
    trim_x0, trim_x1 = -0.40, -0.35
    points = [(left, bottom), (right, bottom), (right, top), (left, top),
              (trim_x0, bottom), (trim_x1, bottom), (trim_x1, top), (trim_x0, top)]
    for x in np.arange(-0.30, 0.33, 0.025):
        for z in np.arange(H - 0.20, H + 0.24, 0.025):
            points.append((float(x), float(z)))
    for x in np.arange(-0.33, 0.62, 0.10):
        for z in np.arange(bottom + 0.1, top, 0.10):
            if not (-0.31 < x < 0.34 and H - 0.21 < z < H + 0.25):
                points.append((float(x), float(z)))
    edges = [(0, 1), (1, 2), (2, 3), (3, 0), (4, 7), (5, 6)]
    out, _, triangles, _, _, _ = delaunay_2d_cdt([Vector(p) for p in points], edges, [], 0, 1e-9)
    xz = [(p.x, p.y) for p in out]
    vertices = [(x, WALL_Y, z) for x, z in xz]
    parts = []
    for t in triangles:
        mx = np.mean([xz[k][0] for k in t])
        parts.append("doorway" if mx < trim_x0 else "trim" if mx < trim_x1 else "wall")
    # the nail: a little box standing out of the wall
    nx, nz = NAIL[0], H + NAIL[1]
    s = 0.002
    first = len(vertices)
    for dy in (WALL_Y, -NAIL_OUT):
        vertices += [(nx - s, dy, nz - s), (nx + s, dy, nz - s), (nx + s, dy, nz + s), (nx - s, dy, nz + s)]
    box = [[4, 5, 6, 7], [0, 1, 5, 4], [1, 2, 6, 5], [2, 3, 7, 6], [3, 0, 4, 7]]
    faces = [list(t) for t in triangles] + [[first + i for i in f] for f in box]
    parts += ["nail"] * len(box)
    return vertices, faces, parts


def main():
    scene, lamp, hanger = setup_scene()
    glass_bake = bake_material("glass", PLASTIC, alpha=0.25)
    paint_bake = bake_material("paint", srgb("808080"))
    mask, xy, parts = build_mask(glass_bake, paint_bake)

    string_vertices, string_faces = build_elastic()
    string_bake = bake_material("string", STRING)
    string = new_object("elastic", string_vertices, string_faces, [string_bake], [0] * len(string_faces), False)

    room_vertices, room_faces, room_parts = build_room()
    room_names = ["wall", "trim", "doorway", "nail"]
    room_albedo = {"wall": WALL, "trim": TRIM, "doorway": DOORWAY, "nail": NAIL_COLOUR}
    room_bakes = [bake_material(n, room_albedo[n]) for n in room_names]
    room = new_object("room", room_vertices, room_faces, room_bakes, [room_names.index(p) for p in room_parts],
                      False)
    print("triangles: mask", len(mask.data.polygons), "elastic", 2 * len(string_faces), "room",
          sum(len(p.vertices) - 2 for p in room.data.polygons))

    objects = [mask, string, room]
    bpy.ops.object.select_all(action="DESELECT")
    for obj in objects:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = room
    bpy.ops.object.bake(type="DIFFUSE", pass_filter={"DIRECT", "INDIRECT"}, target="VERTEX_COLORS")

    # Everything's light against the wall's typical light, near the mask.
    light = {obj.name: loop_colours(obj)[:, :3] for obj in objects}
    typical = float(np.median(luminance(light["room"])))

    # The room and the elastic: their colour at their light.
    for obj, albedo_of in ((room, lambda f: room_albedo[room_names[f.material_index]]),
                           (string, lambda f: STRING)):
        colours = np.ones((len(obj.data.loops), 4))
        for f in obj.data.polygons:
            for li in f.loop_indices:
                colours[li, :3] = np.clip(albedo_of(f) * light[obj.name][li] / typical * 0.95, 0, 1)
        set_loop_colours(obj, colours)

    # The mask. The paint: its colour at its light, and a gloss where the
    # lamp shows in it. The glass: white at its light, clearer where it
    # faces the camera and less where it turns away (as plastic is), a
    # highlight where the lamp shows, and pink at the blush.
    eye = np.array(CAMERA)
    lamp_at = np.array(lamp.location)
    colours = np.ones((len(mask.data.loops), 4))
    for f in mask.data.polygons:
        part = parts[f.index]
        for li in f.loop_indices:
            vi = mask.data.loops[li].vertex_index
            x, y = xy[vi]
            n_local = normal(x, y)
            n = np.array([n_local[0], -n_local[2], n_local[1]])
            p = np.array(to_world(x, y, depth(x, y)))
            v = (eye - p) / np.linalg.norm(eye - p)
            to_lamp = (lamp_at - p) / np.linalg.norm(lamp_at - p)
            half = (v + to_lamp) / np.linalg.norm(v + to_lamp)
            facing = abs(float(n @ v))
            gloss = max(0.0, float(n @ half)) ** 40
            lit = light["mask"][li] / typical
            if part == "glass":
                blush = max(math.exp(-((x - cx) ** 2 + (y - cy) ** 2) / BLUSH_RADIUS ** 2)
                            for cx, cy in BLUSH_CENTRES)
                colour = PLASTIC * (1 - blush) + BLUSH * blush
                colours[li, :3] = np.clip(colour * lit * 0.95 + 0.7 * gloss, 0, 1)
                colours[li, 3] = min(1.0, 0.16 + 0.55 * (1 - facing) ** 2.5 + 0.45 * blush + 0.5 * gloss)
            else:
                colours[li, :3] = np.clip(PAINT[part] * lit * 0.95 + 0.55 * gloss, 0, 1)
    set_loop_colours(mask, colours)

    # The materials to export: glass, and plain (the vertex colours carry
    # the rest).
    mask.data.materials.clear()
    mask.data.materials.append(export_material("glass", GLASS_ALPHA))
    paint = export_material("paint")
    for _ in PAINT:
        mask.data.materials.append(paint)
    for obj in (string, room):
        obj.data.materials.clear()
        obj.data.materials.append(export_material("plain"))
        for polygon in obj.data.polygons:
            polygon.material_index = 0

    # The mask and its elastic swing on the nail.
    for obj in (mask, string):
        obj.parent = hanger
        obj.matrix_parent_inverse = hanger.matrix_world.inverted()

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
