"""Home Invaders, the title screen as a shot: a corner of the living room
from floor height, a wide lens, one of them right up at the camera with
the controller, the rest of the room behind, the TV at the far end.
Rendered like 1998 (see render.py). Writes corner-raw.png; the logo and
PRESS START go on after (stamp.py)."""

import math
import sys
from pathlib import Path

import bpy  # first: bmesh comes with it
import bmesh

ART = Path(__file__).resolve().parents[2]
FONT = ART / "fonts" / "Bungee-Regular.ttf"
BUILD = ART / "build" / "rendered"
BUILD.mkdir(parents=True, exist_ok=True)
OUT = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else str(BUILD / "corner-raw.png")
INVADER = [".....X.....", "....XXX....", "..XXXXXXX..", ".XXXXXXXXX.",
           "XX.XX.XX.XX", "XXXXXXXXXXX", ".XXXXXXXXX.", ".X.X...X.X."]


def lin(hexcode):
    c = [int(hexcode[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    return tuple(x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c)


bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene

# --- The renderer: 1998, not 2026 ------------------------------------------

scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.samples = 256
scene.cycles.use_denoising = False
scene.cycles.max_bounces = 4
scene.cycles.diffuse_bounces = 0
scene.cycles.glossy_bounces = 1
scene.cycles.transmission_bounces = 0
scene.cycles.volume_bounces = 0
scene.cycles.caustics_reflective = False
scene.cycles.caustics_refractive = False
scene.render.threads_mode = "FIXED"
scene.render.threads = 2
scene.render.resolution_x, scene.render.resolution_y = 320, 240
scene.render.resolution_percentage = 100
scene.view_settings.view_transform = "Standard"
scene.view_settings.look = "None"

world = bpy.data.worlds.new("world")
scene.world = world
world.node_tree.nodes["Background"].inputs[0].default_value = (*lin("#0E0A12"), 1)
world.node_tree.nodes["Background"].inputs[1].default_value = 0.5

# --- Materials -------------------------------------------------------------

MATS = {}


def mat(name, colour, rough=0.6, metal=0.0, emit=None, strength=1.0, image=None):
    m = bpy.data.materials.new(name)
    nodes = m.node_tree.nodes
    b = nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*lin(colour), 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if emit:
        b.inputs["Emission Color"].default_value = (*lin(emit), 1)
        b.inputs["Emission Strength"].default_value = strength
    if image:
        tex = nodes.new("ShaderNodeTexImage")
        tex.image = bpy.data.images.load(str(image))
        tex.interpolation = "Closest"
        m.node_tree.links.new(tex.outputs["Color"], b.inputs["Emission Color"])
        m.node_tree.links.new(tex.outputs["Color"], b.inputs["Base Color"])
        b.inputs["Emission Strength"].default_value = strength
    MATS[name] = m
    return m


mat("wall", "#C77A4A", 0.9)
mat("wall2", "#B26A40", 0.9)
mat("wallR", "#B86E44", 0.9)
mat("wallR2", "#A5603A", 0.9)
mat("trim", "#6E3A26", 0.5)
mat("floor", "#6A3C26", 0.8)
mat("floor2", "#61371F", 0.8)
for n in ("floor", "floor2"):                    # a waxed floor, not a mirror: less sparkle
    MATS[n].node_tree.nodes["Principled BSDF"].inputs["Specular IOR Level"].default_value = 0.15
mat("ceiling", "#5A3A2C", 1.0)
mat("rug", "#345C78", 0.95)
mat("rug_edge", "#E8D6AA", 0.95)
mat("sofa", "#8E3D4A", 0.85)
mat("cushion", "#D6A056", 0.8)
mat("wood", "#784828", 0.35)
mat("tv", "#3A3A44", 0.3)
mat("pad", "#9A9AA6", 0.3)
mat("pad_dark", "#5A5A66", 0.3)
mat("button", "#E8338A", 0.2)
mat("console", "#55555F", 0.3)
mat("cord", "#24242B", 0.5)
mat("night", "#101234", 1.0, emit="#141848", strength=1.0)
mat("star", "#FFE9A8", 1.0, emit="#FFE9A8", strength=6.0)
mat("moon", "#FFF4D6", 1.0, emit="#FFF4D6", strength=3.0)
mat("shade", "#FFC94D", 0.7, emit="#FFC94D", strength=1.4)
mat("pole", "#3C2418", 0.4)
mat("frame", "#D6AA50", 0.2, metal=1.0)
mat("frame_in", "#ECDEC4", 0.9)
mat("screen", "#1B3D7A", 0.1, image=BUILD / "screen.png", strength=2.4)
mat("eyes", "#14101A", 0.2)
mat("table", "#8A5634", 0.3)
mat("can", "#D8342C", 0.15, metal=0.6)
mat("can_top", "#C8C8D0", 0.2, metal=1.0)
mat("bowl", "#EDE3CF", 0.25)
mat("popcorn", "#FFF3C8", 0.9)
mat("cart", "#7A7A86", 0.35)
mat("label_a", "#2B5BD7", 0.5)
mat("label_b", "#3BA55C", 0.5)
mat("label_c", "#E8338A", 0.5)
INV_COLOURS = {"pink": "#E8338A", "green": "#56E39F", "blue": "#5AA9FF", "purple": "#B06CFF", "yellow": "#FFC94D"}
for n, c in INV_COLOURS.items():
    mat(n, c, 0.25, emit=c, strength=0.12)   # shiny toy plastic, a little glow of their own

# --- Building blocks ---------------------------------------------------------


def box(name, m, x0, x1, y0, y1, z0, z1, bevel=0.0):
    bpy.ops.mesh.primitive_cube_add(size=1, location=((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2))
    o = bpy.context.object
    o.name = name
    o.scale = (x1 - x0, y1 - y0, z1 - z0)
    bpy.ops.object.transform_apply(scale=True)
    if bevel:
        mod = o.modifiers.new("bevel", "BEVEL")
        mod.width = bevel
        mod.segments = 2
    o.data.materials.append(MATS[m])
    return o


def invader(name, colour, loc, facing=0.0, voxel=0.11, tilt=0.0):
    """One of them in voxels, built about its own feet: the 11x8 grid a
    voxel deep, its eyes dark and set back. facing: degrees about z (0
    faces -y); tilt: degrees about its own x (forward, positive)."""
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    for j, row in enumerate(INVADER):
        for i, c in enumerate(row):
            cx, cz = (i - 5) * voxel, (7 - j) * voxel + voxel / 2
            if c == "X":
                r = bmesh.ops.create_cube(bm, size=voxel)
                bmesh.ops.translate(bm, verts=r["verts"], vec=(cx, 0, cz))
            elif j == 4:
                r = bmesh.ops.create_cube(bm, size=voxel)
                bmesh.ops.scale(bm, verts=r["verts"], vec=(1, 0.5, 1))
                bmesh.ops.translate(bm, verts=r["verts"], vec=(cx, voxel * 0.25, cz))
                for f in {f for v in r["verts"] for f in v.link_faces}:
                    f.material_index = 1
    bm.to_mesh(me)
    o = bpy.data.objects.new(name, me)
    scene.collection.objects.link(o)
    o.data.materials.append(MATS[colour])
    o.data.materials.append(MATS["eyes"])
    o.location = loc
    o.rotation_euler = (math.radians(tilt), 0, math.radians(facing))
    return o


# --- The room: a corner, the back wall and the right ----------------------------

BACK, RIGHT = 3.0, 5.0
for k in range(-24, 12):
    box(f"stripe{k}", "wall" if k % 2 else "wall2", k * 0.45, (k + 1) * 0.45, BACK, BACK + 0.05, 0, 6)
for k in range(-16, 7):
    box(f"rstripe{k}", "wallR" if k % 2 else "wallR2", RIGHT, RIGHT + 0.05, k * 0.45, (k + 1) * 0.45, 0, 6)
box("ceiling", "ceiling", -11, RIGHT, -8, BACK, 6.0, 6.1)
box("cornice", "trim", -11, RIGHT, BACK - 0.08, BACK, 5.85, 6.0)
box("rcornice", "trim", RIGHT - 0.08, RIGHT, -8, BACK, 5.85, 6.0)
box("skirting", "trim", -11, RIGHT, BACK - 0.06, BACK, 0, 0.3)
box("rskirting", "trim", RIGHT - 0.06, RIGHT, -8, BACK, 0, 0.3)
for k in range(-18, 6):
    box(f"board{k}", "floor" if k % 2 else "floor2", -11, RIGHT, k * 0.5, min((k + 1) * 0.5, BACK), -0.05, 0)
bpy.ops.mesh.primitive_cylinder_add(vertices=48, radius=1, depth=0.03, location=(-0.9, -1.4, 0.015))
o = bpy.context.object
o.scale = (2.9, 1.9, 1)
o.data.materials.append(MATS["rug_edge"])
bpy.ops.mesh.primitive_cylinder_add(vertices=48, radius=1, depth=0.035, location=(-0.9, -1.4, 0.02))
o = bpy.context.object
o.scale = (2.75, 1.77, 1)
o.data.materials.append(MATS["rug"])

# The window, on the right wall, the night in it, and one coming in
WX = RIGHT
box("win_f", "trim", WX - 0.12, WX, -2.6, -2.4, 1.3, 3.6)
box("win_b", "trim", WX - 0.12, WX, -0.2, 0.0, 1.3, 3.6)
box("win_t", "trim", WX - 0.12, WX, -2.6, 0.0, 3.4, 3.6)
box("win_m", "trim", WX - 0.1, WX, -1.37, -1.23, 1.3, 3.6)
box("win_h", "trim", WX - 0.1, WX, -2.6, 0.0, 2.4, 2.52)
box("sill", "trim", WX - 0.45, WX, -2.8, 0.2, 1.18, 1.32, bevel=0.02)
box("night", "night", WX - 0.02, WX - 0.01, -2.4, -0.2, 1.32, 3.4)
for (sy, sz) in ((-2.2, 3.1), (-1.8, 2.8), (-0.6, 3.2), (-0.9, 1.9), (-2.0, 1.7), (-0.4, 1.6)):
    box(f"star{sy}", "star", WX - 0.03, WX - 0.02, sy, sy + 0.04, sz, sz + 0.04)
bpy.ops.mesh.primitive_cylinder_add(vertices=24, radius=0.2, depth=0.01, location=(WX - 0.03, -0.7, 2.95),
                                    rotation=(0, math.pi / 2, 0))
bpy.context.object.data.materials.append(MATS["moon"])
invader("green", "green", (WX - 0.32, -1.3, 1.32), facing=-90)

# The picture on the back wall: a portrait of one of them
box("frame", "frame", -1.2, -0.2, BACK - 0.06, BACK, 2.3, 3.1, bevel=0.02)
box("frame_in", "frame_in", -1.1, -0.3, BACK - 0.07, BACK - 0.06, 2.4, 3.0)
invader("portrait", "blue", (-0.7, BACK - 0.1, 2.5), voxel=0.045)

# The sofa against the back wall
box("sofa_back", "sofa", -2.4, 1.6, 1.8, 2.4, 0.3, 1.7, bevel=0.08)
box("sofa_seat", "sofa", -2.2, 1.4, 1.0, 2.1, 0.3, 0.78, bevel=0.08)
box("arm_l", "sofa", -2.75, -2.15, 0.95, 2.4, 0.3, 1.12, bevel=0.1)
box("arm_r", "sofa", 1.35, 1.95, 0.95, 2.4, 0.3, 1.12, bevel=0.1)
box("sofa_base", "wood", -2.7, 1.9, 1.05, 2.35, 0.0, 0.32)
box("cushion", "cushion", -1.9, -1.15, 1.55, 1.75, 0.78, 1.42, bevel=0.06)
invader("sofa_one", "blue", (0.5, 1.5, 0.78), facing=-15, voxel=0.08)

# The lamp, between the sofa and the TV
bpy.ops.mesh.primitive_cylinder_add(vertices=16, radius=0.035, depth=2.3, location=(2.4, 2.5, 1.15))
bpy.context.object.data.materials.append(MATS["pole"])
bpy.ops.mesh.primitive_cone_add(vertices=24, radius1=0.42, radius2=0.25, depth=0.45, location=(2.4, 2.5, 2.45))
bpy.context.object.data.materials.append(MATS["shade"])

# The TV in the corner, turned to the room, and one climbing out of it
tv_o = (3.9, 1.9)
cab = box("cabinet", "wood", -1.0, 1.0, -0.45, 0.45, 0.0, 0.85, bevel=0.03)
tvb = box("tv", "tv", -0.85, 0.85, -0.45, 0.4, 0.85, 2.15, bevel=0.06)
bpy.ops.mesh.primitive_plane_add(size=1, location=(-0.05, -0.47, 1.5), rotation=(math.pi / 2, 0, 0))
scr = bpy.context.object
scr.scale = (1.3, 1.05, 1)
scr.data.materials.append(MATS["screen"])
con = box("console", "console", -0.6, 0.1, -0.85, -0.5, 0.0, 0.14, bevel=0.02)
climber = invader("climber", "purple", (0.1, -0.75, 0.9), voxel=0.09, tilt=18)
for o in (cab, tvb, scr, con, climber):          # the TV corner, bigger, turned 40 degrees toward the camera
    o.scale = (1.3, 1.3, 1.3)
    o.location = (o.location.x * 1.3, o.location.y * 1.3, o.location.z * 1.3)
    px_, py_ = o.location.x, o.location.y
    a = math.radians(-40)
    o.location.x = tv_o[0] + px_ * math.cos(a) - py_ * math.sin(a)
    o.location.y = tv_o[1] + px_ * math.sin(a) + py_ * math.cos(a)
    o.rotation_euler.z += a

# The one right at the camera, with the controller
hero = invader("hero", "pink", (-2.33, -1.94, 0.0), facing=-40, voxel=0.11)
pad_c = (-2.52, -2.17, 0.3)
pad = box("pad", "pad", -0.3, 0.3, -0.09, 0.09, -0.05, 0.05, bevel=0.03)
gl = box("grip_l", "pad", -0.32, -0.16, -0.08, 0.08, -0.22, -0.02, bevel=0.03)
gr = box("grip_r", "pad", 0.16, 0.32, -0.08, 0.08, -0.22, -0.02, bevel=0.03)
dp = box("dpad", "pad_dark", -0.22, -0.12, -0.11, -0.08, -0.02, 0.03)
b1 = box("button", "button", 0.12, 0.2, -0.11, -0.08, -0.01, 0.04)
for o in (pad, gl, gr, dp, b1):
    o.location = (o.location.x + pad_c[0], o.location.y + pad_c[1], o.location.z + pad_c[2])
    o.rotation_euler.z = math.radians(-40)
    rel = (o.location.x - pad_c[0], o.location.y - pad_c[1])
    a = math.radians(-40)
    o.location.x = pad_c[0] + rel[0] * math.cos(a) - rel[1] * math.sin(a)
    o.location.y = pad_c[1] + rel[0] * math.sin(a) + rel[1] * math.cos(a)
curve = bpy.data.curves.new("cord", "CURVE")
curve.dimensions = "3D"
curve.bevel_depth = 0.012
sp = curve.splines.new("POLY")
pts = [(-2.3, -2.05, 0.25), (-1.7, -1.7, 0.02), (0.2, -1.0, 0.02), (2.0, -0.1, 0.02), (3.1, 0.9, 0.05)]
sp.points.add(len(pts) - 1)
for p, xyz in zip(sp.points, pts):
    p.co = (*xyz, 1)
cord = bpy.data.objects.new("cord", curve)
scene.collection.objects.link(cord)
cord.data.materials.append(MATS["cord"])

# --- The foreground: right up at the lens --------------------------------------------

F = (math.sin(math.radians(40)), math.cos(math.radians(40)))      # the camera's forward, on the floor
R = (math.cos(math.radians(40)), -math.sin(math.radians(40)))     # and its right


def near(ahead, right):
    """A point on the floor, ahead of the camera and to its right."""
    return (CAM[0] + ahead * F[0] + right * R[0], CAM[1] + ahead * F[1] + right * R[1])


def placed(objs, at, turn=-40.0):
    """Objects built about (0, 0), turned and put at a point."""
    a = math.radians(turn)
    for o in objs:
        x, y = o.location.x, o.location.y
        o.location.x = at[0] + x * math.cos(a) - y * math.sin(a)
        o.location.y = at[1] + x * math.sin(a) + y * math.cos(a)
        o.rotation_euler.z += a


CAM = (-3.0, -3.6)
tx, ty = near(1.35, 1.25)
table = [box("table_top", "table", -0.55, 0.55, -0.35, 0.35, 0.42, 0.48, bevel=0.02)]
for lx, ly in ((-0.48, -0.28), (0.48, -0.28), (-0.48, 0.28), (0.48, 0.28)):
    table.append(box(f"leg{lx}{ly}", "table", lx - 0.03, lx + 0.03, ly - 0.03, ly + 0.03, 0.0, 0.42))
bpy.ops.mesh.primitive_cylinder_add(vertices=20, radius=0.055, depth=0.2, location=(0.25, 0.05, 0.58))
can = bpy.context.object
can.data.materials.append(MATS["can"])
bpy.ops.mesh.primitive_cylinder_add(vertices=20, radius=0.05, depth=0.01, location=(0.25, 0.05, 0.685))
can_top = bpy.context.object
can_top.data.materials.append(MATS["can_top"])
bpy.ops.mesh.primitive_cone_add(vertices=24, radius1=0.08, radius2=0.17, depth=0.11, end_fill_type="NOTHING",
                                location=(-0.05, 0.08, 0.56), rotation=(math.radians(-62), 0, math.radians(25)))
bowl = bpy.context.object                     # tipped over, its mouth to the camera
bowl.data.materials.append(MATS["bowl"])
bowl.modifiers.new("solid", "SOLIDIFY").thickness = 0.012
table += [can, can_top, bowl]
for k, (px_, py_) in enumerate(((-0.12, -0.12), (-0.02, -0.18), (0.08, -0.1), (-0.24, -0.06), (0.15, -0.2),
                                (-0.3, -0.2), (0.3, -0.08), (-0.4, 0.0), (0.02, -0.28))):
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=0.03, location=(px_, py_, 0.5))
    bpy.context.object.data.materials.append(MATS["popcorn"])
    table.append(bpy.context.object)
table.append(invader("snacker", "yellow", (0.05, -0.2, 0.48), facing=10, voxel=0.03))
placed(table, (tx, ty))

cx, cy = near(1.15, -0.95)
carts = []
for k, (lab, dz, rot) in enumerate((("label_a", 0.0, 0), ("label_b", 0.07, 12), ("label_c", 0.14, -7))):
    c = box(f"cart{k}", "cart", -0.17, 0.17, -0.06, 0.06, dz, dz + 0.065, bevel=0.01)
    c.rotation_euler = (math.radians(90), 0, math.radians(rot))
    c.location = (0, 0, dz + 0.03)
    l_ = box(f"label{k}", lab, -0.13, 0.13, -0.002, 0.002, -0.08, 0.08)
    l_.rotation_euler = (0, 0, math.radians(rot))
    l_.location = (-0.07 * math.sin(math.radians(rot)), -0.035 * math.cos(math.radians(rot)) - 0.033, dz + 0.03)
    carts += [c, l_]
placed(carts, (cx, cy), turn=-25)

# --- Lights ---------------------------------------------------------------------


def light(name, loc, colour, power):
    data = bpy.data.lights.new(name, "POINT")
    data.color = lin(colour)
    data.energy = power
    data.shadow_soft_size = 0.0
    o = bpy.data.objects.new(name, data)
    o.location = loc
    scene.collection.objects.link(o)


light("key", (-5.0, -6.0, 5.5), "#FFF1DC", 2200)
light("lamp", (2.4, 2.3, 2.35), "#FFB45A", 300)
light("tv_glow", (3.2, 0.9, 1.4), "#5AA9FF", 220)
light("moonlight", (4.6, -1.3, 2.6), "#7A8CFF", 60)
light("hero_rim", (-1.4, -1.1, 1.6), "#FF9FD0", 40)

# --- The camera: on the floor, a wide lens, looking into the corner -----------------

cam = bpy.data.cameras.new("camera")
cam.lens = 17
cam_o = bpy.data.objects.new("camera", cam)
cam_o.location = (-3.0, -3.6, 0.5)
cam_o.rotation_euler = (math.radians(94), 0, math.radians(-40))
scene.collection.objects.link(cam_o)
scene.camera = cam_o

scene.render.filepath = OUT
bpy.ops.render.render(write_still=True)
print("wrote", OUT)
