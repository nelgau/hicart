"""Home Invaders, the title screen's room, as a 1998 workstation would have
rendered it: a scene graph built in Python (Blender as a library), rendered
by Cycles behaving like a ray tracer of the time (no bounce light, hard
shadows, glossy plastic and a little chrome), at the N64's 320x240.
Writes render-raw.png; n64.py makes the cart's 16-bit version."""

import math
from pathlib import Path

import bpy  # first: bmesh comes with it
import bmesh

ART = Path(__file__).resolve().parents[2]
FONT = ART / "fonts" / "Bungee-Regular.ttf"
BUILD = ART / "build" / "rendered"
BUILD.mkdir(parents=True, exist_ok=True)
INVADER = [".....X.....", "....XXX....", "..XXXXXXX..", ".XXXXXXXXX.",
           "XX.XX.XX.XX", "XXXXXXXXXXX", ".XXXXXXXXX.", ".X.X...X.X."]


def lin(hexcode):
    """An sRGB colour, as the renderer's linear one."""
    c = [int(hexcode[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    return tuple(x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c)


bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene

# --- The renderer: 1998, not 2026 ------------------------------------------

scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.samples = 160
scene.cycles.use_denoising = False
scene.cycles.max_bounces = 4
scene.cycles.diffuse_bounces = 0          # no bounce light: only the lights light the room
scene.cycles.glossy_bounces = 1           # one reflection: the period's showpiece, no more
scene.cycles.transmission_bounces = 0
scene.cycles.volume_bounces = 0
scene.cycles.caustics_reflective = False
scene.cycles.caustics_refractive = False
scene.render.threads_mode = "FIXED"
scene.render.threads = 2
scene.render.resolution_x, scene.render.resolution_y = 320, 240
scene.render.resolution_percentage = 100
scene.render.film_transparent = False
scene.view_settings.view_transform = "Standard"   # straight colour, no filmic roll-off
scene.view_settings.look = "None"

world = bpy.data.worlds.new("world")
scene.world = world
world.use_nodes = True
world.node_tree.nodes["Background"].inputs[0].default_value = (*lin("#0E0A12"), 1)
world.node_tree.nodes["Background"].inputs[1].default_value = 0.4

# --- Materials ---------------------------------------------------------------

MATS = {}


def mat(name, colour, rough=0.6, metal=0.0, emit=None, strength=1.0, image=None):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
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
mat("trim", "#6E3A26", 0.5)
mat("floor", "#6A3C26", 0.55)
mat("floor2", "#61371F", 0.55)
mat("rug", "#345C78", 0.9)
mat("rug_edge", "#E8D6AA", 0.9)
mat("sofa", "#8E3D4A", 0.85)
mat("cushion", "#D6A056", 0.8)
mat("wood", "#784828", 0.35)
mat("tv", "#3A3A44", 0.3)
mat("pad", "#9A9AA6", 0.3)
mat("console", "#55555F", 0.3)
mat("night", "#101234", 1.0, emit="#141848", strength=1.0)
mat("star", "#FFE9A8", 1.0, emit="#FFE9A8", strength=6.0)
mat("moon", "#FFF4D6", 1.0, emit="#FFF4D6", strength=3.0)
mat("shade", "#FFC94D", 0.7, emit="#FFC94D", strength=1.4)
mat("pole", "#3C2418", 0.4)
mat("frame", "#D6AA50", 0.2, metal=1.0)
mat("frame_in", "#ECDEC4", 0.9)
mat("pot", "#B0603C", 0.6)
mat("plant", "#3C8C50", 0.7)
mat("soil", "#3C2418", 1.0)
mat("screen", "#1B3D7A", 0.1, image=BUILD / "screen.png", strength=2.2)
for n, c in (("pink", "#E8338A"), ("green", "#56E39F"), ("blue", "#5AA9FF"), ("purple", "#B06CFF")):
    mat(n, c, 0.25)                         # shiny plastic, like toys
mat("eyes", "#14101A", 0.2)
mat("logo_face", "#FFC94D", 0.22)
mat("logo_side", "#C4301A", 0.3)

# --- Building blocks ----------------------------------------------------------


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


def invader(name, colour, x, z, y, voxel=0.11, flip=False):
    """One of them in voxels: the 11x8 grid, a voxel deep, standing facing
    the camera, its feet at z, its left at x."""
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    for j, row in enumerate(INVADER):
        for i, c in enumerate(row):
            ii = 10 - i if flip else i
            cx, cz = x + ii * voxel, z + (7 - j) * voxel
            if c == "X":
                r = bmesh.ops.create_cube(bm, size=voxel)
                bmesh.ops.translate(bm, verts=r["verts"], vec=(cx + voxel / 2, y, cz + voxel / 2))
    bm.to_mesh(me)
    o = bpy.data.objects.new(name, me)
    scene.collection.objects.link(o)
    o.data.materials.append(MATS[colour])
    # eyes: dark, set back a little in the gaps
    for i in (2, 5, 8):
        ii = 10 - i if flip else i
        e = box(name + f"_eye{i}", "eyes", x + ii * voxel, x + (ii + 1) * voxel, y + 0.02, y + voxel / 2,
                z + 3 * voxel, z + 4 * voxel)
    return o


# --- The room -------------------------------------------------------------------

WALL_Y = 3.0
for k in range(-20, 20):                     # striped wallpaper, wall to wall, floor to ceiling
    box(f"stripe{k}", "wall" if k % 2 else "wall2", k * 0.45, (k + 1) * 0.45, WALL_Y, WALL_Y + 0.05, 0, 8.5)
box("skirting", "trim", -9, 9, WALL_Y - 0.06, WALL_Y, 0, 0.32)
for k in range(-16, 6):                      # floorboards, across the room
    box(f"board{k}", "floor" if k % 2 else "floor2", -9, 9, k * 0.5, min((k + 1) * 0.5, WALL_Y), -0.05, 0)
rug = bpy.ops.mesh.primitive_cylinder_add(vertices=48, radius=1, depth=0.03, location=(-0.2, -0.6, 0.015))
o = bpy.context.object
o.scale = (2.7, 1.25, 1)
o.data.materials.append(MATS["rug_edge"])
bpy.ops.mesh.primitive_cylinder_add(vertices=48, radius=1, depth=0.035, location=(-0.2, -0.6, 0.02))
o = bpy.context.object
o.scale = (2.55, 1.13, 1)
o.data.materials.append(MATS["rug"])

# The window, the night in it
box("win_l", "trim", -5.4, -5.2, WALL_Y - 0.12, WALL_Y, 1.4, 3.9)
box("win_r", "trim", -3.0, -2.8, WALL_Y - 0.12, WALL_Y, 1.4, 3.9)
box("win_t", "trim", -5.4, -2.8, WALL_Y - 0.12, WALL_Y, 3.7, 3.9)
box("win_m", "trim", -4.17, -4.03, WALL_Y - 0.1, WALL_Y, 1.4, 3.9)
box("win_h", "trim", -5.4, -2.8, WALL_Y - 0.1, WALL_Y, 2.6, 2.72)
box("sill", "trim", -5.6, -2.6, WALL_Y - 0.45, WALL_Y, 1.28, 1.42, bevel=0.02)
box("night", "night", -5.2, -3.0, WALL_Y - 0.02, WALL_Y - 0.01, 1.42, 3.7)
for (sx, sz) in ((-5.0, 3.4), (-4.5, 3.1), (-3.3, 3.5), (-3.6, 2.2), (-4.8, 2.0), (-3.2, 1.8)):
    box(f"star{sx}", "star", sx, sx + 0.04, WALL_Y - 0.03, WALL_Y - 0.02, sz, sz + 0.04)
bpy.ops.mesh.primitive_cylinder_add(vertices=24, radius=0.2, depth=0.01, location=(-3.55, WALL_Y - 0.03, 3.25),
                                    rotation=(math.pi / 2, 0, 0))
bpy.context.object.data.materials.append(MATS["moon"])
invader("green", "green", -4.6, 1.42, WALL_Y - 0.3)       # one, in at the window

# The picture: a portrait of one of them
box("frame", "frame", -2.1, -1.0, WALL_Y - 0.06, WALL_Y, 2.4, 3.3, bevel=0.02)
box("frame_in", "frame_in", -2.0, -1.1, WALL_Y - 0.07, WALL_Y - 0.06, 2.5, 3.2)
invader("portrait", "blue", -1.84, 2.62, WALL_Y - 0.1, voxel=0.05)

# The sofa, and the one playing
box("sofa_back", "sofa", -2.2, 2.0, 1.7, 2.3, 0.3, 1.75, bevel=0.08)
box("sofa_seat", "sofa", -2.0, 1.8, 0.9, 2.0, 0.3, 0.78, bevel=0.08)
box("arm_l", "sofa", -2.55, -1.95, 0.85, 2.3, 0.3, 1.15, bevel=0.1)
box("arm_r", "sofa", 1.75, 2.35, 0.85, 2.3, 0.3, 1.15, bevel=0.1)
box("sofa_base", "wood", -2.5, 2.3, 0.95, 2.25, 0.0, 0.32)
box("cushion", "cushion", -1.7, -0.95, 1.45, 1.65, 0.78, 1.45, bevel=0.06)
invader("pink", "pink", -0.35, 0.8, 1.35)
box("pad", "pad", -0.25, 0.55, 0.95, 1.15, 0.8, 0.88, bevel=0.03)

# The lamp
bpy.ops.mesh.primitive_cylinder_add(vertices=16, radius=0.035, depth=2.4, location=(2.9, 2.4, 1.2))
bpy.context.object.data.materials.append(MATS["pole"])
bpy.ops.mesh.primitive_cone_add(vertices=24, radius1=0.42, radius2=0.25, depth=0.45, location=(2.9, 2.4, 2.55))
bpy.context.object.data.materials.append(MATS["shade"])

# The TV on its cabinet, the console, the one peeking over
box("cabinet", "wood", 3.4, 5.6, 1.6, 2.5, 0.0, 0.85, bevel=0.03)
box("console", "console", 3.7, 4.5, 1.5, 1.9, 0.55, 0.7, bevel=0.02)
box("tv", "tv", 3.6, 5.4, 1.8, 2.7, 0.85, 2.25, bevel=0.06)
bpy.ops.mesh.primitive_plane_add(size=1, location=(4.375, 1.79, 1.55), rotation=(math.pi / 2, 0, 0))
o = bpy.context.object
o.scale = (1.25, 1.1, 1)                      # the plane's own axes: x across, y up once stood
o.data.materials.append(MATS["screen"])
invader("purple", "purple", 4.0, 2.05, 2.45)

# The plant, knocked over, and the one beside it
bpy.ops.mesh.primitive_cylinder_add(vertices=20, radius=0.22, depth=0.5, location=(-3.7, 0.6, 0.22),
                                    rotation=(0, math.pi / 2.3, 0.4))
bpy.context.object.data.materials.append(MATS["pot"])
for (px_, pz_) in ((-4.25, 0.25), (-4.35, 0.45), (-4.1, 0.5)):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=12, ring_count=8, radius=0.17, location=(px_, 0.55, pz_))
    bpy.context.object.scale = (1.4, 0.6, 0.8)
    bpy.context.object.data.materials.append(MATS["plant"])
box("soil", "soil", -3.35, -2.7, 0.35, 0.9, 0.0, 0.03)
invader("blue", "blue", -2.75, 0.0, 0.3, voxel=0.07)

# --- The logo, in front of it all ---------------------------------------------------

font = bpy.data.fonts.load(str(FONT))
bpy.ops.object.text_add(location=(0, -1.6, 3.6), rotation=(math.pi / 2, 0, 0))
t = bpy.context.object
t.data.body = "HOME\nINVADERS"
t.data.font = font
t.data.align_x = "CENTER"
t.data.align_y = "CENTER"
t.data.size = 1.05
t.data.space_line = 0.58
t.data.extrude = 0.12
t.data.bevel_depth = 0.015
t.data.bevel_resolution = 1
bpy.ops.object.convert(target="MESH")
t = bpy.context.object
t.data.materials.append(MATS["logo_face"])
t.data.materials.append(MATS["logo_side"])
for poly in t.data.polygons:                  # the face toward the camera yellow, the rest red
    poly.material_index = 0 if poly.normal.z > 0.9 else 1      # the text's own front: +z
t.rotation_euler = (math.pi / 2 + 0.12, 0, 0)
t.visible_shadow = False                      # it floats over the room; its shadow would hide it

# --- Lights: few, hard, as the period had them ----------------------------------------


def light(name, kind, loc, colour, power, size=0.0):
    data = bpy.data.lights.new(name, kind)
    data.color = lin(colour)
    data.energy = power
    if kind in ("POINT", "SPOT"):
        data.shadow_soft_size = size
    o = bpy.data.objects.new(name, data)
    o.location = loc
    scene.collection.objects.link(o)
    return o


light("key", "POINT", (-3.5, -5.0, 6.0), "#FFF1DC", 2600)
light("lamp", "POINT", (2.9, 2.2, 2.45), "#FFB45A", 260)
light("tv_glow", "POINT", (4.4, 1.0, 1.5), "#5AA9FF", 120)
light("moonlight", "POINT", (-4.1, 2.5, 3.0), "#7A8CFF", 30)
light("logo_key", "POINT", (-2.0, -5.5, 6.5), "#FFFFFF", 900)

# --- The camera -------------------------------------------------------------------------

cam = bpy.data.cameras.new("camera")
cam.lens = 28
cam_o = bpy.data.objects.new("camera", cam)
cam_o.location = (0, -7.0, 2.4)
cam_o.rotation_euler = (math.radians(86), 0, 0)
scene.collection.objects.link(cam_o)
scene.camera = cam_o

scene.render.filepath = str(BUILD / "render-raw.png")
bpy.ops.render.render(write_still=True)
print("wrote render-raw.png")
