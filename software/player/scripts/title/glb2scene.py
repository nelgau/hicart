#!/usr/bin/env python3
"""A scene for the title screen, from a .glb to the file the cart loads.
(It was glb2c.py while it wrote C, for scenes compiled into the title:
TITLE.md, "Step 2".)

    glb2scene.py SCENE.glb OUT.scene

writes OUT.scene, which src/scene_file.c reads into a scene_t (src/scene.h):
the scene's
triangles in world space, with their colors and texture coordinates, its
textures (gray, or in color, or cut out), the camera, the point it
drifts round (the scene's focus, or the world's origin), and the objects
that move: a node with behaviors, each a kind and its own numbers
(TITLE.md, "Step 5", the behaviors split; BEHAVIORS below): a swing
rocks it about its own X axis, a rock rolls it as it swings, a slide moves
it along its own X axis and back to the start, a spin turns it about its Z,
a wave runs through its cloth. Written as a list in its extras
("behaviors", innermost first) or, as the scenes so far are, flat
(swing_degrees, swing_seconds and so on, read into the same list).
Up to MAX_MOVERS of them. A textured material with shade_color
(hex) in its extras blends from it (dark texels) to the vertex colors
(light ones), not from black. A node with background in its extras is
background, with everything under it: drawn first, in order, without the
depth buffer (it must be behind everything else; it can't move or be
glass). A material whose base color's alpha is
under 1 is glass: drawn last, blended with what's behind it, that alpha
times each vertex color's own. The rules a .glb
must follow are in art/scenes/REQUIREMENTS.md.

It also shows a scene as the cart will draw it, for whoever is making one:

    glb2scene.py --preview SCENE.glb [OUT.png]

reads the scene as the cart's build does (what the cart can't take is
refused, with why), then draws it and writes OUT.png (by default beside the
.glb, SCENE-preview.png). At the top, the scene as the title first shows
it, at 320 by 240 with each pixel doubled so it can be seen; under it, four
moments of the camera's slow drift (as the file has it, swung right,
dipped, swung left), at the cart's own size, with what moves moved. Drawn
as the cart draws: no mipmaps and no smoothed edges, so a line finer than
a pixel or two breaks up and a fine pattern turns to moire, here as on the
TV; the shading only what's in the file; 16 bits of color, dithered. The
gray box is where the logo will go, and PRESS START is at the bottom.
What's lit is lit as the cart lights it. It
estimates the scene's time on the cart, from
what each thing costs there (measured), against a scene's share of a
frame, and says where the time goes. And it looks for holes: the
background showing through a gap, where most of a pixel's neighbors are
drawn (a crack, a missing triangle, or a notch a pixel wide where an
outline meets the background: the film marks where, to tell which).

    glb2scene.py --film SCENE.glb [OUT.gif]

draws one whole swing of the camera's drift (14 s), with everything that
moves moving, as an animated GIF at the cart's size (15 frames a second,
half the cart's rate), and checks the time and the holes over every
frame, marking the worst holes, if any, in OUT-holes.png. It takes a
minute or two.

Near enough, not exact: the cart's own filtering and dither differ a
little, and the time is an estimate, good to about 8%. Converting
needs only Python's standard library, so it runs wherever the title
builds; the preview needs numpy and Pillow (pip install numpy pillow)."""

import json
import math
import os
import struct
import sys
import zlib

GLB_MAGIC = 0x46546C67      # "glTF"
CHUNK_JSON = 0x4E4F534A     # "JSON"
CHUNK_BIN = 0x004E4942      # "BIN\0"

# glTF's accessor component types: the struct letter and the size of each.
COMPONENT = {
    5120: ("b", 1),     # BYTE
    5121: ("B", 1),     # UNSIGNED_BYTE
    5122: ("h", 2),     # SHORT
    5123: ("H", 2),     # UNSIGNED_SHORT
    5125: ("I", 4),     # UNSIGNED_INT
    5126: ("f", 4),     # FLOAT
}
COMPONENT_MAX = {5120: 127, 5121: 255, 5122: 32767, 5123: 65535}
TYPE_SIZE = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}

MODE_TRIANGLES = 4
WRAP_REPEAT = 10497
WRAP_CLAMP = 33071
WRAP_MIRROR = 33648
FILTER_NEAREST = 9728

# The N64's texture memory (TMEM): every texture must fit in it whole.
TMEM_BYTES = 4096

# Where a .glb leaves the camera's far plane open, ours.
DEFAULT_ZFAR = 30.0


class SceneError(Exception):
    pass


# The most textures a scene can have (REQUIREMENTS.md; render.c's
# MAX_TEXTURES): each costs a load a frame, about 50 µs.
MAX_TEXTURES = 64
# The most things that move (render.c's MAX_MOVERS).
MAX_MOVERS = 8


# ---------------------------------------------------------------------------
# Reading the file


def read_glb(path):
    """The glTF's JSON, and its binary chunk."""
    with open(path, "rb") as f:
        data = f.read()
    magic, version, length = struct.unpack_from("<III", data, 0)
    if magic != GLB_MAGIC or version != 2:
        raise SceneError(f"{path}: not a glTF 2.0 binary (.glb)")
    gltf = None
    binary = b""
    offset = 12
    while offset < length:
        chunk_length, chunk_type = struct.unpack_from("<II", data, offset)
        chunk = data[offset + 8:offset + 8 + chunk_length]
        if chunk_type == CHUNK_JSON:
            gltf = json.loads(chunk)
        elif chunk_type == CHUNK_BIN:
            binary = chunk
        offset += 8 + chunk_length
    if gltf is None:
        raise SceneError(f"{path}: no JSON chunk")
    old = sorted(set(old_keys(gltf)))
    if old:
        raise SceneError(f"{path}: " + ", ".join(f"{k} is {OLD_KEYS[k]} now" for k in old)
                         + " (US spelling, 2026-12-28: art/scenes/REQUIREMENTS.md)")
    return gltf, binary


# The keys in a scene's extras spelled the British way until 2026-12-28,
# when every scene's file was changed to the US spelling (Nelson: US
# everywhere). A scene that still has one stops the build, naming the new
# key, rather than losing what the key gave it.
OLD_KEYS = {"shade_colour": "shade_color", "light_colour": "light_color", "fog_colour": "fog_color",
            "slide_metres": "slide_meters", "wave_metres": "wave_meters"}


def old_keys(value):
    """Every old key in the glTF's JSON, anywhere in it."""
    if isinstance(value, dict):
        for k, v in value.items():
            if k in OLD_KEYS:
                yield k
            yield from old_keys(v)
    elif isinstance(value, list):
        for v in value:
            yield from old_keys(v)


def buffer_view_bytes(gltf, binary, index):
    view = gltf["bufferViews"][index]
    if view.get("buffer", 0) != 0 or "uri" in gltf["buffers"][0]:
        raise SceneError("everything must be in the .glb's own binary chunk")
    start = view.get("byteOffset", 0)
    return binary[start:start + view["byteLength"]], view.get("byteStride")


def read_accessor(gltf, binary, index):
    """An accessor's values, as a list of tuples (one per element). Normalized
    integers come out as floats from 0 to 1 (or -1 to 1), as glTF says."""
    accessor = gltf["accessors"][index]
    if "sparse" in accessor:
        raise SceneError(f"accessor {index}: sparse accessors aren't supported")
    letter, size = COMPONENT[accessor["componentType"]]
    width = TYPE_SIZE[accessor["type"]]
    count = accessor["count"]
    if "bufferView" not in accessor:
        return [(0,) * width] * count
    data, stride = buffer_view_bytes(gltf, binary, accessor["bufferView"])
    stride = stride or size * width
    start = accessor.get("byteOffset", 0)
    form = "<" + letter * width
    values = []
    for n in range(count):
        values.append(struct.unpack_from(form, data, start + n * stride))
    if accessor.get("normalized"):
        top = COMPONENT_MAX[accessor["componentType"]]
        values = [tuple(max(v / top, -1.0) for v in value) for value in values]
    return values


# ---------------------------------------------------------------------------
# Matrices: 4x4, as lists of rows (so m[row][col])


def identity():
    return [[1.0 if r == c else 0.0 for c in range(4)] for r in range(4)]


def multiply(a, b):
    return [[sum(a[r][k] * b[k][c] for k in range(4)) for c in range(4)] for r in range(4)]


def node_matrix(node):
    """A node's own transform: its matrix, or its translation, rotation and
    scale (applied scale first, then rotation, then translation)."""
    if "matrix" in node:
        m = node["matrix"]                      # column-major
        return [[m[c * 4 + r] for c in range(4)] for r in range(4)]
    tx, ty, tz = node.get("translation", (0.0, 0.0, 0.0))
    qx, qy, qz, qw = node.get("rotation", (0.0, 0.0, 0.0, 1.0))
    sx, sy, sz = node.get("scale", (1.0, 1.0, 1.0))
    rotation = [
        [1 - 2 * (qy * qy + qz * qz), 2 * (qx * qy - qz * qw), 2 * (qx * qz + qy * qw)],
        [2 * (qx * qy + qz * qw), 1 - 2 * (qx * qx + qz * qz), 2 * (qy * qz - qx * qw)],
        [2 * (qx * qz - qy * qw), 2 * (qy * qz + qx * qw), 1 - 2 * (qx * qx + qy * qy)],
    ]
    return [
        [rotation[0][0] * sx, rotation[0][1] * sy, rotation[0][2] * sz, tx],
        [rotation[1][0] * sx, rotation[1][1] * sy, rotation[1][2] * sz, ty],
        [rotation[2][0] * sx, rotation[2][1] * sy, rotation[2][2] * sz, tz],
        [0.0, 0.0, 0.0, 1.0],
    ]


def rigid_inverse(m):
    """The inverse of a rotation and translation (a camera's transform)."""
    rotation_t = [[m[c][r] for c in range(3)] for r in range(3)]
    t = [m[0][3], m[1][3], m[2][3]]
    out = identity()
    for r in range(3):
        for c in range(3):
            out[r][c] = rotation_t[r][c]
        out[r][3] = -sum(rotation_t[r][k] * t[k] for k in range(3))
    return out


def normal_matrix(m):
    """What turns a normal as m turns its surface: the inverse of m's 3x3,
    transposed (only its rotation, when it's rigid; a scale changes how
    long a normal is, put right after by making it one long again)."""
    a = [[m[r][c] for c in range(3)] for r in range(3)]
    cofactor = [[a[(r + 1) % 3][(c + 1) % 3] * a[(r + 2) % 3][(c + 2) % 3]
                 - a[(r + 1) % 3][(c + 2) % 3] * a[(r + 2) % 3][(c + 1) % 3] for c in range(3)] for r in range(3)]
    determinant = sum(a[0][c] * cofactor[0][c] for c in range(3))
    return [[cofactor[r][c] / determinant for c in range(3)] for r in range(3)]


def transform_point(m, p):
    x, y, z = p
    return tuple(m[r][0] * x + m[r][1] * y + m[r][2] * z + m[r][3] for r in range(3))


def column_major(m):
    """For glLoadMatrixf / glMultMatrixf."""
    return [m[r][c] for c in range(4) for r in range(4)]


# The behaviors a node can have (TITLE.md, "Step 5", the behaviors split):
# each kind's numbers, in the order the file holds them, with what each is
# when a scene leaves it out (None: it must say). A node's list is
# innermost first: the first moves the node in its own frame, the next
# moves that, and so on; a wave, which moves the cloth's vertices rather
# than the node, can only come first. The file holds each as its kind, its
# size and its numbers (src/scene_file.c reads them into a scene_behavior_t).
BEHAVIORS = {                  # kind: its number in the file, its numbers
    "swing": (1, (("degrees", None), ("seconds", 3.0), ("phase", 0.0))),
    "rock": (2, (("degrees", None), ("seconds", 3.0), ("phase", 0.0), ("radius", None))),
    "slide": (3, (("meters", None), ("seconds", 1.0), ("phase", 0.0))),
    "spin": (4, (("seconds", None),)),
    "wave": (5, (("meters", None), ("seconds", 2.0), ("length", 1.0), ("depth", 0.0), ("shade", 0.0))),
    "look": (6, (("across", None), ("up", None), ("seconds", 1.7), ("ease", 0.08), ("seed", 1.0))),
}
MAX_BEHAVIORS = 4              # a node's (src/scene.h, SCENE_MAX_BEHAVIORS)
FLAT_KEYS = ("swing_degrees", "swing_seconds", "swing_phase", "roll_radius", "slide_meters", "slide_seconds",
             "slide_phase", "wave_meters", "wave_seconds", "wave_length", "wave_shade", "spin_seconds")


def is_mover(node):
    extras = node.get("extras", {})
    return "behaviors" in extras or any(k in extras for k in ("swing_degrees", "slide_meters", "wave_meters",
                                                                 "spin_seconds"))


def behavior(kind, given, name):
    """One behavior: its kind and its numbers, each given or its default."""
    if kind not in BEHAVIORS:
        raise SceneError(f"{name}: a behavior of kind {kind!r}: the kinds are {', '.join(BEHAVIORS)}")
    numbers = BEHAVIORS[kind][1]
    unknown = set(given) - {key for key, _ in numbers} - {"kind"}
    if unknown:
        raise SceneError(f"{name}: a {kind} has no {', '.join(sorted(unknown))} "
                         f"(it has {', '.join(key for key, _ in numbers)})")
    out = {"kind": kind}
    for key, default in numbers:
        if key in given:
            out[key] = float(given[key])
        elif default is None:
            raise SceneError(f"{name}: a {kind} must give its {key}")
        else:
            out[key] = default
    if "phase" in out:
        out["phase"] %= 1.0
    return out


def behaviors_of(node):
    """A moving node's behaviors, innermost first: from its list, or read
    from the flat keys the scenes so far use, in the order the cart has
    always applied them (the wave on the cloth; the spin; the swing, or the
    rock; the slide, outermost)."""
    extras = node.get("extras", {})
    name = node.get("name", "a node")
    if "behaviors" in extras:
        if any(k in extras for k in FLAT_KEYS):
            raise SceneError(f"{name}: its behaviors as a list and flat too: one or the other")
        found = [behavior(b.get("kind"), b, name) for b in extras["behaviors"]]
        if any(b["kind"] == "wave" for b in found[1:]):
            raise SceneError(f"{name}: a wave moves the cloth's own vertices, so it can only come first")
        if any(b["kind"] == "wave" and "depth" in given for b, given in zip(found, extras["behaviors"])):
            raise SceneError(f"{name}: a wave's depth is found from its cloth, not given")
    else:
        found = []
        if float(extras.get("wave_meters", 0.0)) > 0.0:
            found.append(behavior("wave", {
                "meters": extras["wave_meters"], "seconds": extras.get("wave_seconds", 2.0),
                "length": extras.get("wave_length", 1.0), "shade": extras.get("wave_shade", 0.0)}, name))
        if float(extras.get("spin_seconds", 0.0)) > 0.0:
            found.append(behavior("spin", {"seconds": extras["spin_seconds"]}, name))
        if "swing_degrees" in extras:
            swing = {"degrees": extras["swing_degrees"], "seconds": extras.get("swing_seconds", 3.0),
                     "phase": extras.get("swing_phase", 0.0)}
            if float(extras.get("roll_radius", 0.0)):
                found.append(behavior("rock", {**swing, "radius": extras["roll_radius"]}, name))
            else:
                found.append(behavior("swing", swing, name))
        if float(extras.get("slide_meters", 0.0)):
            found.append(behavior("slide", {
                "meters": extras["slide_meters"], "seconds": extras.get("slide_seconds", 1.0),
                "phase": extras.get("slide_phase", 0.0)}, name))
    if not found:
        raise SceneError(f"{name}: it moves, but has no behaviors")
    if len(found) > MAX_BEHAVIORS:
        raise SceneError(f"{name}: {len(found)} behaviors, more than {MAX_BEHAVIORS}")
    return found


def look_hash(x):
    """As render.c's look_hash: an integer mixed well (lowbias32)."""
    x &= 0xFFFFFFFF
    x ^= x >> 16
    x = (x * 0x7FEB352D) & 0xFFFFFFFF
    x ^= x >> 15
    x = (x * 0x846CA68B) & 0xFFFFFFFF
    x ^= x >> 16
    return x


def look_target(slot, seed):
    """As render.c's look_target: where a look looks in its slot, each way
    from -1 to 1: its direction turned by the golden angle from the last
    slot's, give or take up to 20 degrees, 60% to all of the way out."""
    h = look_hash((slot ^ (int(seed) * 0x9E3779B9)) & 0xFFFFFFFF)
    v = look_hash(h)
    turn = (slot * 0x61C88647 + int(seed) * 0x9E3779B9) & 0xFFFFFFFF
    angle = (turn >> 8) / 16777216.0 * 2 * math.pi + ((h >> 8) / 8388608.0 - 1.0) * math.radians(20.0)
    out = 0.6 + 0.4 * (v >> 8) / 16777216.0
    return out * math.cos(angle), out * math.sin(angle)


def look_angles(b, now_ms):
    """As render.c's SCENE_LOOK: its angles across and up at `now_ms`."""
    period = int(b["seconds"] * 1000)
    slot, into = (now_ms // period, now_ms % period) if period else (0, 0)
    to = look_target(slot, b["seed"])
    was = look_target((slot - 1) & 0xFFFFFFFF, b["seed"])
    left = math.exp(-into / (b["ease"] * 1000.0))
    return (b["across"] * (to[0] + (was[0] - to[0]) * left), b["up"] * (to[1] + (was[1] - to[1]) * left))


def flat_view(behaviors):
    """The behaviors as the preview reads them: the flat fields, each 0
    (or its default) where nothing gives it."""
    m = {"swing_degrees": 0.0, "swing_seconds": 3.0, "roll_radius": 0.0, "slide_meters": 0.0,
         "slide_seconds": 1.0, "swing_phase": 0.0, "slide_phase": 0.0, "wave_meters": 0.0,
         "wave_seconds": 2.0, "wave_length": 1.0, "wave_shade": 0.0, "wave_depth": 0.0, "spin_seconds": 0.0}
    for b in behaviors:
        if b["kind"] in ("swing", "rock"):
            m.update(swing_degrees=b["degrees"], swing_seconds=b["seconds"], swing_phase=b["phase"],
                     roll_radius=b.get("radius", 0.0))
        elif b["kind"] == "slide":
            m.update(slide_meters=b["meters"], slide_seconds=b["seconds"], slide_phase=b["phase"])
        elif b["kind"] == "spin":
            m.update(spin_seconds=b["seconds"])
        elif b["kind"] == "wave":
            m.update(wave_meters=b["meters"], wave_seconds=b["seconds"], wave_length=b["length"],
                     wave_shade=b["shade"], wave_depth=b["depth"])
    return m


def background_nodes(gltf):
    """The nodes that are background: one with background in its extras,
    and everything under it."""
    scene = gltf["scenes"][gltf.get("scene", 0)]
    found = set()

    def visit(index, inside):
        node = gltf["nodes"][index]
        inside = inside or bool(node.get("extras", {}).get("background"))
        if inside:
            found.add(index)
        for child in node.get("children", []):
            visit(child, inside)

    for root in scene["nodes"]:
        visit(root, False)
    return found


def world_matrices(gltf):
    """Each node's place in the world: (node index, its world matrix, the
    index of the moving node it's under or is, or None), for every node the
    scene reaches."""
    scene = gltf["scenes"][gltf.get("scene", 0)]
    out = []

    def visit(index, parent, mover):
        node = gltf["nodes"][index]
        world = multiply(parent, node_matrix(node))
        if is_mover(node):
            mover = index
        out.append((index, world, mover))
        for child in node.get("children", []):
            visit(child, world, mover)

    for root in scene["nodes"]:
        visit(root, identity(), None)
    return out


# ---------------------------------------------------------------------------
# Colors


def linear_to_srgb(v):
    """glTF's vertex colors and factors are linear; the N64 shows what's in
    its framebuffer, so it gets sRGB."""
    v = min(max(v, 0.0), 1.0)
    if v <= 0.0031308:
        return v * 12.92
    return 1.055 * v ** (1 / 2.4) - 0.055


def to_byte(v):
    return int(round(min(max(v, 0.0), 1.0) * 255))


# ---------------------------------------------------------------------------
# Textures: PNG, decoded here (8 bits a channel). A gray one is kept as
# gray, 8 bits a texel (I8); one in color, as 16 bits a texel (RGBA16:
# 5 bits of each of red, green and blue), so half as many fit.


def decode_png(data):
    """A PNG's size, its pixels row by row as (r, g, b, a), and for a PNG
    with a palette, the palette as (r, g, b, a) and each pixel's index into
    it (otherwise None, None)."""
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise SceneError("textures must be PNG")
    offset = 8
    idat = b""
    plte = trns = b""
    while offset < len(data):
        length, kind = struct.unpack_from(">I4s", data, offset)
        body = data[offset + 8:offset + 8 + length]
        if kind == b"IHDR":
            width, height, depth, color_type, _, _, interlace = struct.unpack(">IIBBBBB", body)
        elif kind == b"IDAT":
            idat += body
        elif kind == b"PLTE":
            plte = body
        elif kind == b"tRNS":
            trns = body
        offset += 12 + length
    if interlace != 0:
        raise SceneError("textures must be PNG, not interlaced")
    if color_type == 3:
        # A palette: 1, 2, 4 or 8 bits an index, packed, high bits first.
        if depth not in (1, 2, 4, 8):
            raise SceneError(f"a palette PNG of {depth} bits a pixel")
        channels = 1
        row_bytes = (width * depth + 7) // 8
    else:
        if depth != 8:
            raise SceneError("textures must be 8-bit PNG (or with a palette)")
        channels = {0: 1, 2: 3, 4: 2, 6: 4}.get(color_type)
        if channels is None:
            raise SceneError("textures must be gray, RGB or palette PNG")
        row_bytes = width * channels
    raw = zlib.decompress(idat)
    rows = []
    previous = bytearray(row_bytes)
    offset = 0
    for _ in range(height):
        kind = raw[offset]
        row = bytearray(raw[offset + 1:offset + 1 + row_bytes])
        offset += 1 + row_bytes
        for i in range(row_bytes):
            left = row[i - channels] if i >= channels else 0
            up = previous[i]
            up_left = previous[i - channels] if i >= channels else 0
            if kind == 1:
                row[i] = (row[i] + left) & 0xFF
            elif kind == 2:
                row[i] = (row[i] + up) & 0xFF
            elif kind == 3:
                row[i] = (row[i] + (left + up) // 2) & 0xFF
            elif kind == 4:
                p = left + up - up_left
                pa, pb, pc = abs(p - left), abs(p - up), abs(p - up_left)
                predictor = left if pa <= pb and pa <= pc else (up if pb <= pc else up_left)
                row[i] = (row[i] + predictor) & 0xFF
        rows.append(row)
        previous = row
    if color_type == 3:
        palette = [(plte[3 * k], plte[3 * k + 1], plte[3 * k + 2], trns[k] if k < len(trns) else 255)
                   for k in range(len(plte) // 3)]
        indices = []
        for row in rows:
            for x in range(width):
                bit = x * depth
                indices.append((row[bit // 8] >> (8 - depth - bit % 8)) & ((1 << depth) - 1))
        if max(indices) >= len(palette):
            raise SceneError("a palette PNG with pixels past the end of its palette")
        return width, height, [palette[i] for i in indices], palette, indices
    pixels = []
    for row in rows:
        for x in range(width):
            pixel = row[x * channels:x * channels + channels]
            if channels in (3, 4):
                alpha = pixel[3] if channels == 4 else 255
                pixels.append((pixel[0], pixel[1], pixel[2], alpha))
            else:
                alpha = pixel[1] if channels == 2 else 255
                pixels.append((pixel[0], pixel[0], pixel[0], alpha))
    return width, height, pixels, None, None


def rgba16(r, g, b, a=255):
    """A color as the N64 keeps it in 16 bits, high byte first: five bits
    each of red, green and blue, and one of alpha (there, or not)."""
    value = (round(r * 31 / 255) << 11) | (round(g * 31 / 255) << 6) | (round(b * 31 / 255) << 1) | (a >= 128)
    return [value >> 8, value & 0xFF]


def read_texture(gltf, binary, index, glass=False):
    texture = gltf["textures"][index]
    image = gltf["images"][texture["source"]]
    if "bufferView" not in image:
        raise SceneError(f"texture {index}: images must be embedded in the .glb")
    data, _ = buffer_view_bytes(gltf, binary, image["bufferView"])
    width, height, pixels, palette, indices = decode_png(data)
    for size in (width, height):
        if size & (size - 1) or size > 64:
            raise SceneError(f"texture {index}: {width}x{height}, but sizes must be powers of two, at most 64")
    sampler = gltf.get("samplers", [{}])[texture["sampler"]] if "sampler" in texture else {}
    wrap = {
        "wrap_s": sampler.get("wrapS", WRAP_REPEAT),
        "wrap_t": sampler.get("wrapT", WRAP_REPEAT),
        "nearest": sampler.get("magFilter") == FILTER_NEAREST,
    }
    if glass and any(a < 255 for r, g, b, a in pixels):
        return soft_texture(index, width, height, pixels, wrap)
    if palette is not None:
        # A palette, kept as it is: each texel an index (4 bits for up to 16
        # colors, 8 for up to 256), the colors in 16 bits each, as the
        # N64's palettes are. With a palette in use, the indices get half of
        # the texture memory; the palette has the other half.
        bits = 4 if len(palette) <= 16 else 8
        if len(palette) > 256:
            raise SceneError(f"texture {index}: a palette of {len(palette)} colors, more than 256")
        if width * height * bits // 8 > TMEM_BYTES // 2:
            raise SceneError(f"texture {index}: {width}x{height} at {bits} bits a texel doesn't fit the half "
                             f"of the texture memory a palette leaves ({TMEM_BYTES // 2} bytes)")
        if bits == 4:
            texels = [(indices[i] << 4) | indices[i + 1] for i in range(0, len(indices), 2)]
        else:
            texels = list(indices)
        colors = [rgba16(*palette[k]) if k < len(palette) else [0, 0] for k in range(16 if bits == 4 else len(palette))]
        used = set(indices)
        return dict(wrap, width=width, height=height, texels=texels, color=True,
                    cutout=any(palette[k][3] < 128 for k in used),
                    palette=[(hi << 8) | lo for hi, lo in colors], index_bits=bits)
    # Cut out: some texels not there (alpha under a half). Those are drawn
    # in 16 bits, with one bit of alpha, gray or not, and the mesh with
    # them is drawn with the alpha compared, so the gaps show what's behind.
    cutout = any(a < 128 for r, g, b, a in pixels)
    color = cutout or any(r != g or g != b for r, g, b, a in pixels)
    if color:
        texels = [byte for r, g, b, a in pixels for byte in rgba16(r, g, b, a)]
    else:
        texels = [r for r, g, b, a in pixels]
    if len(texels) > TMEM_BYTES:
        raise SceneError(f"texture {index}: {width}x{height}{' in color' if color else ''} "
                         "doesn't fit the N64's 4 KB of texture memory")
    return dict(wrap, width=width, height=height, texels=texels, color=color, cutout=cutout,
                palette=None, index_bits=0)


def soft_texture(index, width, height, pixels, wrap):
    """Glass's texture, with its alpha kept, in steps: how much of the glass
    shows, texel by texel, times its vertices' own. Gray (its brightness
    times the vertex colors, which tint it) in 16 bits a texel, 8 of
    brightness and 8 of alpha (IA16), or, too big for that, 8 bits, 4 and 4
    (IA8); in color, 32 bits a texel (RGBA32), 32x32 at most."""
    gray = all(r == g == b for r, g, b, a in pixels)
    if gray and width * height * 2 <= TMEM_BYTES:
        texels = [v for r, g, b, a in pixels for v in (r, a)]
        bits = 8
    elif gray:
        texels = [(r >> 4) << 4 | a >> 4 for r, g, b, a in pixels]
        bits = 4
    else:
        if width * height * 4 > TMEM_BYTES:
            raise SceneError(f"texture {index}: {width}x{height}, glass's in color with its alpha, takes "
                             f"{width * height * 4} bytes, more than the N64's 4 KB of texture memory: 32x32 "
                             "at most (in gray, it can be 64x64)")
        texels = [v for p in pixels for v in p]
        bits = 8
    return dict(wrap, width=width, height=height, texels=texels, color=not gray, cutout=False,
                palette=None, index_bits=0, soft_alpha=bits)


# ---------------------------------------------------------------------------
# The scene


def read_scene(path):
    gltf, binary = read_glb(path)
    nodes = world_matrices(gltf)

    textures = []
    texture_slot = {}           # glTF texture index -> ours
    texture_glass = {}          # glTF texture index -> first read for glass

    meshes = []
    movers = []                 # node indices, in the order they're first met,
                                # each after the movers it sits inside
    mover_world = {index: world for index, world, _ in nodes}
    # The mover each mover sits inside, if any (TITLE.md, "Step 5", the
    # tree): it moves with that one, as in the glb.
    parent_node = {child: index for index, node in enumerate(gltf["nodes"]) for child in node.get("children", [])}
    parent_mover = {}
    for index, _, _ in nodes:
        if is_mover(gltf["nodes"][index]):
            up = parent_node.get(index)
            while up is not None and not is_mover(gltf["nodes"][up]):
                up = parent_node.get(up)
            parent_mover[index] = up

    def add_mover(index):
        if index in movers:
            return
        if parent_mover[index] is not None:
            add_mover(parent_mover[index])
        movers.append(index)
    backgrounds = background_nodes(gltf)
    for node_index, world, mover in nodes:
        node = gltf["nodes"][node_index]
        if "mesh" not in node:
            continue
        mesh = gltf["meshes"][node["mesh"]]
        for primitive in mesh["primitives"]:
            if primitive.get("mode", MODE_TRIANGLES) != MODE_TRIANGLES:
                raise SceneError(f"mesh {mesh.get('name', node['mesh'])}: only TRIANGLES")
            attributes = primitive["attributes"]
            local = read_accessor(gltf, binary, attributes["POSITION"])
            positions = [transform_point(world, p) for p in local]
            # Under a moving node, the positions drawn are in its frame (its
            # matrix is applied when it's drawn, turned as it moves); the
            # world's are kept for the checks.
            drawn = positions
            mover_slot = 0
            if mover is not None:
                add_mover(mover)
                mover_slot = movers.index(mover) + 1
                into_mover = rigid_inverse(mover_world[mover])
                drawn = [transform_point(into_mover, p) for p in positions]
            count = len(positions)

            material = gltf["materials"][primitive["material"]] if "material" in primitive else {}
            pbr = material.get("pbrMetallicRoughness", {})
            factor = pbr.get("baseColorFactor", (1.0, 1.0, 1.0, 1.0))
            # Two colors: the texture blends from this (dark texels) to the
            # vertex colors (light ones), instead of from black.
            shade_color = material.get("extras", {}).get("shade_color")
            if shade_color is not None:
                shade_color = hex_color(shade_color)
                if "baseColorTexture" not in pbr:
                    raise SceneError(f"mesh {mesh.get('name', node['mesh'])}: shade_color needs a texture to blend by")
            glass_alpha = factor[3] if len(factor) > 3 and factor[3] < 1.0 else None

            if "COLOR_0" in attributes:
                colors = read_accessor(gltf, binary, attributes["COLOR_0"])
            else:
                colors = [(1.0, 1.0, 1.0)] * count
            # Glass takes its alpha from the material, times each vertex's own
            # (so it can be clearer in places, and less clear in others).
            alphas = None
            if glass_alpha is not None:
                alphas = [to_byte(glass_alpha * (c[3] if len(c) > 3 else 1.0)) for c in colors]
            colors = [
                tuple(to_byte(linear_to_srgb(c[i] * factor[i])) for i in range(3)) for c in colors
            ]

            texture = -1
            texcoords = None
            if "baseColorTexture" in pbr:
                source = pbr["baseColorTexture"]["index"]
                glass = glass_alpha is not None
                if source not in texture_slot:
                    texture_slot[source] = len(textures)
                    textures.append(read_texture(gltf, binary, source, glass))
                    texture_glass[source] = glass
                elif texture_glass[source] != glass and read_texture(gltf, binary, source, True).get("soft_alpha"):
                    raise SceneError(f"texture {source}: its alpha is glass's on one mesh and a cut-out's "
                                     "on another; give the glass its own copy")
                texture = texture_slot[source]
                coord_set = pbr["baseColorTexture"].get("texCoord", 0)
                texcoords = read_accessor(gltf, binary, attributes[f"TEXCOORD_{coord_set}"])

            # Lit (TITLE.md, "Step 1: the umbrella"): lit by the scene's
            # light as it's drawn, from its normals, not baked. Its normals
            # are turned into the frame it's drawn in, as its positions are.
            normals = None
            if node.get("extras", {}).get("lit"):
                name = node.get("name", node_index)
                if "NORMAL" not in attributes:
                    raise SceneError(f"{name}: lit, but its mesh has no normals")
                if texture >= 0 or glass_alpha is not None or node_index in backgrounds:
                    raise SceneError(f"{name}: lit is for a mesh in vertex colors only "
                                     "(not textured, glass or background)")
                into_drawn = world if mover is None else multiply(rigid_inverse(mover_world[mover]), world)
                turn = normal_matrix(into_drawn)
                normals = []
                for n in read_accessor(gltf, binary, attributes["NORMAL"]):
                    v = [sum(turn[r][k] * n[k] for k in range(3)) for r in range(3)]
                    length = math.sqrt(sum(c * c for c in v))
                    normals.append(tuple(c / length for c in v))

            if "indices" in primitive:
                indices = [i[0] for i in read_accessor(gltf, binary, primitive["indices"])]
            else:
                indices = list(range(count))
            if count > 65535:
                raise SceneError(f"mesh {mesh.get('name', node['mesh'])}: more than 65535 vertices")

            meshes.append({
                "name": f"{node.get('name', node_index)}",
                "positions": positions,
                "drawn_positions": drawn,
                "mover": mover_slot,
                "glass_alpha": glass_alpha,
                "colors": colors,
                "alphas": alphas,
                "texcoords": texcoords,
                "indices": indices,
                "texture": texture,
                "background": node_index in backgrounds,
                "shade_color": shade_color,
                "normals": normals,
            })
            name = node.get("name", node_index)
            if node_index in backgrounds and mover is not None:
                raise SceneError(f"{name}: background can't move (it's under a node that moves)")
            if node_index in backgrounds and glass_alpha is not None:
                raise SceneError(f"{name}: background can't be glass")

    camera = None
    focus = None
    for node_index, world, _ in nodes:
        node = gltf["nodes"][node_index]
        if node.get("name") == "camera" or ("camera" in node and camera is None):
            if "camera" not in node:
                raise SceneError("the node named camera has no camera")
            lens = gltf["cameras"][node["camera"]]
            if lens["type"] != "perspective":
                raise SceneError("the camera must be perspective")
            p = lens["perspective"]
            camera = {
                "yfov": p["yfov"],
                "aspect": p.get("aspectRatio", 4 / 3),
                "znear": p["znear"],
                "zfar": p.get("zfar", DEFAULT_ZFAR),
                "view": rigid_inverse(world),
            }
        if node.get("name") == "umbrella":
            # Once, a place for the title's own umbrella; now a scene draws
            # everything it shows (TITLE.md, "Step 1: the umbrella").
            raise SceneError("a node named umbrella: the title no longer draws one; the umbrella is "
                             "a scene's own (gallery 006c), and the drift goes round focus")
        if node.get("name") == "focus":
            focus = world
    if camera is None:
        raise SceneError("no camera: the brief asks for one, on a node named camera")

    # Where the camera drifts round: the empty named focus (or the world's
    # origin).
    anchor = focus or identity()
    framing, edges = read_shot(path)
    reframe(camera, anchor, framing)
    fit_depth_range(meshes, camera)
    mover_list = []
    for index in movers:
        behaviors = behaviors_of(gltf["nodes"][index])
        parent = parent_mover[index]
        mover_list.append({
            "matrix": mover_world[index], "behaviors": behaviors, **flat_view(behaviors),
            # Its place in the mover it sits inside (the slot of that one, 1 up;
            # 0, none), and its frame in that one's.
            "parent": movers.index(parent) + 1 if parent is not None else 0,
            "local": multiply(rigid_inverse(mover_world[parent]), mover_world[index]) if parent is not None
            else identity(),
        })
    # The scene's own settings, from its extras (Blender's scene properties):
    # fog_near and fog_far in meters, fog_color and background as sRGB hex.
    extras = gltf["scenes"][gltf.get("scene", 0)].get("extras", {})
    fog = None
    if float(extras.get("fog_far", 0.0)) > 0.0:
        fog = (float(extras.get("fog_near", 0.0)), float(extras["fog_far"]), hex_color(extras["fog_color"]))
        if any(m["glass_alpha"] is not None for m in meshes):
            raise SceneError("fog and glass together: both are the vertices' alpha, so a scene has one or the other")
    background = hex_color(extras["background"]) if "background" in extras else None
    # The light on what's lit (TITLE.md, "Step 1: the umbrella"):
    # light_direction towards it, in the world (+Y up); light_color and
    # ambient as sRGB hex. A lit color is its own times ambient, plus
    # light_color as much as it faces the light.
    light = None
    if "light_direction" in extras:
        direction = [float(v) for v in extras["light_direction"]]
        if len(direction) != 3 or not any(direction):
            raise SceneError("light_direction: three numbers, not all 0")
        light = (direction, hex_color(extras.get("light_color", "ffffff")),
                 hex_color(extras.get("ambient", "000000")))
    if any(m["normals"] is not None for m in meshes) and light is None:
        raise SceneError("something is lit, but the scene gives no light_direction")
    # A wave grows to its full height at its cloth's lowest point.
    for slot, mover in enumerate(mover_list, 1):
        if mover["wave_meters"]:
            cloth = [m for m in meshes if m["mover"] == slot]
            if any(m["glass_alpha"] is not None for m in cloth):
                raise SceneError("a wave can't move glass")
            lowest = max((-p[1] for m in cloth for p in m["drawn_positions"]), default=0.0)
            if lowest <= 0:
                raise SceneError("a wave's cloth must hang below its node's X axis (its -Y)")
            mover["wave_depth"] = lowest
            mover["behaviors"][0]["depth"] = lowest
    if len(mover_list) > MAX_MOVERS:
        raise SceneError(f"{len(mover_list)} things that move, more than {MAX_MOVERS} (REQUIREMENTS.md)")
    if len(textures) > MAX_TEXTURES:
        raise SceneError(f"{len(textures)} textures, more than {MAX_TEXTURES} (REQUIREMENTS.md)")
    return {"meshes": meshes, "textures": textures, "camera": camera, "focus": anchor,
            "movers": mover_list, "fog": fog, "background": background,
            "framing": framing, "edges": edges, "light": light}


# A scene's framing, ours, kept apart from the scene its Claude made: in
# shot.json beside its scene.glb (art/scenes/README.md), applied to its
# camera here, so the cart gets it with the rest. pan moves the whole scene
# that many pixels right (negative, left), tilt that many down (negative,
# up), by turning the camera; dolly moves the camera that many times as far
# from the point it drifts round (1.2, further away: smaller). backdrop:
# true says the background color is the scene's backdrop on purpose (the
# jacket's black), so the preview doesn't count it as the set run out.
FRAMING_KEYS = {"pan": 0.0, "tilt": 0.0, "dolly": 1.0, "backdrop": False}

# And whether the scene wants to be live at its start and its end (docs/
# TITLE.md, "Step 4c"): at every change one side is live and the other the
# still. "live": it must be (the gallery: its umbrella never stops);
# "either": no opinion, it'll take the life if it's offered; "still": it
# would rather be the still (a scene that hardly moves shouldn't take the
# life from a moving one, Nelson). A change gives the life to the one that
# must have it, else to one that doesn't mind over one that would rather
# not, else to the entering one. The still always eases (cut had no use).
# In the scene's file as numbers, in this order.
EDGES = ("live", "either", "still")
EDGE_KEYS = {"start": "either", "end": "either"}


def read_shot(path):
    """Our choices for the scene at `path`, from the shot.json beside it (or
    the defaults): its framing, and how it can start and end."""
    framing = dict(FRAMING_KEYS)
    edges = dict(EDGE_KEYS)
    where = os.path.join(os.path.dirname(os.path.abspath(path)), "shot.json")
    if os.path.exists(where):
        with open(where) as f:
            given = json.load(f)
        known = list(FRAMING_KEYS) + list(EDGE_KEYS)
        unknown = set(given) - set(known) - {"why"}
        if unknown:
            raise SceneError(f"shot.json: {', '.join(sorted(unknown))}: not known (only {', '.join(known)})")
        framing.update({k: v for k, v in given.items() if k in FRAMING_KEYS})
        for k in EDGE_KEYS:
            if k in given:
                if given[k] not in EDGES:
                    raise SceneError(f"shot.json: {k}: {given[k]!r}, not one of {', '.join(EDGES)}")
                edges[k] = given[k]
    return framing, edges


def reframe(camera, anchor, framing):
    view = camera["view"]
    focal = (PREVIEW_H / 2) / math.tan(camera["yfov"] / 2)     # pixels, at the screen's distance
    if framing["dolly"] != 1.0:
        middle = [anchor[i][3] for i in range(3)]
        ahead = -transform_point(view, middle)[2]
        back = identity()
        back[2][3] = -ahead * (framing["dolly"] - 1)
        view = multiply(back, view)
        camera["zfar"] = camera["zfar"] + max(0.0, ahead * (framing["dolly"] - 1))
    if framing["pan"]:
        a = math.atan(framing["pan"] / focal)
        c, s = math.cos(a), math.sin(a)
        view = multiply([[c, 0, -s, 0], [0, 1, 0, 0], [s, 0, c, 0], [0, 0, 0, 1]], view)
    if framing["tilt"]:
        a = math.atan(framing["tilt"] / focal)
        c, s = math.cos(a), math.sin(a)
        view = multiply([[1, 0, 0, 0], [0, c, s, 0], [0, -s, c, 0], [0, 0, 0, 1]], view)
    camera["view"] = view


def hex_color(text):
    text = str(text).lstrip("#")
    return tuple(int(text[i:i + 2], 16) for i in (0, 2, 4))


# The N64's depth buffer has 16 bits a pixel, so its precision is precious:
# spread over too deep a range, surfaces close together (a sheet on a
# floor, a wall's foot) fight over which is in front. Most of it goes to
# what's near the near plane, so that plane is pushed out as far as it can
# go: to most of the way to the nearest point the camera can see, with room
# for the camera's drift. The far plane comes in to just past the farthest.
NEAR_SHARE = 0.6
FAR_MARGIN = 1.2
FRUSTUM_MARGIN = 1.15


def fit_depth_range(meshes, camera):
    view = camera["view"]
    tan_y = math.tan(camera["yfov"] / 2) * FRUSTUM_MARGIN
    tan_x = tan_y * camera["aspect"]
    nearest = None
    farthest = 0.0
    for mesh in meshes:
        for p in mesh["positions"]:
            x, y, z = transform_point(view, p)
            depth = -z
            if depth <= 0:
                continue
            farthest = max(farthest, depth)
            seen = abs(x) <= tan_x * depth and abs(y) <= tan_y * depth
            if seen and (nearest is None or depth < nearest):
                nearest = depth
    if nearest is not None:
        camera["znear"] = max(camera["znear"], NEAR_SHARE * nearest)
    camera["zfar"] = min(camera["zfar"], FAR_MARGIN * farthest)


# ---------------------------------------------------------------------------
# Writing the scene's file


def c_float(v):
    """Six significant digits, as the scene's C had them when files were
    proven the same as it (TITLE.md, "Step 2"): kept, so the files stay
    those bytes. 1 becomes 1.0f."""
    text = f"{v:.6g}"
    if "." not in text and "e" not in text:
        text += ".0"
    return text + "f"


# The scene as a file (TITLE.md, "Step 2: a scene is a file"), for the cart
# to load while it runs. Every number in it is c_float's six digits, then a
# 32-bit float: as the C the scenes were once compiled in from, so a
# scene's file is the one proven the same as it.
#
# In the cart's byte order (big-endian). A header, then a record for the
# scene, one for each texture, mesh and mover, then the arrays, each
# aligned to 8 bytes for the RDP; where the C has a pointer, the file has
# the array's offset from the file's start (0: none). The loader reads the
# records field by field (src/scene_file.c), and uses the arrays where they
# lie. A change to any record's shape, or to what its bytes mean, is a new
# SCENE_FILE_VERSION. 2: the scene's start and end (EDGES), where 1 had
# two bytes of padding. 3: those bytes mean live, either, still (in 2,
# live, ease, cut). 4: a mover is its matrix and a list of behaviors, each
# its kind, size and numbers (in 3, one record with every motion's numbers).
# 5: a mover can sit inside another, and moves with it (its frame in that
# one, and which).
SCENE_FILE_MAGIC = b"HISC"
SCENE_FILE_VERSION = 5
SCENE_FILE_ALIGN = 8
# The records, as struct packs them (big-endian, no padding of its own):
SCENE_FILE_HEADER = ">4sII"               # magic, version, the file's size
SCENE_FILE_SCENE = (">4f16f3f2f3sB3sB3f3s3sBB"  # yfov_degrees, aspect, znear, zfar; view; focus;
                                                 # fog_near, fog_far; fog_color; has_background;
                                                 # background; has_light; light_direction;
                                                 # light_color; light_ambient; start, end
                    "6I")                        # texture, mesh and mover counts, each with its
                                                 # records' offset
SCENE_FILE_TEXTURE = ">HHHBBH2xIII"      # width, height, flags, soft_alpha, index_bits,
                                         # palette_colors; texels and their bytes, palette
SCENE_FILE_MESH = ">IIiiB3s5I"           # vertex_count, index_count, texture, mover, flags,
                                         # shade_color; positions, colors, texcoords,
                                         # indices, normals
SCENE_FILE_MOVER = ">16f16fIII"         # its frame in the world; its frame in the mover
                                         # it sits inside (unused without one); that one's
                                         # slot, 1 up (0: none); its behaviors' count, and
                                         # their offset
SCENE_FILE_BEHAVIOR = ">II"             # each behavior: its kind, its numbers' size in
                                         # bytes; then its numbers (floats, BEHAVIORS)
# A texture's flags, and a mesh's, one bit each:
TEXTURE_FLAGS = ("repeat_s", "repeat_t", "mirror_s", "mirror_t", "nearest", "color", "cutout")
MESH_FLAGS = ("glass", "background", "two_color")


def as_c(v):
    """A float as the C has it: c_float's text, as the compiler reads it."""
    return float(c_float(v)[:-1])


def write_scene_file(scene, out):
    arrays = []                 # (bytes): laid out after the records, in order

    def array(data):
        arrays.append(data)
        return len(arrays)      # a placeholder, made an offset below

    def floats(values):
        return array(struct.pack(f">{len(values)}f", *(as_c(v) for v in values)))

    textures = []
    for texture in scene["textures"]:
        flags = {
            "repeat_s": texture["wrap_s"] != WRAP_CLAMP, "repeat_t": texture["wrap_t"] != WRAP_CLAMP,
            "mirror_s": texture["wrap_s"] == WRAP_MIRROR, "mirror_t": texture["wrap_t"] == WRAP_MIRROR,
            "nearest": texture["nearest"], "color": texture["color"], "cutout": texture["cutout"],
        }
        texels = bytes(texture["texels"])
        palette = texture["palette"]
        textures.append((texture["width"], texture["height"],
                         sum(1 << i for i, k in enumerate(TEXTURE_FLAGS) if flags[k]),
                         texture.get("soft_alpha") or 0,
                         texture["index_bits"] if palette is not None else 0,
                         len(palette) if palette is not None else 0,
                         array(texels), len(texels),
                         array(struct.pack(f">{len(palette)}H", *palette)) if palette is not None else 0))

    meshes = []
    for mesh in scene["meshes"]:
        alphas = mesh["alphas"] or [255] * len(mesh["colors"])
        colors = bytes(v for c, a in zip(mesh["colors"], alphas) for v in (*c, a))
        flags = {"glass": mesh["glass_alpha"] is not None, "background": mesh["background"],
                 "two_color": mesh.get("shade_color") is not None}
        meshes.append((len(mesh["positions"]), len(mesh["indices"]), mesh["texture"], mesh["mover"],
                       sum(1 << i for i, k in enumerate(MESH_FLAGS) if flags[k]),
                       bytes(mesh["shade_color"]) if flags["two_color"] else bytes(3),
                       floats([c for p in mesh["drawn_positions"] for c in p]),
                       array(colors),
                       floats([c for t in mesh["texcoords"] for c in t]) if mesh["texcoords"] is not None else 0,
                       array(struct.pack(f">{len(mesh['indices'])}H", *mesh["indices"])),
                       floats([c for n in mesh["normals"] for c in n]) if mesh["normals"] is not None else 0))

    movers = []
    for mover in scene["movers"]:
        listed = bytearray()
        for b in mover["behaviors"]:
            number, keys = BEHAVIORS[b["kind"]]
            values = [as_c(b[key]) for key, _ in keys]
            listed += struct.pack(SCENE_FILE_BEHAVIOR, number, 4 * len(values))
            listed += struct.pack(f">{len(values)}f", *values)
        movers.append(([as_c(v) for v in column_major(mover["matrix"])],
                       [as_c(v) for v in column_major(mover["local"])], mover["parent"],
                       len(mover["behaviors"]), array(bytes(listed))))

    camera = scene["camera"]
    fog = scene["fog"]
    light = scene["light"]
    head = struct.calcsize(SCENE_FILE_HEADER) + struct.calcsize(SCENE_FILE_SCENE)
    texture_at = head
    mesh_at = texture_at + len(textures) * struct.calcsize(SCENE_FILE_TEXTURE)
    mover_at = mesh_at + len(meshes) * struct.calcsize(SCENE_FILE_MESH)
    records_end = mover_at + len(movers) * struct.calcsize(SCENE_FILE_MOVER)

    # Where each array goes: after the records, each aligned.
    at = []
    end = records_end
    for data in arrays:
        end += -end % SCENE_FILE_ALIGN
        at.append(end)
        end += len(data)
    size = end

    def where(placeholder):
        return at[placeholder - 1] if placeholder else 0

    out_bytes = bytearray(struct.pack(SCENE_FILE_HEADER, SCENE_FILE_MAGIC, SCENE_FILE_VERSION, size))
    out_bytes += struct.pack(
        SCENE_FILE_SCENE,
        *(as_c(v) for v in (math.degrees(camera["yfov"]), camera["aspect"], camera["znear"], camera["zfar"])),
        *(as_c(v) for v in column_major(camera["view"])),
        *(as_c(scene["focus"][r][3]) for r in range(3)),
        *((as_c(fog[0]), as_c(fog[1])) if fog else (0.0, 0.0)),
        bytes(fog[2]) if fog else bytes(3),
        1 if scene["background"] else 0, bytes(scene["background"]) if scene["background"] else bytes(3),
        1 if light else 0,
        *((as_c(v) for v in light[0]) if light else (0.0,) * 3),
        bytes(light[1]) if light else bytes(3), bytes(light[2]) if light else bytes(3),
        EDGES.index(scene["edges"]["start"]), EDGES.index(scene["edges"]["end"]),
        len(textures), texture_at if textures else 0, len(meshes), mesh_at, len(movers), mover_at if movers else 0)
    for t in textures:
        out_bytes += struct.pack(SCENE_FILE_TEXTURE, *t[:6], where(t[6]), t[7], where(t[8]))
    for m in meshes:
        out_bytes += struct.pack(SCENE_FILE_MESH, *m[:6], *(where(o) for o in m[6:]))
    for matrix, local, parent, count, listed in movers:
        out_bytes += struct.pack(SCENE_FILE_MOVER, *matrix, *local, parent, count, where(listed))
    assert len(out_bytes) == records_end
    for offset, data in zip(at, arrays):
        out_bytes += bytes(offset - len(out_bytes)) + data
    assert len(out_bytes) == size
    with open(out, "wb") as f:
        f.write(out_bytes)


# A T-junction: a vertex partway along another triangle's edge, which that
# triangle doesn't have. The two sides of the edge are drawn from
# different vertices, so pixels can fall between them: a crack.
# How near the edge: a thousandth of its length, at most half a millimeter
# (a scene's size varies: a room's meters, a desk's millimeters).
T_JUNCTION_SHARE = 0.001
T_JUNCTION_DISTANCE = 0.0005
T_JUNCTION_CELL = 0.25          # meters: the grid that finds nearby vertices


def t_junctions(meshes):
    """Where vertices sit partway along an edge of a triangle (of any mesh)
    that doesn't use them: the points, at most one for each edge."""
    def key(p):
        return tuple(round(c, 5) for c in p)
    points = {}
    edges = set()
    for mesh in meshes:
        positions = mesh["positions"]
        indices = mesh["indices"]
        for p in positions:
            points[key(p)] = p
        for t in range(0, len(indices), 3):
            corners = [key(positions[indices[t + k]]) for k in range(3)]
            for k in range(3):
                a, b = corners[k], corners[(k + 1) % 3]
                if a != b:
                    edges.add((min(a, b), max(a, b)))

    grid = {}
    for p in points:
        cell = tuple(int(math.floor(c / T_JUNCTION_CELL)) for c in p)
        grid.setdefault(cell, []).append(p)

    found = []
    for a, b in edges:
        lo = [int(math.floor(min(a[i], b[i]) / T_JUNCTION_CELL)) for i in range(3)]
        hi = [int(math.floor(max(a[i], b[i]) / T_JUNCTION_CELL)) for i in range(3)]
        d = [b[i] - a[i] for i in range(3)]
        length2 = sum(c * c for c in d)
        hit = None
        for cx in range(lo[0], hi[0] + 1):
            for cy in range(lo[1], hi[1] + 1):
                for cz in range(lo[2], hi[2] + 1):
                    for p in grid.get((cx, cy, cz), ()):
                        if p == a or p == b:
                            continue
                        t = sum((p[i] - a[i]) * d[i] for i in range(3)) / length2
                        if t <= 1e-4 or t >= 1 - 1e-4:
                            continue
                        off = [p[i] - (a[i] + t * d[i]) for i in range(3)]
                        near = min(T_JUNCTION_SHARE * math.sqrt(length2), T_JUNCTION_DISTANCE)
                        if sum(c * c for c in off) < near * near:
                            hit = p
                            break
                    if hit:
                        break
                if hit:
                    break
        if hit:
            found.append(hit)
    return found


# ---------------------------------------------------------------------------
# The preview: the scene as the cart draws it, near enough (--preview)
#
# The same drawing the cart does, in numpy: the scene as converted (its
# colors in sRGB, its texels in the cart's 16 bits or palettes), every
# triangle both sides, Gouraud shading (the vertex colors blended across
# each triangle in screen space), textures in perspective with no mipmaps,
# a 16-bit depth buffer, cut-outs, glass drawn last, fog, and the frame in
# 16 bits of color, dithered. The camera drifts as the title's does
# (title.c), and the things that move move (scene.h, scene_mover_pose).

PREVIEW_W, PREVIEW_H = 320, 240
# Tiny3D's guard band (its viewport's guardBandScale, 2 by default):
# triangles are clipped where they reach this many half-screens from the
# middle, a screen's width past each edge.
GUARD_BAND = 2.0

# The title screen's lettering, as the cart draws it over the scene: two
# pictures the screen's size (scripts/lettering.py), beside this file or in
# the title's assets/. Without them, the title's box, outlined.
LETTERING = ("title.png", "press-start.png")
TITLE_BOX = (63, 27, 261, 77)       # Crown (NOTES, "the title's layout: Crown")
# What a TV shows of the picture, cropping this much at each edge: 5% is
# typical. Outlined, dashed, on the preview.
TV_CROP = 0.05
TITLE_BACKGROUND = (219, 219, 217)  # render.h: behind a scene that names no background
SWAY_DEGREES, SWAY_MS = 2.5, 14000  # title.c: the camera's drift
BOB_DEGREES, BOB_MS = 0.8, 9000
# The moments drawn: the camera as the file has it, then three along the drift
# (swung right, dipped, swung left).
PREVIEW_MOMENTS_MS = (0, 3500, 7000, 10500)
# The film (--film): one whole swing of the drift, at half the cart's rate.
FILM_SECONDS = SWAY_MS / 1000
FILM_FPS = 15
# The cart's dither, a 4 by 4 Bayer square, over the 5 bits a channel.
BAYER = ((0, 8, 2, 10), (12, 4, 14, 6), (3, 11, 1, 9), (15, 7, 13, 5))

# What the RDP spends, measured on the cart by the cost bench (fitted on its
# test scenes, 2026-12-24: it predicts the cart's own scenes within 8%). In
# nanoseconds. Texturing and fog add nothing a pixel; a triangle off the
# screen costs the RDP nothing. The bench is retired (2026-12-26, TITLE.md,
# "Step 5"); its test scenes, fit and runs are in git at 591a85e
# (software/title/cost/, scripts/cost-bench.sh, src/bench.c).
COST_NS = {
    "triangles": 1212.5,        # a triangle on the screen
    "rows": 1090.4,             # each row of pixels it covers: most of a scene's time
    "drawn_pixels": 50.6,       # an opaque pixel drawn
    "hidden_pixels": 19.1,      # one behind what's already there (read, not written)
    "glass_pixels": 54.6,       # a glass pixel, over what's behind it
    "loads": 42073.9,           # a texture loaded (every frame, for each surface with one)
    "load_bytes": 7.5,          # and each byte of it, palette included
    # The background, drawn without depth (cost/runs/2026-12-24-b: a row
    # costs a sixth, a pixel two fifths), scaled by 1.27 to what gallery 001
    # with its shell as background measured (cost/runs/2026-12-24-c: 12.80
    # ms, where these said 11.62), so the estimate errs safe. One scene:
    # to refit as more use background.
    "bg_triangles": 4552.6,
    "bg_rows": 216.2,
    "bg_pixels": 26.0,
}
# How much nearer than what's drawn over it the background may be before
# the preview says it's in front (depth units, of 65,536: things standing on
# the floor touch it).
BACKGROUND_SLIVER = 256

# A scene's share of a frame (ours):
# 33 ms at 30 frames a second, less the clear, the logo, a crossfade, and a
# margin.
SCENE_BUDGET_MS = 22.0

# A wave's cost is the CPU's, not the RDP's: moving each vertex, every
# frame, plain or with its folds lit (cost/runs/2026-12-24-d).
WAVE_US = {"plain": 0.75, "lit": 1.97}

np = None   # numpy, imported only for the preview: the build doesn't need it


def rotation_x(degrees):
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    return np.array([[1, 0, 0, 0], [0, c, -s, 0], [0, s, c, 0], [0, 0, 0, 1]], float)


def rotation_y(degrees):
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    return np.array([[c, 0, s, 0], [0, 1, 0, 0], [-s, 0, c, 0], [0, 0, 0, 1]], float)


def rotation_z(degrees):
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    return np.array([[c, -s, 0, 0], [s, c, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]], float)


def translation_matrix(x, y, z):
    m = np.eye(4)
    m[:3, 3] = (x, y, z)
    return m


def perspective(camera):
    f = 1 / math.tan(camera["yfov"] / 2)
    n, z = camera["znear"], camera["zfar"]
    return np.array([[f / camera["aspect"], 0, 0, 0], [0, f, 0, 0],
                     [0, 0, (z + n) / (n - z), 2 * z * n / (n - z)], [0, 0, -1, 0]], float)


def texture_rgba(texture):
    """A converted texture's texels, as the cart reads them: height x width x RGBA."""
    def from_rgba16(values):
        v = np.asarray(values, np.uint32)
        five = lambda x: ((x << 3) | (x >> 2)).astype(np.uint8)
        return np.stack([five((v >> 11) & 31), five((v >> 6) & 31), five((v >> 1) & 31),
                         ((v & 1) * 255).astype(np.uint8)], -1)
    w, h = texture["width"], texture["height"]
    texels = np.asarray(texture["texels"], np.uint8)
    if texture.get("soft_alpha"):
        if texture["color"]:
            rgba = texels.reshape(-1, 4)
        elif texture["soft_alpha"] == 8:
            i, a = texels[0::2], texels[1::2]
            rgba = np.stack([i, i, i, a], -1)
        else:
            i, a = (texels >> 4) * 17, (texels & 15) * 17
            rgba = np.stack([i, i, i, a], -1)
    elif texture["palette"] is not None:
        if texture["index_bits"] == 4:
            indices = np.stack([texels >> 4, texels & 15], -1).reshape(-1)
        else:
            indices = texels
        rgba = from_rgba16(texture["palette"])[indices]
    elif texture["color"]:
        rgba = from_rgba16((texels[0::2].astype(np.uint32) << 8) | texels[1::2])
    else:
        rgba = np.stack([texels, texels, texels, np.full_like(texels, 255)], -1)
    return rgba.reshape(h, w, 4).astype(np.float32)


def wrap_index(i, size, repeat, mirror):
    if mirror:
        i = np.mod(i, 2 * size)
        return np.where(i < size, i, 2 * size - 1 - i)
    return np.mod(i, size) if repeat else np.clip(i, 0, size - 1)


def sample(texture, rgba, u, v):
    """Texels at (u, v), glTF's texture coordinates: no mipmaps, so each pixel
    reads the full-size texture, filtered or nearest as its sampler says."""
    h, w = rgba.shape[:2]
    wrap_s = texture["wrap_s"] != WRAP_CLAMP, texture["wrap_s"] == WRAP_MIRROR
    wrap_t = texture["wrap_t"] != WRAP_CLAMP, texture["wrap_t"] == WRAP_MIRROR
    if texture["nearest"]:
        x = wrap_index(np.floor(u * w).astype(np.int64), w, *wrap_s)
        y = wrap_index(np.floor(v * h).astype(np.int64), h, *wrap_t)
        return rgba[y, x]
    fu, fv = u * w - 0.5, v * h - 0.5
    x0, y0 = np.floor(fu).astype(np.int64), np.floor(fv).astype(np.int64)
    ax, ay = (fu - x0)[:, None], (fv - y0)[:, None]
    xa, xb = wrap_index(x0, w, *wrap_s), wrap_index(x0 + 1, w, *wrap_s)
    ya, yb = wrap_index(y0, h, *wrap_t), wrap_index(y0 + 1, h, *wrap_t)
    top = rgba[ya, xa] * (1 - ax) + rgba[ya, xb] * ax
    bottom = rgba[yb, xa] * (1 - ax) + rgba[yb, xb] * ax
    return top * (1 - ay) + bottom * ay


class Frame:
    """One frame being drawn: color, depth (16 bits), and what it cost."""

    def __init__(self, background):
        self.color = np.empty((PREVIEW_H, PREVIEW_W, 3), np.float32)
        self.color[:] = background
        self.depth = np.full((PREVIEW_H, PREVIEW_W), 65536, np.int32)
        self.pixels = 0
        self.glass_pixels = 0
        self.beyond_guard = 0
        # What the rasterizer is handed, as COST_NS counts it.
        self.triangles = 0          # triangles with a pixel on the screen
        self.rows = 0               # their rows of pixels, summed
        self.textured_pixels = 0
        self.fog_pixels = 0
        self.hidden_pixels = 0      # opaque pixels behind what's drawn (cheaper: not written)
        # The background, drawn first without depth: what it costs, how near
        # it is at each pixel (to check it's behind what's drawn after it).
        self.bg_triangles = 0
        self.bg_rows = 0
        self.bg_pixels = 0
        self.bg_depth = np.full((PREVIEW_H, PREVIEW_W), 65536, np.int32)
        self.in_front = 0           # pixels where the background is nearer than what's drawn over it

    background = False              # set while the background is drawn
    shade_color = None             # set while a two-color mesh is drawn

    def triangle(self, clip, carried, texture, rgba, glass, fog_color):
        """One triangle, in clip space, cut at the near plane first. `carried`
        is what's blended across it, a row for each corner: color, then
        texture coordinates, glass's alpha and fog, where there are any."""
        # Past the cart's guard band (Tiny3D clips there, a screen's width
        # past each edge, and a triangle it clips has its texture and
        # shading slide: a flat stretch, a seam), on the screen at all.
        w = np.maximum(clip[:, 3], 1e-9)
        x, y = clip[:, 0] / w, clip[:, 1] / w
        if ((np.abs(x) > GUARD_BAND) | (np.abs(y) > GUARD_BAND)).any() and (clip[:, 3] > 0).all() \
                and not ((x > 1).all() or (x < -1).all() or (y > 1).all() or (y < -1).all()):
            self.beyond_guard += 1
        if (clip[:, 2] + clip[:, 3] >= 0).all():
            self.raster(clip, carried, texture, rgba, glass, fog_color)
            return
        # Sutherland-Hodgman against the near plane, z >= -w: everything
        # carried is linear in clip space, so it's cut there.
        kept = []
        for k in range(3):
            j = (k + 1) % 3
            dp, dq = clip[k, 2] + clip[k, 3], clip[j, 2] + clip[j, 3]
            if dp >= 0:
                kept.append((clip[k], carried[k]))
            if (dp >= 0) != (dq >= 0):
                t = dp / (dp - dq)
                kept.append((clip[k] + t * (clip[j] - clip[k]), carried[k] + t * (carried[j] - carried[k])))
        for k in range(1, len(kept) - 1):
            fan = (kept[0], kept[k], kept[k + 1])
            self.raster(np.array([f[0] for f in fan]), np.array([f[1] for f in fan]),
                        texture, rgba, glass, fog_color)

    def raster(self, clip, carried, texture, rgba, glass, fog_color):
        colors = carried[:, 0:3]
        column = 3
        uvs = alphas = fogs = None
        if texture is not None:
            uvs, column = carried[:, column:column + 2], column + 2
        if glass:
            alphas, column = carried[:, column], column + 1
        if fog_color is not None:
            fogs = carried[:, column]
        w = clip[:, 3]
        if (w <= 1e-9).any():
            return
        x = (clip[:, 0] / w + 1) * 0.5 * PREVIEW_W
        y = (1 - clip[:, 1] / w) * 0.5 * PREVIEW_H
        z = (clip[:, 2] / w + 1) * 0.5
        x0, x1 = max(0, int(math.floor(x.min()))), min(PREVIEW_W - 1, int(math.ceil(x.max())))
        y0, y1 = max(0, int(math.floor(y.min()))), min(PREVIEW_H - 1, int(math.ceil(y.max())))
        if x0 > x1 or y0 > y1:
            return
        det = (y[1] - y[2]) * (x[0] - x[2]) + (x[2] - x[1]) * (y[0] - y[2])
        if abs(det) < 1e-12:
            return
        px, py = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
        l0 = ((y[1] - y[2]) * (px - x[2]) + (x[2] - x[1]) * (py - y[2])) / det
        l1 = ((y[2] - y[0]) * (px - x[2]) + (x[0] - x[2]) * (py - y[2])) / det
        l2 = 1 - l0 - l1
        inside = (l0 >= 0) & (l1 >= 0) & (l2 >= 0)
        if not inside.any():
            return
        rows, cols = np.nonzero(inside)
        if self.background:
            self.bg_triangles += 1
            self.bg_rows += len(np.unique(rows))
        else:
            self.triangles += 1
            self.rows += len(np.unique(rows))
        rows, cols = rows + y0, cols + x0
        l = np.stack([l0[inside], l1[inside], l2[inside]], -1)
        depth = np.floor(np.clip(l @ z, 0, 1) * 65535).astype(np.int32)
        if self.background:
            # No depth test, none written: each pixel drawn, over what's there.
            self.bg_pixels += len(depth)
            self.bg_depth[rows, cols] = np.minimum(self.bg_depth[rows, cols], depth)
            nearer = np.ones(len(depth), bool)
        else:
            if glass:
                self.glass_pixels += len(depth)
            else:
                self.pixels += len(depth)
            if texture is not None:
                self.textured_pixels += len(depth)
            if fogs is not None:
                self.fog_pixels += len(depth)
            nearer = depth < self.depth[rows, cols]
        if not glass:
            self.hidden_pixels += int((~nearer).sum())
        if not nearer.any():
            return
        rows, cols, l, depth = rows[nearer], cols[nearer], l[nearer], depth[nearer]
        shade = l @ colors                                     # in screen space, as the RDP does
        if texture is not None:
            # In perspective: u/w and 1/w are what's linear on the screen.
            inverse = 1 / w
            uw = l @ (uvs * inverse[:, None])
            texel = sample(texture, rgba, uw[:, 0] / (l @ inverse), uw[:, 1] / (l @ inverse))
            if texture["cutout"]:
                there = texel[:, 3] >= 128
                rows, cols, l, depth, shade, texel = (a[there] for a in (rows, cols, l, depth, shade, texel))
            if self.shade_color is not None:
                low = np.asarray(self.shade_color, np.float32)
                rgb = low + (shade - low) * texel[:, :3] / 255
            else:
                rgb = texel[:, :3] * shade / 255
        else:
            rgb = shade
        if fogs is not None:
            f = np.clip(l @ fogs, 0, 1)[:, None]
            rgb = rgb * (1 - f) + np.asarray(fog_color, np.float32) * f
        if glass:
            a = (l @ alphas / 255)[:, None]
            if texture is not None:
                a = a * texel[:, 3:4] / 255             # times the texture's own
            self.color[rows, cols] = rgb * a + self.color[rows, cols] * (1 - a)
        elif self.background:
            self.color[rows, cols] = rgb
        else:
            self.color[rows, cols] = rgb
            self.depth[rows, cols] = depth


def draw_frame(scene, rgbas, now_ms):
    """The scene at a moment: the camera drifted, the movers moved."""
    camera = scene["camera"]
    sway = SWAY_DEGREES * math.sin(2 * math.pi * (now_ms % SWAY_MS) / SWAY_MS)
    bob = BOB_DEGREES * math.sin(2 * math.pi * (now_ms % BOB_MS) / BOB_MS)
    anchor = np.array(scene["focus"], float)
    center = anchor[:3, 3]
    drift = (translation_matrix(*center) @ rotation_y(sway) @ rotation_x(bob)
             @ translation_matrix(*(-center)))
    view = np.array(camera["view"], float) @ drift
    projection = perspective(camera)

    models = [np.eye(4)]
    for mover in scene["movers"]:
        looked = np.eye(4)
        for b in mover["behaviors"]:
            if b["kind"] == "look":
                across, up = look_angles(b, now_ms)
                looked = looked @ rotation_y(across) @ rotation_x(up)
        # As render.c's behavior_move: a phase starts the cycle that far in,
        # and a swing or a rock starts at the widest of its arc (cos).
        period = int(mover["swing_seconds"] * 1000)
        ahead = int(mover["swing_phase"] * period)
        degrees = mover["swing_degrees"] * math.cos(2 * math.pi * ((now_ms + ahead) % period) / period) if period else 0.0
        roll = mover["roll_radius"] * math.radians(degrees)
        slide_period = int(mover["slide_seconds"] * 1000)
        slide_ahead = int(mover["slide_phase"] * slide_period)
        slide = mover["slide_meters"] * (((now_ms + slide_ahead) % slide_period) / slide_period if slide_period else 0.0)
        spin_period = int(mover["spin_seconds"] * 1000)
        spin = 360 * (now_ms % spin_period) / spin_period if spin_period else 0.0
        frame = (models[mover["parent"]] @ np.array(mover["local"], float) if mover["parent"]
                 else np.array(mover["matrix"], float))
        models.append(frame @ translation_matrix(slide, 0, roll) @ rotation_x(degrees) @ rotation_z(spin) @ looked)

    frame = Frame(scene["background"] or TITLE_BACKGROUND)
    fog = scene["fog"]

    def draw(mesh, model):
        world_to_eye = view @ model
        local = np.array(mesh["drawn_positions"], float)
        mover = scene["movers"][mesh["mover"] - 1] if mesh["mover"] else None
        if mover and mover["wave_meters"]:
            # As scene.h's scene_wave: along Z, growing as it hangs lower,
            # a sine traveling along X.
            period = int(mover["wave_seconds"] * 1000)
            phase = (now_ms % period) / period if period else 0.0
            hang = np.clip(-local[:, 1] / mover["wave_depth"], 0, 1)
            along = 2 * np.pi * (local[:, 0] / mover["wave_length"] - phase)
            local[:, 2] += mover["wave_meters"] * hang * np.sin(along)
        eye = (world_to_eye @ np.c_[local, np.ones(len(local))].T).T
        clip = (projection @ eye.T).T
        colors = np.array(mesh["colors"], np.float32)
        if mesh.get("normals") is not None:
            # Lit, as Tiny3D lights it: each color times the ambient, plus
            # the light's color as much as it faces it, turned as it's drawn.
            direction, light_color, ambient = scene["light"]
            towards = np.array(direction, float) / np.linalg.norm(direction)
            facing = (np.array(mesh["normals"], float) @ model[:3, :3].T)
            facing /= np.linalg.norm(facing, axis=1)[:, None]
            amount = (np.array(ambient, float) / 255
                      + np.outer(np.maximum(0.0, facing @ towards), np.array(light_color, float) / 255))
            colors = (colors * np.minimum(amount, 1.0)).astype(np.float32)
        if mover and mover["wave_meters"] and mover["wave_shade"]:
            # The folds catch the light: brighter on one side of each
            # ripple, darker on the other, as the cloth's slope (the sine's
            # cosine), up to wave_shade either way.
            colors = colors * (1 + mover["wave_shade"] * hang * np.cos(along))[:, None]
            colors = np.minimum(colors, 255.0)
        texture = scene["textures"][mesh["texture"]] if mesh["texture"] >= 0 else None
        uvs = np.array(mesh["texcoords"], np.float32) if texture is not None else None
        alphas = np.array(mesh["alphas"], np.float32) if mesh["glass_alpha"] is not None else None
        fogs = None
        if fog is not None:
            fogs = np.clip((-eye[:, 2] - fog[0]) / max(1e-6, fog[1] - fog[0]), 0, 1).astype(np.float32)
        rgba = rgbas[mesh["texture"]] if texture is not None else None
        carried = np.column_stack([a for a in (colors, uvs, alphas, fogs) if a is not None])
        indices = mesh["indices"]
        frame.shade_color = mesh.get("shade_color")
        for t in range(0, len(indices), 3):
            k = indices[t:t + 3]
            frame.triangle(clip[k], carried[k], texture, rgba, mesh["glass_alpha"] is not None,
                           fog[2] if fog else None)

    # As render.c: the background first, without depth; then the room,
    # what moves, and the glass, the room's and the movers',
    # over all of it.
    frame.background = True
    for mesh in scene["meshes"]:
        if mesh.get("background"):
            draw(mesh, models[0])
    frame.background = False
    for glass in (False, True):
        for mover in range(len(models)):
            for mesh in scene["meshes"]:
                if mesh.get("background"):
                    continue
                if mesh["mover"] == mover and (mesh["glass_alpha"] is not None) == glass:
                    draw(mesh, models[mover])
    # The background must be behind everything drawn after it: where it's
    # nearer (by more than a sliver, for things standing on it), what's
    # drawn after covers it on the cart, though it should be hidden.
    drawn = frame.depth < 65536
    frame.in_front = int((drawn & (frame.bg_depth + BACKGROUND_SLIVER < frame.depth)).sum())
    return frame


def spend(scene, frame):
    """What the scene hands the RDP in a frame, as COST_NS counts it."""
    textured = [scene["textures"][m["texture"]] for m in scene["meshes"] if m["texture"] >= 0]
    return {
        "triangles": frame.triangles,
        "rows": frame.rows,
        "drawn_pixels": frame.pixels - frame.hidden_pixels,
        "hidden_pixels": frame.hidden_pixels,
        "glass_pixels": frame.glass_pixels,
        "loads": len(textured),
        "load_bytes": sum(len(t["texels"]) + 2 * len(t["palette"] or ()) for t in textured),
        "bg_triangles": frame.bg_triangles,
        "bg_rows": frame.bg_rows,
        "bg_pixels": frame.bg_pixels,
    }


def scene_ms(scene, frame):
    """The scene's time on the cart, estimated, in milliseconds."""
    counts = spend(scene, frame)
    return sum(COST_NS[k] * v for k, v in counts.items()) / 1e6


def lettering():
    """The lettering's pictures, as the cart has them (16 bits a pixel), or
    None where they can't be found."""
    from PIL import Image
    here = os.path.dirname(os.path.abspath(__file__))
    pictures = []
    for name in LETTERING:
        for folder in (here, os.path.join(here, "..", "..", "assets", "title")):
            path = os.path.join(folder, name)
            if os.path.exists(path):
                rgba = np.asarray(Image.open(path).convert("RGBA")).copy()
                five = np.round(rgba[:, :, :3].astype(np.float32) * 31 / 255).astype(np.uint8)
                rgba[:, :, :3] = (five << 3) | (five >> 2)
                pictures.append(rgba)
                break
        else:
            return None
    return pictures


def to_screen(frame, marks=True):
    """The frame in the cart's 16 bits a pixel, dithered; with marks, the
    title's lettering over it as the cart draws it, and, dashed, the edge of
    what a TV shows (TV_CROP)."""
    from PIL import Image, ImageDraw
    bayer = (np.array(BAYER, np.float32) + 0.5) / 16
    dither = np.tile(bayer, (PREVIEW_H // 4, PREVIEW_W // 4))[:, :, None]
    five = np.clip(np.floor(frame.color * 31 / 255 + dither), 0, 31).astype(np.uint8)
    pixels = ((five << 3) | (five >> 2)).astype(np.uint8)
    if not marks:
        return Image.fromarray(pixels, "RGB")
    pictures = lettering()
    if pictures is not None:
        for rgba in pictures:
            there = rgba[:, :, 3] >= 128
            pixels[there] = rgba[:, :, :3][there]
    x0, y0 = round(PREVIEW_W * TV_CROP), round(PREVIEW_H * TV_CROP)
    x1, y1 = PREVIEW_W - 1 - x0, PREVIEW_H - 1 - y0
    dash = (np.arange(max(PREVIEW_W, PREVIEW_H)) // 3) % 2 == 0
    gray = np.array((0x90, 0x90, 0x90), np.uint8)
    for x in range(x0, x1 + 1):
        if dash[x]:
            pixels[y0, x] = pixels[y1, x] = gray
    for y in range(y0, y1 + 1):
        if dash[y]:
            pixels[y, x0] = pixels[y, x1] = gray
    image = Image.fromarray(pixels, "RGB")
    if pictures is None:
        ImageDraw.Draw(image).rectangle(TITLE_BOX[:2] + (TITLE_BOX[2] - 1, TITLE_BOX[3] - 1), outline=(0x90, 0x90, 0x90))
    return image


def holes(frame):
    """Where the background shows through a gap in the scene: a pixel left
    undrawn with most of its eight neighbors drawn (a crack, a dropped
    triangle, a seam that opens), not the background a scene shows on
    purpose, around it."""
    empty = (frame.depth == 65536) & (frame.bg_depth == 65536)     # nothing drawn, background included
    padded = np.pad(~empty, 1, constant_values=False)
    drawn = sum(padded[1 + dy:1 + dy + PREVIEW_H, 1 + dx:1 + dx + PREVIEW_W].astype(np.int8)
                for dy in (-1, 0, 1) for dx in (-1, 0, 1) if dy or dx)
    return empty & (drawn >= 6)


def bare_edge(scene, frame):
    """Where the set runs out: pixels with nothing drawn, only the
    background color (Fable's edges.py, composition 001b), anywhere in the
    frame. Not only inside what a TV shows: an emulator, a capture, a TV
    that crops less, all show the whole of it (Nelson). None where the
    background is the scene's backdrop on purpose."""
    if scene["framing"]["backdrop"]:
        return None
    return (frame.depth == 65536) & (frame.bg_depth == 65536)


def marked_bare(scene, frame, image):
    """The image with where the set runs out in magenta."""
    bare = bare_edge(scene, frame)
    if bare is None or not bare.any():
        return image
    from PIL import Image
    pixels = np.array(image)
    pixels[bare] = (255, 0, 255)
    return Image.fromarray(pixels)


def edges_report(scene, frames):
    framing = scene["framing"]
    moved = ", ".join(f"{k} {framing[k]:g}" for k in ("pan", "tilt", "dolly") if framing[k] != FRAMING_KEYS[k])
    lines = [f"  framing (shot.json): {moved}"] if moved else []
    if framing["backdrop"]:
        return lines + ["  the set's edge: not checked (shot.json: the background is the backdrop)"]
    worst = max(int(bare_edge(scene, f).sum()) for f in frames)
    if worst:
        lines.append(f"  WARNING: the set runs out in the frame: "
                     f"{worst:,} pixels of nothing but the background color, at worst, in magenta on the "
                     f"pictures. Build the set further, or frame it closer (or, if the background is meant to "
                     f"show, shot.json: \"backdrop\": true)")
    else:
        lines.append("  the set's edge: none showing, anywhere in the frame")
    return lines


# Room to reframe: how much more set a scene needs than its framing shows,
# so we can still move it a little later without asking its maker again.
# Its set must still fill the frame with the framing moved this many
# pixels each way, and the camera this many times as far back.
ROOM_PX = 24
ROOM_DOLLY = 1.1
ROOM_MOVES = (("left", {"pan": -ROOM_PX}), ("right", {"pan": ROOM_PX}), ("up", {"tilt": -ROOM_PX}),
              ("down", {"tilt": ROOM_PX}), ("further", {"dolly": ROOM_DOLLY}))


def moved(scene, move):
    """The scene with its framing moved a little more (pan, tilt, dolly)."""
    import copy
    camera = copy.deepcopy(scene["camera"])
    reframe(camera, scene["focus"], dict(FRAMING_KEYS, **move))
    return dict(scene, camera=camera)


def room_check(scene, rgbas, out=None):
    """For each way of moving the framing (ROOM_MOVES): the most pixels of
    bare set at any of the preview's moments. With out, the moves that ran
    out drawn there, the bare set in magenta."""
    if scene["framing"]["backdrop"]:
        return None
    short, pictures = {}, []
    for name, move in ROOM_MOVES:
        test = moved(scene, move)
        worst, worst_frame = 0, None
        for ms in PREVIEW_MOMENTS_MS:
            frame = draw_frame(test, rgbas, ms)
            count = int(bare_edge(test, frame).sum())
            if count > worst:
                worst, worst_frame = count, frame
        short[name] = worst
        if worst and out is not None:
            pictures.append((name, marked_bare(test, worst_frame, to_screen(worst_frame))))
    if pictures and out is not None:
        from PIL import Image, ImageDraw
        sheet = Image.new("RGB", (len(pictures) * (PREVIEW_W + 4), PREVIEW_H + 14), (40, 40, 40))
        pen = ImageDraw.Draw(sheet)
        for k, (name, image) in enumerate(pictures):
            pen.text((k * (PREVIEW_W + 4) + 3, 1), f"moved {name}", fill=(230, 230, 230))
            sheet.paste(image, (k * (PREVIEW_W + 4), 14))
        sheet.resize((sheet.width * 2, sheet.height * 2), Image.NEAREST).save(out)
    return short


def room_report(short, out=None):
    target = f"{ROOM_PX} px each way, {ROOM_DOLLY - 1:.0%} further back"
    if short is None:
        return f"  room to reframe ({target}): not checked (shot.json: the background is the backdrop)"
    if not any(short.values()):
        return f"  room to reframe ({target}): enough, every way"
    each = ", ".join(f"{name} {'ok' if n == 0 else f'{n:,} pixels short'}" for name, n in short.items())
    return (f"  WARNING: room to reframe ({target}): {each}. Build the set further that way"
            + (f" (in magenta in {out})" if out else ""))


def holes_report(found):
    """found: (moment in ms, number of hole pixels) for each moment with any."""
    if not found:
        return "  holes: none (no background showing through a gap)"
    worst = max(found, key=lambda f: f[1])
    return (f"  holes: background shows through gaps at {len(found)} of the moments drawn, at most "
            f"{worst[1]} pixels (at {worst[0] / 1000:.1f} s): cracks, a triangle missing, or a notch a "
            f"pixel wide in an outline against the background (--film marks where)")


def preview(scene, out):
    """Draws the scene at the moments of PREVIEW_MOMENTS_MS into one picture,
    and says what it counted."""
    global np
    try:
        import numpy
        from PIL import Image
    except ImportError:
        sys.exit("glb2scene: the preview needs numpy and Pillow: pip install numpy pillow")
    np = numpy
    rgbas = [texture_rgba(t) for t in scene["textures"]]
    frames = [draw_frame(scene, rgbas, ms) for ms in PREVIEW_MOMENTS_MS]
    screens = [marked_bare(scene, f, to_screen(f)) for f in frames]
    # One picture: the first moment doubled (each of the cart's pixels a
    # 2 by 2 block, so they can be seen), then all four at the cart's size.
    gap = 8
    sheet = Image.new("RGB", (2 * PREVIEW_W, 4 * PREVIEW_H + gap), (40, 40, 40))
    sheet.paste(screens[0].resize((2 * PREVIEW_W, 2 * PREVIEW_H), Image.NEAREST), (0, 0))
    for k, screen in enumerate(screens):
        sheet.paste(screen, ((k % 2) * PREVIEW_W, 2 * PREVIEW_H + gap + (k // 2) * PREVIEW_H))
    sheet.save(out)
    found = [(ms, int(holes(f).sum())) for ms, f in zip(PREVIEW_MOMENTS_MS, frames)]
    room_out = out.rsplit(".", 1)[0] + "-room.png"
    scene["room"] = (room_check(scene, rgbas, room_out), room_out)
    return frames, [f for f in found if f[1]]


def film(scene, out):
    """One whole swing of the drift, with what moves moving, as an animated
    GIF at the cart's size; and the time and the holes over every frame."""
    global np
    try:
        import numpy
        from PIL import Image
    except ImportError:
        sys.exit("glb2scene: the film needs numpy and Pillow: pip install numpy pillow")
    np = numpy
    rgbas = [texture_rgba(t) for t in scene["textures"]]
    images, frames, found = [], [], []
    marked = None
    count = int(FILM_SECONDS * FILM_FPS)
    for k in range(count):
        ms = int(k * 1000 / FILM_FPS)
        frame = draw_frame(scene, rgbas, ms)
        image = marked_bare(scene, frame, to_screen(frame))
        gaps = holes(frame)
        if gaps.any():
            found.append((ms, int(gaps.sum())))
            if marked is None or found[-1][1] >= max(f[1] for f in found):
                marked = image.copy()
                pixels = marked.load()
                for y, x in zip(*np.nonzero(gaps)):
                    pixels[int(x), int(y)] = (255, 0, 255)
        images.append(image.convert("P", palette=Image.ADAPTIVE))
        frames.append(frame)
    images[0].save(out, save_all=True, append_images=images[1:], duration=int(1000 / FILM_FPS), loop=0)
    if marked is not None:
        marked.resize((2 * PREVIEW_W, 2 * PREVIEW_H), Image.NEAREST).save(out.rsplit(".", 1)[0] + "-holes.png")
    return frames, found


def preview_report(scene, frames):
    """The scene's time on the cart, estimated, at the worst of the moments
    drawn, and where it goes."""
    count = len(frames)
    worst = max(frames, key=lambda f: scene_ms(scene, f))
    counts = spend(scene, worst)
    ms = {k: COST_NS[k] * v / 1e6 for k, v in counts.items()}
    total = sum(ms.values())
    screen = PREVIEW_W * PREVIEW_H
    in_file = sum(len(m["indices"]) // 3 for m in scene["meshes"])
    verdict = "within" if total <= SCENE_BUDGET_MS else "OVER"
    return "\n".join([
        f"  the scene's time on the cart, estimated: {total:.1f} ms, {verdict} its {SCENE_BUDGET_MS:.0f} ms "
        f"(at the worst of the {count} moments drawn; the estimate is good to about 8%)",
        f"    triangles   {ms['triangles']:5.1f} ms   {counts['triangles']:,} on the screen, of {in_file:,} in the file",
        f"    their rows  {ms['rows']:5.1f} ms   {counts['rows']:,} rows of pixels: a triangle costs most by its height",
        f"    pixels      {ms['drawn_pixels'] + ms['hidden_pixels']:5.1f} ms   "
        f"{counts['drawn_pixels'] / screen:.1f} screens drawn, {counts['hidden_pixels'] / screen:.1f} hidden behind "
        f"what's already there",
        f"    glass       {ms['glass_pixels']:5.1f} ms   {counts['glass_pixels'] / screen:.1f} screens",
        f"    textures    {ms['loads'] + ms['load_bytes']:5.1f} ms   {counts['loads']} loads a frame, "
        f"{counts['load_bytes'] / 1024:.0f} KB ({len(scene['textures'])} textures, at most {MAX_TEXTURES})",
    ] + ([
        f"    background  {ms['bg_triangles'] + ms['bg_rows'] + ms['bg_pixels']:5.1f} ms   "
        f"{counts['bg_triangles']:,} triangles, {counts['bg_rows']:,} rows, {counts['bg_pixels'] / screen:.1f} screens, "
        f"drawn first without depth",
    ] if counts["bg_triangles"] else []) + ([
        f"  WARNING: the background is in front of what's drawn after it, at {max(f.in_front for f in frames):,} "
        f"pixels at worst: on the cart those things show through it. Only what's behind everything can be "
        f"background.",
    ] if any(f.in_front for f in frames) else []) + ([
        f"  WARNING: {max(f.beyond_guard for f in frames)} triangles on the screen reach past the cart's guard band "
        f"(a screen's width past its edge), at worst. The cart clips them, and their texture and shading slide "
        f"(a flat stretch, a seam) where the preview draws them true: cut them smaller",
    ] if any(f.beyond_guard for f in frames) else []) + wave_report(scene) + edges_report(scene, frames))


def wave_report(scene):
    """What the waves cost the CPU (not the RDP, so not in the time above)."""
    vertices = {"plain": 0, "lit": 0}
    for slot, mover in enumerate(scene["movers"], 1):
        if mover["wave_meters"]:
            count = sum(len(m["drawn_positions"]) for m in scene["meshes"] if m["mover"] == slot)
            vertices["lit" if mover["wave_shade"] else "plain"] += count
    if not any(vertices.values()):
        return []
    cpu_ms = sum(WAVE_US[k] * v for k, v in vertices.items()) / 1000
    return [f"  waves: the CPU's time, not the RDP's: about {cpu_ms:.1f} ms a frame, moving "
            f"{sum(vertices.values()):,} vertices ({WAVE_US['plain']} us each, {WAVE_US['lit']} lit); "
            f"the CPU waits most of each frame"]


def summary(scene):
    triangles = sum(len(m["indices"]) // 3 for m in scene["meshes"])
    vertices = sum(len(m["positions"]) for m in scene["meshes"])
    # How many of each size, largest first (Nelson: a size each made the line
    # too long to read).
    counts = {}
    for t in scene["textures"]:
        size = (t["width"], t["height"])
        counts[size] = counts.get(size, 0) + 1
    sizes = ", ".join(f"{n} at {w}x{h}" for (w, h), n in sorted(counts.items(), key=lambda kv: (-kv[0][0] * kv[0][1], kv[0])))
    textures = f"{len(scene['textures'])} textures ({sizes})" if counts else "no textures"
    edges = scene["edges"]
    return (f"{len(scene['meshes'])} meshes, {triangles} triangles, {vertices} vertices, {textures}; "
            f"starts {edges['start']}, ends {edges['end']}")


def main():
    mode = sys.argv[1] if len(sys.argv) in (3, 4) and sys.argv[1] in ("--preview", "--film") else None
    previewing = mode is not None
    if not previewing and (len(sys.argv) != 3 or not sys.argv[2].endswith(".scene")):
        sys.exit(__doc__.split("\n\n")[1] + "\n" + __doc__.split("\n\n")[4]
                 + "\n    glb2scene.py --film SCENE.glb [OUT.gif]")
    source = sys.argv[2] if previewing else sys.argv[1]
    try:
        scene = read_scene(source)
    except SceneError as e:
        sys.exit(f"glb2scene: {e}")
    camera = scene["camera"]
    if previewing:
        stem = source.rsplit(".", 1)[0]
        if mode == "--film":
            out = sys.argv[3] if len(sys.argv) == 4 else stem + "-film.gif"
            frames, found = film(scene, out)
            what = f"{len(frames)} frames, {FILM_SECONDS:.0f} s at {FILM_FPS} a second"
        else:
            out = sys.argv[3] if len(sys.argv) == 4 else stem + "-preview.png"
            frames, found = preview(scene, out)
            what = "four moments"
        print(f"glb2scene: {source}: wrote {out} ({what}); depth {camera['znear']:.2f} to {camera['zfar']:.2f} m")
        print(preview_report(scene, frames))
        if "room" in scene:
            short, room_out = scene["room"]
            print(room_report(short, room_out if short and any(short.values()) else None))
        print(holes_report(found) + (f"; marked in {out.rsplit('.', 1)[0]}-holes.png"
                                     if found and mode == "--film" else ""))
    else:
        out = sys.argv[2]
        write_scene_file(scene, out)
        print(f"glb2scene: {source}: {summary(scene)}; depth {camera['znear']:.2f} to {camera['zfar']:.2f} m")
    junctions = t_junctions(scene["meshes"])
    if junctions:
        where = ", ".join(f"({p[0]:.2f}, {p[1]:.2f}, {p[2]:.2f})" for p in junctions[:4])
        print(f"glb2scene: warning: {len(junctions)} T-junctions, where cracks can show (a vertex partway along "
              f"another triangle's edge), at {where}{' and more' if len(junctions) > 4 else ''}", file=sys.stderr)


if __name__ == "__main__":
    main()
