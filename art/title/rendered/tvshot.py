"""Home Invaders, the title screen as a shot down the room: the TV close
on the right, pouring them out across the room toward the sofa on the
left, one of them in front with the controller, from floor height with a
wide lens. Rendered like 1998 (see render.py). Writes tvshot-raw.png;
the logo and PRESS START go on after (stamp.py)."""
import math
import sys
from pathlib import Path

import bpy  # first: bmesh comes with it
import bmesh

ART = Path(__file__).resolve().parents[2]
FONT = ART / "fonts" / "Bungee-Regular.ttf"
BUILD = ART / "build" / "rendered"
BUILD.mkdir(parents=True, exist_ok=True)
OUT = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else str(BUILD / "tvshot-raw.png")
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


def placed(objs, at, turn):
    """Objects built about (0, 0), turned (degrees about z) and put at a point."""
    a = math.radians(turn)
    for o in objs:
        x, y = o.location.x, o.location.y
        o.location.x = at[0] + x * math.cos(a) - y * math.sin(a)
        o.location.y = at[1] + x * math.sin(a) + y * math.cos(a)
        o.rotation_euler.z += a


# --- The room: looking down it, the back wall far, a wall each side -------------------

BACK, LEFT, RIGHTW = 4.5, -4.6, 4.6
mat("ceiling", "#5A3A2C", 1.0)
for k in range(-12, 12):
    box(f"stripe{k}", "wall" if k % 2 else "wall2", k * 0.45, (k + 1) * 0.45, BACK, BACK + 0.05, 0, 5)
for k in range(-14, 11):
    box(f"lstripe{k}", "wallR" if k % 2 else "wallR2", LEFT - 0.05, LEFT, k * 0.45, (k + 1) * 0.45, 0, 5)
    box(f"rstripe{k}", "wallR" if k % 2 else "wallR2", RIGHTW, RIGHTW + 0.05, k * 0.45, (k + 1) * 0.45, 0, 5)
box("ceiling", "ceiling", LEFT, RIGHTW, -7, BACK, 5.0, 5.1)
for name, (x0, x1, y0, y1) in {"skb": (LEFT, RIGHTW, BACK - 0.06, BACK), "skl": (LEFT, LEFT + 0.06, -7, BACK),
                               "skr": (RIGHTW - 0.06, RIGHTW, -7, BACK)}.items():
    box(name, "trim", x0, x1, y0, y1, 0, 0.3)
for k in range(-14, 9):
    box(f"board{k}", "floor" if k % 2 else "floor2", LEFT, RIGHTW, k * 0.5, min((k + 1) * 0.5, BACK), -0.05, 0)
for n in ("floor", "floor2"):
    MATS[n].node_tree.nodes["Principled BSDF"].inputs["Specular IOR Level"].default_value = 0.15
bpy.ops.mesh.primitive_cylinder_add(vertices=48, radius=1, depth=0.03, location=(-0.3, -0.6, 0.015))
o = bpy.context.object
o.scale = (2.6, 2.3, 1)
o.data.materials.append(MATS["rug_edge"])
bpy.ops.mesh.primitive_cylinder_add(vertices=48, radius=1, depth=0.035, location=(-0.3, -0.6, 0.02))
o = bpy.context.object
o.scale = (2.45, 2.15, 1)
o.data.materials.append(MATS["rug"])

# The window on the back wall, the night, and one at it
box("win_l", "trim", -0.2, 0.0, BACK - 0.12, BACK, 1.3, 3.5)
box("win_r", "trim", 2.0, 2.2, BACK - 0.12, BACK, 1.3, 3.5)
box("win_t", "trim", -0.2, 2.2, BACK - 0.12, BACK, 3.3, 3.5)
box("win_m", "trim", 0.93, 1.07, BACK - 0.1, BACK, 1.3, 3.5)
box("win_h", "trim", -0.2, 2.2, BACK - 0.1, BACK, 2.3, 2.42)
box("sill", "trim", -0.4, 2.4, BACK - 0.45, BACK, 1.18, 1.32, bevel=0.02)
box("night", "night", 0.0, 2.0, BACK - 0.02, BACK - 0.01, 1.32, 3.3)
for (sx, sz) in ((0.2, 3.0), (0.6, 2.7), (1.7, 3.1), (1.4, 1.9), (0.3, 1.7), (1.8, 1.6)):
    box(f"star{sx}", "star", sx, sx + 0.04, BACK - 0.03, BACK - 0.02, sz, sz + 0.04)
bpy.ops.mesh.primitive_cylinder_add(vertices=24, radius=0.2, depth=0.01, location=(1.5, BACK - 0.03, 2.85),
                                    rotation=(math.pi / 2, 0, 0))
bpy.context.object.data.materials.append(MATS["moon"])
invader("green", "green", (0.55, BACK - 0.3, 1.32), facing=0, voxel=0.1)

# The picture on the left wall: a portrait of one of them
fr = [box("frame", "frame", -0.5, 0.5, -0.03, 0.03, 2.3, 3.1, bevel=0.02),
      box("frame_in", "frame_in", -0.4, 0.4, -0.04, -0.03, 2.4, 3.0)]
fr.append(invader("portrait", "blue", (0.0, -0.06, 2.5), voxel=0.045))
placed(fr, (LEFT + 0.04, 1.6), turn=-90)

# The sofa on the left, facing the TV across the room
sofa = [box("sofa_back", "sofa", -2.0, 2.0, 0.3, 0.9, 0.3, 1.7, bevel=0.08),
        box("sofa_seat", "sofa", -1.8, 1.8, -0.5, 0.6, 0.3, 0.78, bevel=0.08),
        box("arm_l", "sofa", -2.35, -1.75, -0.55, 0.9, 0.3, 1.12, bevel=0.1),
        box("arm_r", "sofa", 1.75, 2.35, -0.55, 0.9, 0.3, 1.12, bevel=0.1),
        box("sofa_base", "wood", -2.3, 2.3, -0.45, 0.85, 0.0, 0.32),
        box("cushion", "cushion", 1.0, 1.7, 0.15, 0.35, 0.78, 1.4, bevel=0.06)]
sofa.append(invader("sofa_one", "blue", (-0.6, 0.0, 0.78), facing=0, voxel=0.08))
placed(sofa, (-3.4, 0.9), turn=-90)           # its front toward +x, the TV

# The lamp, behind the sofa's far end
bpy.ops.mesh.primitive_cylinder_add(vertices=16, radius=0.035, depth=2.3, location=(-3.9, 3.4, 1.15))
bpy.context.object.data.materials.append(MATS["pole"])
bpy.ops.mesh.primitive_cone_add(vertices=24, radius1=0.42, radius2=0.25, depth=0.45, location=(-3.9, 3.4, 2.45))
bpy.context.object.data.materials.append(MATS["shade"])

# The TV, close on the right, turned to the sofa, and them pouring out of it
tv = [box("cabinet", "wood", -1.0, 1.0, -0.45, 0.45, 0.0, 0.85, bevel=0.03),
      box("tv", "tv", -0.85, 0.85, -0.45, 0.4, 0.85, 2.15, bevel=0.06)]
bpy.ops.mesh.primitive_plane_add(size=1, location=(-0.05, -0.47, 1.5), rotation=(math.pi / 2, 0, 0))
scr = bpy.context.object
scr.scale = (1.3, 1.05, 1)
scr.data.materials.append(MATS["screen"])
tv.append(scr)
for o in tv:
    o.scale = (1.25, 1.25, 1.25)
    o.location = (o.location.x * 1.25, o.location.y * 1.25, o.location.z * 1.25)
placed(tv, (2.7, -0.6), turn=-65)
# out of the screen, across the room, toward the sofa: in the air, tumbling
for name, colour, at, z, vox, face, tilt in (
        ("out1", "purple", (1.55, -0.95), 1.55, 0.08, 20, 25),
        ("out2", "green", (0.75, -0.35), 1.95, 0.07, -15, -20),
        ("out3", "purple", (-0.05, 0.2), 1.6, 0.06, 35, 15),
        ("out4", "yellow", (-0.9, 0.55), 2.15, 0.05, -25, -30),
        ("out5", "green", (1.0, -1.4), 0.9, 0.06, -5, 40)):
    invader(name, colour, (at[0], at[1], z), facing=face, voxel=vox, tilt=tilt)
con = [box("console", "console", -0.4, 0.4, -0.25, 0.25, 0.0, 0.16, bevel=0.02),
       box("console_slot", "pad_dark", -0.25, 0.25, -0.1, 0.1, 0.16, 0.19)]
placed(con, (1.65, -2.1), turn=-20)

# The one in front, with the controller
hero = invader("hero", "pink", (-0.75, -2.6, 0.0), facing=8, voxel=0.11)
pad_c = (-0.72, -2.86, 0.3)
pad = [box("pad", "pad", -0.3, 0.3, -0.09, 0.09, -0.05, 0.05, bevel=0.03),
       box("grip_l", "pad", -0.32, -0.16, -0.08, 0.08, -0.22, -0.02, bevel=0.03),
       box("grip_r", "pad", 0.16, 0.32, -0.08, 0.08, -0.22, -0.02, bevel=0.03),
       box("dpad", "pad_dark", -0.22, -0.12, -0.11, -0.08, -0.02, 0.03),
       box("button", "button", 0.12, 0.2, -0.11, -0.08, -0.01, 0.04)]
for o in pad:
    o.location.z += pad_c[2]
placed(pad, pad_c[:2], turn=8)
curve = bpy.data.curves.new("cord", "CURVE")
curve.dimensions = "3D"
curve.bevel_depth = 0.012
sp = curve.splines.new("POLY")
pts = [(-0.55, -2.8, 0.25), (-0.2, -2.6, 0.02), (0.6, -2.5, 0.02), (1.3, -2.25, 0.02), (1.5, -2.15, 0.08)]
sp.points.add(len(pts) - 1)
for p, xyz in zip(sp.points, pts):
    p.co = (*xyz, 1)
cord = bpy.data.objects.new("cord", curve)
scene.collection.objects.link(cord)
cord.data.materials.append(MATS["cord"])

# Right at the lens: the cartridges on the left, the bowl tipped on the right
carts = []
for k, (lab, dz, rot) in enumerate((("label_a", 0.0, 0), ("label_b", 0.07, 12), ("label_c", 0.14, -7))):
    c = box(f"cart{k}", "cart", -0.17, 0.17, -0.06, 0.06, dz, dz + 0.065, bevel=0.01)
    c.rotation_euler = (math.radians(90), 0, math.radians(rot))
    c.location = (0, 0, dz + 0.03)
    carts.append(c)
placed(carts, (-1.55, -3.85), turn=15)
bpy.ops.mesh.primitive_cone_add(vertices=24, radius1=0.08, radius2=0.17, depth=0.11, end_fill_type="NOTHING",
                                location=(0.95, -3.55, 0.12), rotation=(math.radians(-70), 0, math.radians(-30)))
bowl = bpy.context.object
bowl.data.materials.append(MATS["bowl"])
bowl.modifiers.new("solid", "SOLIDIFY").thickness = 0.012
for (px_, py_) in ((0.8, -3.65), (0.7, -3.55), (0.62, -3.7), (0.88, -3.75), (0.55, -3.6), (0.72, -3.82)):
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=0.03, location=(px_, py_, 0.03))
    bpy.context.object.data.materials.append(MATS["popcorn"])
invader("snacker", "yellow", (0.5, -3.5, 0.0), facing=-25, voxel=0.03)

# --- Lights: the TV is the show ----------------------------------------------------------


def light(name, loc, colour, power):
    data = bpy.data.lights.new(name, "POINT")
    data.color = lin(colour)
    data.energy = power
    data.shadow_soft_size = 0.0
    o = bpy.data.objects.new(name, data)
    o.location = loc
    scene.collection.objects.link(o)


light("key", (-2.5, -6.5, 4.5), "#FFF1DC", 2200)
light("fill", (0.5, -4.5, 2.2), "#FFE2C4", 380)          # the period's fill light, from by the camera
light("lamp", (-3.9, 3.2, 2.35), "#FFB45A", 260)
light("tv_glow", (1.9, -0.9, 1.6), "#8FA8FF", 420)
light("tv_purple", (1.2, -0.2, 2.2), "#B06CFF", 160)
light("moonlight", (1.0, 3.9, 2.6), "#7A8CFF", 50)
light("hero_rim", (0.4, -1.6, 1.5), "#FF9FD0", 50)

# --- The camera: on the floor, a wide lens, down the room --------------------------------

cam = bpy.data.cameras.new("camera")
cam.lens = 16
cam_o = bpy.data.objects.new("camera", cam)
cam_o.location = (-0.4, -5.2, 0.5)
cam_o.rotation_euler = (math.radians(93), 0, math.radians(-3))
scene.collection.objects.link(cam_o)
scene.camera = cam_o

scene.render.filepath = OUT
bpy.ops.render.render(write_still=True)
print("wrote", OUT)
