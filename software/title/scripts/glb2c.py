#!/usr/bin/env python3
"""A scene for the title screen, from a .glb to C.

    glb2c.py SCENE.glb NAME OUT.c

writes OUT.c, defining `const scene_t scene_NAME` (src/scene.h): the scene's
triangles in world space, with their colours and texture coordinates, its
textures (grey, or in colour, or cut out), the camera, where the umbrella
goes (or, without one, the point the camera drifts round), and the objects
that move: a node with a swing in its extras (swing_degrees,
swing_seconds, and roll_radius for a rocker) rocks about its own X axis,
with everything under it; one with a slide (slide_metres, slide_seconds)
slides along its own X axis that far and back to the start, over and over
(steps moving on by one step). A material whose base colour's alpha is
under 1 is glass: drawn last, blended with what's behind it, that alpha
times each vertex colour's own. The rules a .glb
must follow are in art/scenes/REQUIREMENTS.md.

Python's standard library only, so it runs wherever the title builds."""

import json
import math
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


# The most textures a scene can have (REQUIREMENTS.md; render_t3d.c's
# MAX_TEXTURES): each costs a load a frame, about 50 µs.
MAX_TEXTURES = 32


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
    return gltf, binary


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


def transform_point(m, p):
    x, y, z = p
    return tuple(m[r][0] * x + m[r][1] * y + m[r][2] * z + m[r][3] for r in range(3))


def column_major(m):
    """For glLoadMatrixf / glMultMatrixf."""
    return [m[r][c] for c in range(4) for r in range(4)]


def is_mover(node):
    extras = node.get("extras", {})
    return "swing_degrees" in extras or "slide_metres" in extras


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
# Colours


def linear_to_srgb(v):
    """glTF's vertex colours and factors are linear; the N64 shows what's in
    its framebuffer, so it gets sRGB."""
    v = min(max(v, 0.0), 1.0)
    if v <= 0.0031308:
        return v * 12.92
    return 1.055 * v ** (1 / 2.4) - 0.055


def to_byte(v):
    return int(round(min(max(v, 0.0), 1.0) * 255))


# ---------------------------------------------------------------------------
# Textures: PNG, decoded here (8 bits a channel). A grey one is kept as
# grey, 8 bits a texel (I8); one in colour, as 16 bits a texel (RGBA16:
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
            width, height, depth, colour_type, _, _, interlace = struct.unpack(">IIBBBBB", body)
        elif kind == b"IDAT":
            idat += body
        elif kind == b"PLTE":
            plte = body
        elif kind == b"tRNS":
            trns = body
        offset += 12 + length
    if interlace != 0:
        raise SceneError("textures must be PNG, not interlaced")
    if colour_type == 3:
        # A palette: 1, 2, 4 or 8 bits an index, packed, high bits first.
        if depth not in (1, 2, 4, 8):
            raise SceneError(f"a palette PNG of {depth} bits a pixel")
        channels = 1
        row_bytes = (width * depth + 7) // 8
    else:
        if depth != 8:
            raise SceneError("textures must be 8-bit PNG (or with a palette)")
        channels = {0: 1, 2: 3, 4: 2, 6: 4}.get(colour_type)
        if channels is None:
            raise SceneError("textures must be grey, RGB or palette PNG")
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
    if colour_type == 3:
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
    """A colour as the N64 keeps it in 16 bits, high byte first: five bits
    each of red, green and blue, and one of alpha (there, or not)."""
    value = (round(r * 31 / 255) << 11) | (round(g * 31 / 255) << 6) | (round(b * 31 / 255) << 1) | (a >= 128)
    return [value >> 8, value & 0xFF]


def read_texture(gltf, binary, index):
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
    if palette is not None:
        # A palette, kept as it is: each texel an index (4 bits for up to 16
        # colours, 8 for up to 256), the colours in 16 bits each, as the
        # N64's palettes are. With a palette in use, the indices get half of
        # the texture memory; the palette has the other half.
        bits = 4 if len(palette) <= 16 else 8
        if len(palette) > 256:
            raise SceneError(f"texture {index}: a palette of {len(palette)} colours, more than 256")
        if width * height * bits // 8 > TMEM_BYTES // 2:
            raise SceneError(f"texture {index}: {width}x{height} at {bits} bits a texel doesn't fit the half "
                             f"of the texture memory a palette leaves ({TMEM_BYTES // 2} bytes)")
        if bits == 4:
            texels = [(indices[i] << 4) | indices[i + 1] for i in range(0, len(indices), 2)]
        else:
            texels = list(indices)
        colours = [rgba16(*palette[k]) if k < len(palette) else [0, 0] for k in range(16 if bits == 4 else len(palette))]
        used = set(indices)
        return dict(wrap, width=width, height=height, texels=texels, colour=True,
                    cutout=any(palette[k][3] < 128 for k in used),
                    palette=[(hi << 8) | lo for hi, lo in colours], index_bits=bits)
    # Cut out: some texels not there (alpha under a half). Those are drawn
    # in 16 bits, with one bit of alpha, grey or not, and the mesh with
    # them is drawn with the alpha compared, so the gaps show what's behind.
    cutout = any(a < 128 for r, g, b, a in pixels)
    colour = cutout or any(r != g or g != b for r, g, b, a in pixels)
    if colour:
        texels = [byte for r, g, b, a in pixels for byte in rgba16(r, g, b, a)]
    else:
        texels = [r for r, g, b, a in pixels]
    if len(texels) > TMEM_BYTES:
        raise SceneError(f"texture {index}: {width}x{height}{' in colour' if colour else ''} "
                         "doesn't fit the N64's 4 KB of texture memory")
    return dict(wrap, width=width, height=height, texels=texels, colour=colour, cutout=cutout,
                palette=None, index_bits=0)


# ---------------------------------------------------------------------------
# The scene


def read_scene(path):
    gltf, binary = read_glb(path)
    nodes = world_matrices(gltf)

    textures = []
    texture_slot = {}           # glTF texture index -> ours

    meshes = []
    movers = []                 # node indices, in the order they're first met
    mover_world = {index: world for index, world, _ in nodes}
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
                if mover not in movers:
                    movers.append(mover)
                mover_slot = movers.index(mover) + 1
                into_mover = rigid_inverse(mover_world[mover])
                drawn = [transform_point(into_mover, p) for p in positions]
            count = len(positions)

            material = gltf["materials"][primitive["material"]] if "material" in primitive else {}
            pbr = material.get("pbrMetallicRoughness", {})
            factor = pbr.get("baseColorFactor", (1.0, 1.0, 1.0, 1.0))
            glass_alpha = factor[3] if len(factor) > 3 and factor[3] < 1.0 else None

            if "COLOR_0" in attributes:
                colours = read_accessor(gltf, binary, attributes["COLOR_0"])
            else:
                colours = [(1.0, 1.0, 1.0)] * count
            # Glass takes its alpha from the material, times each vertex's own
            # (so it can be clearer in places, and less clear in others).
            alphas = None
            if glass_alpha is not None:
                alphas = [to_byte(glass_alpha * (c[3] if len(c) > 3 else 1.0)) for c in colours]
            colours = [
                tuple(to_byte(linear_to_srgb(c[i] * factor[i])) for i in range(3)) for c in colours
            ]

            texture = -1
            texcoords = None
            if "baseColorTexture" in pbr:
                source = pbr["baseColorTexture"]["index"]
                if source not in texture_slot:
                    texture_slot[source] = len(textures)
                    textures.append(read_texture(gltf, binary, source))
                texture = texture_slot[source]
                coord_set = pbr["baseColorTexture"].get("texCoord", 0)
                texcoords = read_accessor(gltf, binary, attributes[f"TEXCOORD_{coord_set}"])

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
                "colours": colours,
                "alphas": alphas,
                "texcoords": texcoords,
                "indices": indices,
                "texture": texture,
            })

    camera = None
    umbrella = None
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
            umbrella = world
        if node.get("name") == "focus":
            focus = world
    if camera is None:
        raise SceneError("no camera: the brief asks for one, on a node named camera")

    fit_depth_range(meshes, camera)
    # Where the camera drifts round: the umbrella, if there is one; if not,
    # the empty named focus (or the world's origin).
    anchor = umbrella or focus or identity()
    mover_list = []
    for index in movers:
        extras = gltf["nodes"][index]["extras"]
        mover_list.append({
            "matrix": mover_world[index],
            "swing_degrees": float(extras.get("swing_degrees", 0.0)),
            "swing_seconds": float(extras.get("swing_seconds", 3.0)),
            "roll_radius": float(extras.get("roll_radius", 0.0)),
            "slide_metres": float(extras.get("slide_metres", 0.0)),
            "slide_seconds": float(extras.get("slide_seconds", 1.0)),
        })
    # The scene's own settings, from its extras (Blender's scene properties):
    # fog_near and fog_far in metres, fog_colour and background as sRGB hex.
    extras = gltf["scenes"][gltf.get("scene", 0)].get("extras", {})
    fog = None
    if float(extras.get("fog_far", 0.0)) > 0.0:
        fog = (float(extras.get("fog_near", 0.0)), float(extras["fog_far"]), hex_colour(extras["fog_colour"]))
        if any(m["glass_alpha"] is not None for m in meshes):
            raise SceneError("fog and glass together: both are the vertices' alpha, so a scene has one or the other")
    background = hex_colour(extras["background"]) if "background" in extras else None
    if len(textures) > MAX_TEXTURES:
        raise SceneError(f"{len(textures)} textures, more than {MAX_TEXTURES} (REQUIREMENTS.md)")
    return {"meshes": meshes, "textures": textures, "camera": camera, "umbrella": anchor,
            "has_umbrella": umbrella is not None, "movers": mover_list, "fog": fog, "background": background}


def hex_colour(text):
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
# Writing C


def c_float(v):
    """A float literal C accepts: 1 becomes 1.0f, not 1f."""
    text = f"{v:.6g}"
    if "." not in text and "e" not in text:
        text += ".0"
    return text + "f"


def c_floats(values):
    return ", ".join(c_float(v) for v in values)


def c_rows(items, per_line):
    lines = []
    for n in range(0, len(items), per_line):
        lines.append("    " + ", ".join(items[n:n + per_line]) + ",")
    return "\n".join(lines)


def mover_field(mesh):
    out = f", .mover = {mesh['mover']}" if mesh["mover"] else ""
    if mesh["glass_alpha"] is not None:
        out += ", .glass = true"
    return out


def write_c(scene, name, source, out):
    lines = [
        f"// {source}, for the title screen: written by scripts/glb2c.py. Don't edit.",
        "",
        '#include "scene.h"',
        "",
    ]
    for t, texture in enumerate(scene["textures"]):
        texels = [str(v) for v in texture["texels"]]
        lines.append(f"static const uint8_t texels_{t}[] __attribute__((aligned(8))) = {{")
        lines.append(c_rows(texels, 16))
        lines.append("};")
        lines.append("")
        if texture["palette"] is not None:
            colours = [f"0x{v:04x}" for v in texture["palette"]]
            lines.append(f"static const uint16_t palette_{t}[] __attribute__((aligned(8))) = {{")
            lines.append(c_rows(colours, 8))
            lines.append("};")
            lines.append("")
    if scene["textures"]:
        lines.append(f"static const scene_texture_t textures[] = {{")
        for t, texture in enumerate(scene["textures"]):
            lines.append(
                f"    {{ .width = {texture['width']}, .height = {texture['height']}, .texels = texels_{t},"
                f" .repeat_s = {str(texture['wrap_s'] != WRAP_CLAMP).lower()},"
                f" .repeat_t = {str(texture['wrap_t'] != WRAP_CLAMP).lower()},"
                f" .mirror_s = {str(texture['wrap_s'] == WRAP_MIRROR).lower()},"
                f" .mirror_t = {str(texture['wrap_t'] == WRAP_MIRROR).lower()},"
                f" .nearest = {str(texture['nearest']).lower()}"
                f"{', .colour = true' if texture['colour'] else ''}"
                f"{', .cutout = true' if texture['cutout'] else ''}"
                + (f", .palette = palette_{t}, .palette_colours = {len(texture['palette'])},"
                   f" .index_bits = {texture['index_bits']}" if texture["palette"] is not None else "")
                + " },"
            )
        lines.append("};")
        lines.append("")

    for m, mesh in enumerate(scene["meshes"]):
        lines.append(f"// {mesh['name']}: {len(mesh['indices']) // 3} triangles")
        lines.append(f"static const float positions_{m}[] = {{")
        lines.append(c_rows([c_floats(p) for p in mesh["drawn_positions"]], 2))
        lines.append("};")
        lines.append(f"static const uint8_t colours_{m}[] = {{")
        alphas = mesh["alphas"] or [255] * len(mesh["colours"])
        lines.append(c_rows([", ".join(str(v) for v in c) + f", {a}" for c, a in zip(mesh["colours"], alphas)], 4))
        lines.append("};")
        if mesh["texcoords"] is not None:
            lines.append(f"static const float texcoords_{m}[] = {{")
            lines.append(c_rows([c_floats(t) for t in mesh["texcoords"]], 4))
            lines.append("};")
        lines.append(f"static const uint16_t indices_{m}[] = {{")
        lines.append(c_rows([str(i) for i in mesh["indices"]], 12))
        lines.append("};")
        lines.append("")

    lines.append("static const scene_mesh_t meshes[] = {")
    for m, mesh in enumerate(scene["meshes"]):
        texcoords = f"texcoords_{m}" if mesh["texcoords"] is not None else "NULL"
        lines.append(
            f"    {{ .positions = positions_{m}, .colours = colours_{m}, .texcoords = {texcoords},"
            f" .indices = indices_{m}, .vertex_count = {len(mesh['positions'])},"
            f" .index_count = {len(mesh['indices'])}, .texture = {mesh['texture']}"
            f"{mover_field(mesh)} }},"
        )
    lines.append("};")
    lines.append("")

    if scene["movers"]:
        lines.append("static const scene_mover_t movers[] = {")
        for mover in scene["movers"]:
            lines.append(
                f"    {{ .matrix = {{ {c_floats(column_major(mover['matrix']))} }},"
                f" .swing_degrees = {c_float(mover['swing_degrees'])},"
                f" .swing_seconds = {c_float(mover['swing_seconds'])},"
                f" .roll_radius = {c_float(mover['roll_radius'])},"
                f" .slide_metres = {c_float(mover['slide_metres'])},"
                f" .slide_seconds = {c_float(mover['slide_seconds'])} }},"
            )
        lines.append("};")
        lines.append("")

    camera = scene["camera"]
    lines.append(f"const scene_t scene_{name} = {{")
    lines.append(f"    .meshes = meshes, .mesh_count = {len(scene['meshes'])},")
    if scene["textures"]:
        lines.append(f"    .textures = textures, .texture_count = {len(scene['textures'])},")
    else:
        lines.append("    .textures = NULL, .texture_count = 0,")
    lines.append(f"    .yfov_degrees = {c_float(math.degrees(camera['yfov']))},")
    lines.append(f"    .aspect = {c_float(camera['aspect'])},")
    lines.append(f"    .znear = {c_float(camera['znear'])}, .zfar = {c_float(camera['zfar'])},")
    lines.append(f"    .view = {{ {c_floats(column_major(camera['view']))} }},")
    lines.append(f"    .umbrella = {{ {c_floats(column_major(scene['umbrella']))} }},")
    if not scene["has_umbrella"]:
        lines.append("    .no_umbrella = true,")
    if scene["movers"]:
        lines.append(f"    .movers = movers, .mover_count = {len(scene['movers'])},")
    if scene["fog"]:
        near, far, colour = scene["fog"]
        lines.append(f"    .fog_near = {c_float(near)}, .fog_far = {c_float(far)}, "
                     f".fog_colour = {{ {', '.join(str(v) for v in colour)} }},")
    if scene["background"]:
        lines.append(f"    .has_background = true, .background = {{ {', '.join(str(v) for v in scene['background'])} }},")
    lines.append("};")
    lines.append("")

    with open(out, "w") as f:
        f.write("\n".join(lines))


# A T-junction: a vertex partway along another triangle's edge, which that
# triangle doesn't have. The two sides of the edge are drawn from
# different vertices, so pixels can fall between them: a crack.
# How near the edge: a thousandth of its length, at most half a millimetre
# (a scene's size varies: a room's metres, a desk's millimetres).
T_JUNCTION_SHARE = 0.001
T_JUNCTION_DISTANCE = 0.0005
T_JUNCTION_CELL = 0.25          # metres: the grid that finds nearby vertices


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


def summary(scene):
    triangles = sum(len(m["indices"]) // 3 for m in scene["meshes"])
    vertices = sum(len(m["positions"]) for m in scene["meshes"])
    sizes = ", ".join(f"{t['width']}x{t['height']}" for t in scene["textures"]) or "none"
    return f"{len(scene['meshes'])} meshes, {triangles} triangles, {vertices} vertices, textures: {sizes}"


def main():
    if len(sys.argv) != 4:
        sys.exit(__doc__.split("\n\n")[1])
    source, name, out = sys.argv[1:]
    try:
        scene = read_scene(source)
    except SceneError as e:
        sys.exit(f"glb2c: {e}")
    write_c(scene, name, source.rsplit("/", 1)[-1], out)
    camera = scene["camera"]
    print(f"glb2c: {source}: {summary(scene)}; depth {camera['znear']:.2f} to {camera['zfar']:.2f} m")
    junctions = t_junctions(scene["meshes"])
    if junctions:
        where = ", ".join(f"({p[0]:.2f}, {p[1]:.2f}, {p[2]:.2f})" for p in junctions[:4])
        print(f"glb2c: warning: {len(junctions)} T-junctions, where cracks can show (a vertex partway along "
              f"another triangle's edge), at {where}{' and more' if len(junctions) > 4 else ''}", file=sys.stderr)


if __name__ == "__main__":
    main()
