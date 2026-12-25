"""A test, not a scene (TITLE.md, "Step 1: the umbrella"): gallery 006b
with the umbrella in it as an ordinary object, instead of drawn by the
title's own code, to show the two draw the same.

The gallery's node named umbrella only marks where the built-in one goes.
Here that node is renamed focus (the drift goes round the same point), and
beside it goes the canopy from make_glb.py: a node where the umbrella was,
turned as it was, marked to spin once in 2 seconds (the title's SPIN_MS);
under it the canopy itself, at the umbrella's scale, marked lit. The light
is the one render.h and render_t3d.c give the built-in umbrella, now the
scene's. The framing beside the gallery's scene comes along.

    python3 make_test_scene.py GALLERY_DIR CANOPY.glb OUT_DIR
"""
import json
import shutil
import struct
import sys
from pathlib import Path


def read_glb(path):
    data = Path(path).read_bytes()
    length = struct.unpack_from("<I", data, 12)[0]
    gltf = json.loads(data[20:20 + length])
    binary = data[20 + length + 8:]
    return gltf, binary


def write_glb(gltf, binary, path):
    binary = binary + b"\0" * (-len(binary) % 4)
    gltf["buffers"][0]["byteLength"] = len(binary)
    text = json.dumps(gltf, separators=(",", ":")).encode()
    text += b" " * (-len(text) % 4)
    chunks = struct.pack("<I4s", len(text), b"JSON") + text + struct.pack("<I4s", len(binary), b"BIN\0") + binary
    Path(path).write_bytes(struct.pack("<4sII", b"glTF", 2, 12 + len(chunks)) + chunks)


def main(gallery_dir, canopy_path, out_dir):
    gltf, binary = read_glb(Path(gallery_dir) / "scene.glb")
    canopy, canopy_binary = read_glb(canopy_path)

    # The canopy's buffer after the gallery's, its views and accessors
    # moved along to match.
    binary = binary + b"\0" * (-len(binary) % 4)
    base = len(binary)
    views = len(gltf["bufferViews"])
    accessors = len(gltf["accessors"])
    for view in canopy["bufferViews"]:
        gltf["bufferViews"].append(dict(view, byteOffset=view.get("byteOffset", 0) + base))
    for accessor in canopy["accessors"]:
        gltf["accessors"].append(dict(accessor, bufferView=accessor["bufferView"] + views))
    binary += canopy_binary
    mesh = canopy["meshes"][0]
    for primitive in mesh["primitives"]:
        primitive["attributes"] = {k: v + accessors for k, v in primitive["attributes"].items()}
    gltf["meshes"].append(mesh)

    umbrella = next(n for n in gltf["nodes"] if n.get("name") == "umbrella")
    assert "children" not in umbrella and "mesh" not in umbrella, "the umbrella's node marks a place, nothing more"
    umbrella["name"] = "focus"
    spinner = {"name": "canopy spin", "extras": {"spin_seconds": 2.0}}
    for key in ("translation", "rotation"):
        if key in umbrella:
            spinner[key] = umbrella[key]
    gltf["nodes"].append({"name": "canopy", "mesh": len(gltf["meshes"]) - 1, "scale": umbrella.get("scale", [1, 1, 1]),
                          "extras": {"lit": True}})
    spinner["children"] = [len(gltf["nodes"]) - 1]
    gltf["nodes"].append(spinner)
    scene = gltf["scenes"][gltf.get("scene", 0)]
    scene["nodes"].append(len(gltf["nodes"]) - 1)

    # The built-in umbrella's light: render.h's direction and diffuse (0.37,
    # made a byte as render_t3d.c does: 94), render_t3d.c's ambient (204).
    extras = scene.setdefault("extras", {})
    extras["light_direction"] = [0.4, 1.0, 0.7]
    extras["light_colour"] = "5e5e5e"
    extras["ambient"] = "cccccc"

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    write_glb(gltf, binary, out / "scene.glb")
    framing = Path(gallery_dir) / "framing.json"
    if framing.exists():
        shutil.copy(framing, out / "framing.json")
    print(f"{out / 'scene.glb'}: gallery 006b, its umbrella an object")


if __name__ == "__main__":
    main(*sys.argv[1:])
