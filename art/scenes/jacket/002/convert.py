"""Jacket head, made by an Opus 5.6 instance in its own viewer
(jacket-head-64.html, beside this), brought into the title as it is.

    cd art && uv run --group render scenes/jacket/002/convert.py

writes scene.glb beside it, straight from the viewer's page: its meshes
(MESH), its textures (TEX), and the view it opens with.

Kept as the viewer has them: every vertex, every triangle, the light baked
into the vertex colours (its TV glow), the textures and how they wrap, the
camera (34 degrees, 14.4 away, turned 0.35 radians), the dark background.

Changed, because the cart can't take them as they are:

- The skin texture is 64 by 64 in colour, 8 KB, and the N64's texture
  memory holds 4. Its texels are all one hue (pink, browner at the brows),
  so it goes in as grey at its full size (4 KB), and the hue moves into the
  skin's vertex colours: each texel's red becomes its grey, and every skin
  vertex is multiplied by the texture's mean colour over its mean red.
- No mipmaps (the viewer has three levels on the checks), and the eyes
  don't follow anything: the title has no pointer.

The viewer's axes are glTF's (+Y up), so nothing is turned. Its units go in
as metres: he's about six metres across, which changes nothing on screen."""

import base64
import io
import json
import math
import re
import struct
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
SOURCE = HERE / "jacket-head-64.html"
OUT = HERE / "scene.glb"

# The viewer's opening view (its script: yaw, pitch, the distance slider's
# value, the target, the field of view).
YAW, PITCH, DIST = 0.35, 0.05, 14.4
TARGET = (0.0, -0.35, 0.0)
FOV_DEGREES = 34.0
BACKGROUND = "0d0a0f"           # its clear colour, (0.05, 0.04, 0.06)

WRAP = {"c": 33071, "m": 33648, "r": 10497}
LINEAR = 9729


# ---------------------------------------------------------------------------
# PNG, in and out


def png_decode(data):
    """Width, height, and rows of (r, g, b)."""
    image = Image.open(io.BytesIO(data)).convert("RGB")
    width, height = image.size
    flat = list(image.getdata())
    return width, height, [flat[y * width:(y + 1) * width] for y in range(height)]


def png_encode(width, height, rows, grey=False):
    """Rows of (r, g, b), or of grey values, as an 8-bit PNG."""
    image = Image.new("L" if grey else "RGB", (width, height))
    image.putdata([v for row in rows for v in row])
    out = io.BytesIO()
    image.save(out, "PNG")
    return out.getvalue()


# ---------------------------------------------------------------------------
# Colour


def to_linear(byte):
    s = byte / 255
    return s / 12.92 if s <= 0.04045 else ((s + 0.055) / 1.055) ** 2.4


# ---------------------------------------------------------------------------
# The view


def matmul(a, b):
    return [[sum(a[r][k] * b[k][c] for k in range(4)) for c in range(4)] for r in range(4)]


def translate(x, y, z):
    return [[1, 0, 0, x], [0, 1, 0, y], [0, 0, 1, z], [0, 0, 0, 1]]


def rot_x(a):
    c, s = math.cos(a), math.sin(a)
    return [[1, 0, 0, 0], [0, c, -s, 0], [0, s, c, 0], [0, 0, 0, 1]]


def rot_y(a):
    c, s = math.cos(a), math.sin(a)
    return [[c, 0, s, 0], [0, 1, 0, 0], [-s, 0, c, 0], [0, 0, 0, 1]]


def camera_matrix():
    """Where the viewer's camera is: the inverse of its view, which is
    translate(0, 0, -dist) . rot_x(pitch) . rot_y(-yaw) . translate(-target)."""
    # Its inverse, the camera's place in the world, undoes those in turn.
    return matmul(translate(*TARGET), matmul(rot_y(YAW), matmul(rot_x(-PITCH), translate(0, 0, DIST))))


# ---------------------------------------------------------------------------
# glTF


class Glb:
    def __init__(self):
        self.bin = bytearray()
        self.gltf = {"asset": {"version": "2.0", "generator": "hicart jacket/002 convert.py"},
                     "buffers": [], "bufferViews": [], "accessors": [], "meshes": [], "nodes": [],
                     "materials": [], "textures": [], "samplers": [], "images": [], "cameras": []}

    def view(self, data):
        while len(self.bin) % 4:
            self.bin.append(0)
        self.gltf["bufferViews"].append({"buffer": 0, "byteOffset": len(self.bin), "byteLength": len(data)})
        self.bin += data
        return len(self.gltf["bufferViews"]) - 1

    def accessor(self, values, kind, component, form, minmax=False):
        width = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[kind]
        flat = [v for value in values for v in (value if width > 1 else (value,))]
        data = struct.pack("<" + form * len(flat), *flat)
        entry = {"bufferView": self.view(data), "componentType": component, "count": len(values), "type": kind}
        if minmax:
            entry["min"] = [min(v[i] for v in values) for i in range(width)]
            entry["max"] = [max(v[i] for v in values) for i in range(width)]
        self.gltf["accessors"].append(entry)
        return len(self.gltf["accessors"]) - 1

    def write(self, path):
        self.gltf["buffers"].append({"byteLength": len(self.bin)})
        text = json.dumps(self.gltf, separators=(",", ":")).encode()
        text += b" " * (-len(text) % 4)
        while len(self.bin) % 4:
            self.bin.append(0)
        body = struct.pack("<I4s", len(text), b"JSON") + text + struct.pack("<I4s", len(self.bin), b"BIN\0") + self.bin
        path.write_bytes(struct.pack("<4sII", b"glTF", 2, 12 + len(body)) + body)


def main():
    page = SOURCE.read_text()
    mesh = json.loads(re.search(r"const MESH=(\{.*?\});\n", page, re.S).group(1))
    tex = json.loads(re.search(r"const TEX=(\{.*?\});\n", page, re.S).group(1))
    glb = Glb()

    # The textures: each as a PNG in the file, wrapped as the viewer wraps it.
    material_of = {}
    tint = (1.0, 1.0, 1.0)
    for name, t in tex.items():
        width, height, pixels = png_decode(base64.b64decode(t["src"].split(",", 1)[1]))
        if name == "skin":
            # Too big in colour (module doc): grey, its red; the hue to the
            # vertices.
            n = width * height
            mean = [sum(px[i] for row in pixels for px in row) / n for i in range(3)]
            tint = (1.0, mean[1] / mean[0], mean[2] / mean[0])
            png = png_encode(width, height, [[px[0] for px in row] for row in pixels], grey=True)
        else:
            png = png_encode(width, height, pixels)
        glb.gltf["images"].append({"bufferView": glb.view(png), "mimeType": "image/png", "name": name})
        glb.gltf["samplers"].append({"magFilter": LINEAR, "minFilter": LINEAR,
                                     "wrapS": WRAP[t["wrap"][0]], "wrapT": WRAP[t["wrap"][1]]})
        index = len(glb.gltf["textures"])
        glb.gltf["textures"].append({"sampler": index, "source": index})
        glb.gltf["materials"].append({"name": name, "pbrMetallicRoughness": {
            "baseColorTexture": {"index": index}, "baseColorFactor": [1, 1, 1, 1],
            "metallicFactor": 0, "roughnessFactor": 1}})
        material_of[name] = len(glb.gltf["materials"]) - 1
    glb.gltf["materials"].append({"name": "plain", "pbrMetallicRoughness": {
        "baseColorFactor": [1, 1, 1, 1], "metallicFactor": 0, "roughnessFactor": 1}})
    material_of["plain"] = len(glb.gltf["materials"]) - 1

    # The meshes: as they are, their light the TV glow's (c0).
    scene_nodes = []
    triangles = 0
    for name, m in mesh.items():
        positions = [tuple(m["pos"][i:i + 3]) for i in range(0, len(m["pos"]), 3)]
        uvs = [tuple(m["uv"][i:i + 2]) for i in range(0, len(m["uv"]), 2)]
        scale = tint if m["mat"] == "skin" else (1.0, 1.0, 1.0)
        colours = [tuple(to_linear(min(255.0, m["c0"][i + k] * scale[k])) for k in range(3)) + (1.0,)
                   for i in range(0, len(m["c0"]), 3)]
        attributes = {"POSITION": glb.accessor(positions, "VEC3", 5126, "f", minmax=True),
                      "COLOR_0": glb.accessor(colours, "VEC4", 5126, "f")}
        if m["mat"] != "plain":
            attributes["TEXCOORD_0"] = glb.accessor(uvs, "VEC2", 5126, "f")
        indices = glb.accessor(m["idx"], "SCALAR", 5123, "H")
        glb.gltf["meshes"].append({"name": name, "primitives": [
            {"attributes": attributes, "indices": indices, "material": material_of[m["mat"]]}]})
        glb.gltf["nodes"].append({"name": name, "mesh": len(glb.gltf["meshes"]) - 1})
        scene_nodes.append(len(glb.gltf["nodes"]) - 1)
        triangles += len(m["idx"]) // 3

    # The camera, and the point the title's drift turns round: his middle.
    glb.gltf["cameras"].append({"type": "perspective", "perspective": {
        "yfov": math.radians(FOV_DEGREES), "aspectRatio": 4 / 3, "znear": 1.0, "zfar": 120.0}})
    m = camera_matrix()
    glb.gltf["nodes"].append({"name": "camera", "camera": 0,
                              "matrix": [m[r][c] for c in range(4) for r in range(4)]})
    glb.gltf["nodes"].append({"name": "focus", "translation": list(TARGET)})
    scene_nodes += [len(glb.gltf["nodes"]) - 2, len(glb.gltf["nodes"]) - 1]
    glb.gltf["scenes"] = [{"nodes": scene_nodes, "extras": {"background": BACKGROUND}}]
    glb.gltf["scene"] = 0
    glb.write(OUT)
    print(f"wrote {OUT}: {triangles} triangles; the skin's hue {tuple(round(v, 3) for v in tint)}")


main()
