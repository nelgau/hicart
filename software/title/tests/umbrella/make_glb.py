"""The umbrella, out of the code and into a .glb (TITLE.md, "Step 1: the
umbrella"): the canopy umbrella.c makes, as an ordinary mesh, for the
gallery's scene to have it as its own.

It reads umbrella.c's vertices as `dump` prints them (umbrella.c built for
this computer: see the Makefile), and writes them unchanged: positions and
normals as umbrella.c's floats, colours as umbrella_t3d.c hands them to
Tiny3D. Then it reads the file back the way glb2c.py reads a scene, and
checks every vertex is what the cart draws today: positions to the
millimetre of the canopy (umbrella_t3d.c keeps whole millimetres), normals
to the floats, colours to the byte.

The canopy is centred on the origin, facing +Z, one unit across, in
fourteen flat panels; one mesh, no material, its colours per vertex.

    python3 make_glb.py DUMP OUT.glb
"""
import json
import math
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import glb2c  # noqa: E402  (the converter, to read the file back as it would)

FLOAT = 5126


def srgb_to_linear(v):
    """glTF's vertex colours are linear; umbrella.c's are sRGB bytes."""
    if v <= 0.04045:
        return v / 12.92
    return ((v + 0.055) / 1.055) ** 2.4


def read_dump(path):
    vertices = []
    for line in Path(path).read_text().split("\n"):
        if not line:
            continue
        fields = line.split()
        position = tuple(float.fromhex(f) for f in fields[0:3])
        normal = tuple(float.fromhex(f) for f in fields[3:6])
        rgb = tuple(int(f) for f in fields[6:9])
        vertices.append((position, normal, rgb))
    return vertices


def write_glb(vertices, path):
    """One node, one mesh, one primitive: triangles, three vertices each."""
    count = len(vertices)
    positions = b"".join(struct.pack("<3f", *p) for p, _, _ in vertices)
    normals = b"".join(struct.pack("<3f", *n) for _, n, _ in vertices)
    colours = b"".join(struct.pack("<3f", *(srgb_to_linear(c / 255) for c in rgb)) for _, _, rgb in vertices)
    binary = positions + normals + colours
    views, accessors = [], []
    offset = 0
    for data, kind, bounds in ((positions, "VEC3", True), (normals, "VEC3", False), (colours, "VEC3", False)):
        views.append({"buffer": 0, "byteOffset": offset, "byteLength": len(data)})
        accessor = {"bufferView": len(views) - 1, "componentType": FLOAT, "count": count, "type": kind}
        if bounds:
            accessor["min"] = [min(p[i] for p, _, _ in vertices) for i in range(3)]
            accessor["max"] = [max(p[i] for p, _, _ in vertices) for i in range(3)]
        accessors.append(accessor)
        offset += len(data)
    gltf = {
        "asset": {"version": "2.0", "generator": "hicart software/title/tests/umbrella/make_glb.py"},
        "scene": 0,
        "scenes": [{"nodes": [0]}],
        "nodes": [{"name": "umbrella", "mesh": 0}],
        "meshes": [{"name": "umbrella", "primitives": [
            {"attributes": {"POSITION": 0, "NORMAL": 1, "COLOR_0": 2}, "mode": 4}]}],
        "accessors": accessors,
        "bufferViews": views,
        "buffers": [{"byteLength": len(binary)}],
    }
    text = json.dumps(gltf, separators=(",", ":")).encode()
    text += b" " * (-len(text) % 4)
    binary += b"\0" * (-len(binary) % 4)
    chunks = struct.pack("<I4s", len(text), b"JSON") + text + struct.pack("<I4s", len(binary), b"BIN\0") + binary
    Path(path).write_bytes(struct.pack("<4sII", b"glTF", 2, 12 + len(chunks)) + chunks)


def check(vertices, path):
    """Read back as glb2c reads a scene: each vertex as the cart has it."""
    gltf, binary = glb2c.read_glb(path)
    attributes = gltf["meshes"][0]["primitives"][0]["attributes"]
    positions = glb2c.read_accessor(gltf, binary, attributes["POSITION"])
    normals = glb2c.read_accessor(gltf, binary, attributes["NORMAL"])
    colours = [tuple(glb2c.to_byte(glb2c.linear_to_srgb(c)) for c in rgb)
               for rgb in glb2c.read_accessor(gltf, binary, attributes["COLOR_0"])]
    assert len(positions) == len(vertices), (len(positions), len(vertices))
    for i, ((p, n, rgb), p2, n2, rgb2) in enumerate(zip(vertices, positions, normals, colours)):
        mm = tuple(math.trunc(c * 1000) for c in p)         # umbrella_t3d.c: (int16_t)(x * MM)
        mm2 = tuple(math.trunc(c * 1000) for c in p2)
        assert p2 == p and mm2 == mm, (i, "position", p, p2)
        assert n2 == n, (i, "normal", n, n2)
        assert rgb2 == rgb, (i, "colour", rgb, rgb2)
    return len(vertices)


if __name__ == "__main__":
    vertices = read_dump(sys.argv[1])
    write_glb(vertices, sys.argv[2])
    print(f"{sys.argv[2]}: {check(vertices, sys.argv[2])} vertices, each as umbrella.c makes it")
