#!/usr/bin/env python3
"""The cost bench's test scenes: each one changes one thing the RDP does,
so what each thing costs can be measured on the cart (scripts/cost-bench.sh
runs them; cost/fit.py reads what they measured).

    cost/scenes.py OUT_DIR

writes OUT_DIR/<name>/scene.glb for every test, and OUT_DIR/names.txt, one
name a line, in the order to run them. The cart's own scenes are copied in
too (real_*), so they're measured the same way, beside the tests.

Every test is drawn flat on, in a plane through the origin (where the
camera drifts round), its sizes in the screen's own pixels: the camera is
1 m away with a 50-degree field, so a pixel there is a fixed size.

Python's standard library only."""

import json
import math
import os
import struct
import sys
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ART_SCENES = os.path.join(HERE, "..", "..", "..", "art", "scenes")

# The cart's own scenes, measured beside the tests (RDP busy at 30 frames a
# second, measured before: 41, 51, 64, 77 and 100%).
REAL = ["type/001", "stage/001", "jacket/002", "mask/001", "escalator/002", "gallery/001"]
# And real scenes with parts tagged as background (drawn first, without
# depth), to check what that saves: (scene, its name here, the nodes tagged).
TAGGED = [("gallery/001", "real_gallery_001_shell", ["boards", "wall"])]

YFOV = math.radians(50)
DISTANCE = 1.0
PIXEL = 2 * DISTANCE * math.tan(YFOV / 2) / 240     # metres a pixel, at the plane
FULL_W, FULL_H = 320 * 1.2, 240 * 1.2               # a full screen, and the drift's margin

LINEAR = 9729
NEAREST = 9728


# ---------------------------------------------------------------------------
# PNG


def png(width, height, rows, colour_type, palette=None, alpha=None):
    """rows: bytes for each row, as the colour type wants them (8 bits)."""
    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body) & 0xFFFFFFFF)
    raw = b"".join(b"\0" + bytes(r) for r in rows)
    out = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, colour_type, 0, 0, 0))
    if palette:
        out += chunk(b"PLTE", bytes(c for rgb in palette for c in rgb))
    if alpha:
        out += chunk(b"tRNS", bytes(alpha))
    return out + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")


def noise(x, y, seed=0):
    return (x * 73 + y * 151 + seed * 199 + (x * y) % 37) * 2654435761 % 256


def texture_grey(size=64, seed=0):
    return png(size, size, [[noise(x, y, seed) for x in range(size)] for y in range(size)], 0)


def texture_rgb(w=32, h=32):
    return png(w, h, [[c for x in range(w) for c in (noise(x, y), noise(x, y, 1), noise(x, y, 2))]
                      for y in range(h)], 2)


def texture_palette(w, h, colours, seed=0):
    palette = [(noise(k, 0, seed), noise(k, 1, seed), noise(k, 2, seed)) for k in range(colours)]
    return png(w, h, [[noise(x, y) % colours for x in range(w)] for y in range(h)], 3, palette)


def texture_cutout(size=32):
    return png(size, size, [[c for x in range(size) for c in
                             (noise(x, y), noise(x, y, 1), noise(x, y, 2), 255 if (x // 4 + y // 4) % 2 else 0)]
                            for y in range(size)], 6)


# ---------------------------------------------------------------------------
# glTF


class Glb:
    def __init__(self):
        self.binary = bytearray()
        self.gltf = {"asset": {"version": "2.0"}, "buffers": [], "bufferViews": [], "accessors": [],
                     "meshes": [], "nodes": [], "materials": [], "textures": [], "images": [],
                     "samplers": [], "cameras": []}
        self.textures = {}

    def view(self, data):
        while len(self.binary) % 4:
            self.binary.append(0)
        self.gltf["bufferViews"].append({"buffer": 0, "byteOffset": len(self.binary), "byteLength": len(data)})
        self.binary.extend(data)
        return len(self.gltf["bufferViews"]) - 1

    def accessor(self, values, kind, component, letter):
        width = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[kind]
        flat = [v for x in values for v in (x if width > 1 else (x,))]
        entry = {"bufferView": self.view(struct.pack("<" + letter * len(flat), *flat)),
                 "componentType": component, "count": len(values), "type": kind}
        if kind == "VEC3" and component == 5126:
            entry["min"] = [min(v[i] for v in values) for i in range(3)]
            entry["max"] = [max(v[i] for v in values) for i in range(3)]
        self.gltf["accessors"].append(entry)
        return len(self.gltf["accessors"]) - 1

    def material(self, texture=None, nearest=False, glass=None, colour=(0.6, 0.6, 0.6)):
        pbr = {"baseColorFactor": list(colour) + [glass if glass is not None else 1.0],
               "metallicFactor": 0, "roughnessFactor": 1}
        if texture is not None:
            key = (texture, nearest)
            if key not in self.textures:
                self.gltf["images"].append({"bufferView": self.view(texture), "mimeType": "image/png"})
                filt = NEAREST if nearest else LINEAR
                self.gltf["samplers"].append({"magFilter": filt, "minFilter": filt})
                self.gltf["textures"].append({"sampler": len(self.gltf["samplers"]) - 1,
                                              "source": len(self.gltf["images"]) - 1})
                self.textures[key] = len(self.gltf["textures"]) - 1
            pbr["baseColorTexture"] = {"index": self.textures[key]}
        self.gltf["materials"].append({"pbrMetallicRoughness": pbr})
        return len(self.gltf["materials"]) - 1

    def mesh(self, quads, material, z=0.0, uv_repeat=1.0):
        """quads: (x0, y0, x1, y1) in screen pixels from the centre, y down;
        each two triangles, at depth z (metres, toward the camera)."""
        positions, uvs, indices = [], [], []
        for x0, y0, x1, y1 in quads:
            base = len(positions)
            for x, y, u, v in ((x0, y0, 0, 0), (x1, y0, 1, 0), (x1, y1, 1, 1), (x0, y1, 0, 1)):
                positions.append((x * PIXEL, -y * PIXEL, z))
                uvs.append((u * uv_repeat, v * uv_repeat))
            indices += [base, base + 2, base + 1, base, base + 3, base + 2]
        colours = [(1.0, 1.0, 1.0, 1.0)] * len(positions)
        attributes = {"POSITION": self.accessor(positions, "VEC3", 5126, "f"),
                      "COLOR_0": self.accessor(colours, "VEC4", 5126, "f")}
        if "baseColorTexture" in self.gltf["materials"][material]["pbrMetallicRoughness"]:
            attributes["TEXCOORD_0"] = self.accessor(uvs, "VEC2", 5126, "f")
        self.gltf["meshes"].append({"primitives": [{
            "attributes": attributes, "material": material,
            "indices": self.accessor(indices, "SCALAR", 5123, "H")}]})
        self.gltf["nodes"].append({"mesh": len(self.gltf["meshes"]) - 1})

    def save(self, path, extras=None):
        self.gltf["cameras"].append({"type": "perspective", "perspective": {
            "yfov": YFOV, "aspectRatio": 4 / 3, "znear": 0.1, "zfar": 10}})
        self.gltf["nodes"].append({"name": "camera", "camera": 0, "translation": [0, 0, DISTANCE]})
        self.gltf["scenes"] = [{"nodes": list(range(len(self.gltf["nodes"]))),
                                "extras": dict({"background": "000000"}, **(extras or {}))}]
        self.gltf["scene"] = 0
        self.gltf["buffers"] = [{"byteLength": len(self.binary)}]
        text = json.dumps(self.gltf).encode()
        text += b" " * (-len(text) % 4)
        while len(self.binary) % 4:
            self.binary.append(0)
        body = (struct.pack("<I4s", len(text), b"JSON") + text
                + struct.pack("<I4s", len(self.binary), b"BIN\0") + bytes(self.binary))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(struct.pack("<4sII", b"glTF", 2, 12 + len(body)) + body)


def grid(cols, rows, w, h):
    """cols by rows rectangles of w by h pixels, side by side, centred."""
    return [(x0, y0, x0 + w, y0 + h)
            for j in range(rows) for i in range(cols)
            for x0, y0 in [((i - cols / 2) * w, (j - rows / 2) * h)]]


FULL = [(-FULL_W / 2, -FULL_H / 2, FULL_W / 2, FULL_H / 2)]


def layers(glb, count, material, near_first=False, uv_repeat=1.0):
    """count full-screen layers, 2 cm apart; drawn far to near (each one
    passes the depth test and is written) or near to far (the later fail)."""
    depths = [-0.02 * k for k in range(count)]          # 0 is nearest
    order = depths if near_first else depths[::-1]
    for z in order:
        glb.mesh(FULL, material, z=z, uv_repeat=uv_repeat)


# ---------------------------------------------------------------------------
# The tests


def tests():
    """name -> a function that fills a Glb (and returns the scene's extras)."""
    t = {}

    # Triangles: 520 of them, in squares of 2 to 12 pixels a side (at 12,
    # 240 by 156 pixels: on the screen however the camera drifts).
    for side in (2, 4, 8, 12):
        t[f"tris_520_side_{side}"] = lambda g, side=side: g.mesh(grid(20, 13, side, side), g.material())
    # Triangles: more and more of them, in 6-pixel squares.
    for cols, rows in ((10, 13), (40, 13), (40, 26)):
        t[f"tris_{2 * cols * rows}_side_6"] = lambda g, c=cols, r=rows: g.mesh(grid(c, r, 6, 6), g.material())
    # Triangles of the same area (32 pixels), fat, flat, and tall.
    t["tris_shape_flat"] = lambda g: g.mesh(grid(9, 29, 32, 2), g.material())
    t["tris_shape_tall"] = lambda g: g.mesh(grid(130, 2, 2, 32), g.material())

    # Pixels: full-screen layers.
    for n in (1, 2, 4, 8):
        t[f"fill_{n}"] = lambda g, n=n: layers(g, n, g.material())
    t["fill_8_near_first"] = lambda g: layers(g, 8, g.material(), near_first=True)

    # Textured pixels: four full-screen layers, each format.
    t["tex_grey_4"] = lambda g: layers(g, 4, g.material(texture_grey()), uv_repeat=8)
    t["tex_grey_nearest_4"] = lambda g: layers(g, 4, g.material(texture_grey(), nearest=True), uv_repeat=8)
    t["tex_colour_4"] = lambda g: layers(g, 4, g.material(texture_rgb()), uv_repeat=8)
    t["tex_palette16_4"] = lambda g: layers(g, 4, g.material(texture_palette(64, 64, 16)), uv_repeat=8)
    t["tex_palette256_4"] = lambda g: layers(g, 4, g.material(texture_palette(32, 64, 256)), uv_repeat=8)
    t["tex_cutout_4"] = lambda g: layers(g, 4, g.material(texture_cutout()), uv_repeat=8)

    # Texture loads: 32 small squares, each its own texture, of each size.
    def loads(g, make):
        for k, quad in enumerate(grid(8, 4, 16, 16)):
            g.mesh([quad], g.material(make(k)))
    t["loads_32_grey_8"] = lambda g: loads(g, lambda k: texture_grey(8, k))
    t["loads_32_grey_64"] = lambda g: loads(g, lambda k: texture_grey(64, k))
    t["loads_32_palette16_64"] = lambda g: loads(g, lambda k: texture_palette(64, 64, 16, k))

    # Glass: layers over one opaque full screen.
    for n in (1, 3):
        def glass(g, n=n):
            g.mesh(FULL, g.material(), z=-0.1)
            for k in range(n):
                g.mesh(FULL, g.material(glass=0.5), z=0.02 * k)
        t[f"glass_{n}"] = glass

    # Glass with its alpha in its texture, in each format, beside glass_1:
    # a full screen of it over one opaque, the texture's alpha soft.
    def soft(size, colour):
        rows = []
        for y in range(size):
            row = []
            for x in range(size):
                a = 64 + (noise(x, y) >> 1)
                row += (noise(x, y, 1), noise(x, y, 2), noise(x, y, 3), a) if colour else (noise(x, y), a)
            rows.append(row)
        return png(size, size, rows, 6 if colour else 4)
    for name, size, colour in (("ia16", 32, False), ("ia8", 64, False), ("rgba32", 32, True)):
        def glass_tex(g, size=size, colour=colour):
            g.mesh(FULL, g.material(), z=-0.1)
            g.mesh(FULL, g.material(soft(size, colour), glass=0.9), z=0.0, uv_repeat=8)
        t[f"glass_1_{name}"] = glass_tex

    # Fog over four layers.
    def fog(g):
        layers(g, 4, g.material())
        return {"fog_near": 0.5, "fog_far": 1.5, "fog_colour": "808080"}
    t["fog_4"] = fog

    # Waves (a cloth's vertices moved by the CPU each frame): one cloth of
    # 260 squares (1,040 vertices) hanging from a line, still, waving, and
    # waving with its folds lit. The CPU's time is what's new; the RDP's
    # should barely change.
    def cloth(g, wave=None):
        g.mesh([(x0, y0 + 78, x1, y1 + 78) for x0, y0, x1, y1 in grid(20, 13, 12, 12)], g.material())
        node = g.gltf["nodes"][-1]
        node["translation"] = [0, 78 * PIXEL, 0]
        if wave is not None:
            node["extras"] = dict({"wave_metres": 0.05, "wave_seconds": 2.0, "wave_length": 0.4}, **wave)
    t["wave_still"] = lambda g: cloth(g)
    t["wave_plain"] = lambda g: cloth(g, {})
    t["wave_lit"] = lambda g: cloth(g, {"wave_shade": 0.4})

    # A clear frame and nothing else: one triangle, a pixel big.
    t["empty"] = lambda g: g.mesh([(0, 0, 1, 1)], g.material())
    return t


def copy_real(real, out_dir, tagged):
    """A real scene, copied in: the nodes named in `tagged` marked
    background. A node named umbrella (in older gallery scenes: where the
    title once drew its own umbrella, now gone) becomes the drift's focus,
    as the converter asks: those scenes are measured without it."""
    with open(os.path.join(ART_SCENES, real, "scene.glb"), "rb") as f:
        data = f.read()
    length = struct.unpack_from("<I", data, 12)[0]
    gltf = json.loads(data[20:20 + length])
    for node in gltf["nodes"]:
        if node.get("name") in tagged:
            node.setdefault("extras", {})["background"] = True
        if node.get("name") == "umbrella":
            node["name"] = "focus"
    text = json.dumps(gltf).encode()
    text += b" " * (-len(text) % 4)
    body = struct.pack("<I4s", len(text), b"JSON") + text + data[20 + length:]
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "scene.glb"), "wb") as f:
        f.write(struct.pack("<4sII", b"glTF", 2, 12 + len(body)) + body)


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__.split("\n\n")[1])
    out = sys.argv[1]
    names = []
    for name, fill in tests().items():
        glb = Glb()
        extras = fill(glb)
        glb.save(os.path.join(out, name, "scene.glb"), extras)
        names.append(name)
    for real in REAL:
        name = "real_" + real.replace("/", "_")
        copy_real(real, os.path.join(out, name), ())
        names.append(name)
    for real, name, tagged in TAGGED:
        copy_real(real, os.path.join(out, name), tagged)
        names.append(name)
    with open(os.path.join(out, "names.txt"), "w") as f:
        f.write("\n".join(names) + "\n")
    print(f"cost/scenes.py: {len(names)} scenes in {out}")


if __name__ == "__main__":
    main()
