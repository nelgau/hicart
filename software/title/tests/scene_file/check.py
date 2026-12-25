"""Checks a scene's file against its C (TITLE.md, "Step 2: a scene is a
file"): every field, and every value of every array, the same.

It reads the C as text, the way the compiler would see its values, and the
file by its records, separately from the writer (glb2c.py's
write_scene_file) except for the record shapes: so a field missed, put in
the wrong place, or written from a different value shows up here. Numbers
are compared as the cart holds them: floats as 32-bit floats, bit for bit.

    python3 check.py SCENE.c SCENE.scene
"""
import re
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from glb2c import (MESH_FLAGS, SCENE_FILE_HEADER, SCENE_FILE_MAGIC, SCENE_FILE_MESH,  # noqa: E402
                   SCENE_FILE_MOVER, SCENE_FILE_SCENE, SCENE_FILE_TEXTURE, SCENE_FILE_VERSION,
                   TEXTURE_FLAGS)


def f32(text):
    """A C float literal, as the cart holds it."""
    return struct.unpack(">f", struct.pack(">f", float(text.rstrip("f"))))[0]


def number(text):
    text = text.strip()
    if text.startswith(("0x", "-0x")):
        return int(text, 16)    # a palette colour (0x7b8f ends in f, but isn't a float)
    if text.endswith("f"):
        return f32(text)
    if text in ("true", "false"):
        return 1 if text == "true" else 0
    return int(text, 0)


# ---------------------------------------------------------------------------
# The C, as text


def c_arrays(text):
    found = {}
    for kind, name, body in re.findall(r"static const (float|uint8_t|uint16_t) (\w+)\[\][^=]*= \{(.*?)\};", text, re.S):
        found[name] = (kind, [number(v) for v in body.replace("\n", " ").split(",") if v.strip()])
    return found


def c_fields(body):
    """`.name = value` pairs of one initializer; braces kept as lists."""
    fields = {}
    for name, value in re.findall(r"\.(\w+) = (\{[^}]*\}|[^,}]+)", body):
        value = value.strip()
        if value.startswith("{"):
            fields[name] = [number(v) for v in value.strip("{} ").split(",") if v.strip()]
        elif re.fullmatch(r"[A-Za-z_]\w*", value) and value not in ("true", "false"):
            fields[name] = value        # an array's name, or NULL
        else:
            fields[name] = number(value)
    return fields


def c_table(text, kind):
    match = re.search(rf"static const {kind} \w+\[\] = \{{\n(.*?)\n\}};", text, re.S)
    if not match:
        return []
    return [c_fields(line) for line in match.group(1).split("\n") if line.strip().startswith("{")]


def c_scene(text):
    match = re.search(r"const scene_t scene_\w+ = \{(.*?)\n\};", text, re.S)
    return c_fields(match.group(1))


# ---------------------------------------------------------------------------
# The file, by its records


def read(data, form, at):
    return struct.unpack_from(form, data, at), at + struct.calcsize(form)


def file_array(data, offset, form, count):
    return list(struct.unpack_from(f">{count}{form}", data, offset))


def check(c_path, file_path):
    text = Path(c_path).read_text()
    data = Path(file_path).read_bytes()
    arrays = c_arrays(text)
    problems = []

    def same(what, c_value, file_value):
        if c_value != file_value:
            problems.append(f"{what}: the C has {c_value!r:.80}, the file {file_value!r:.80}")

    (magic, version, size), at = read(data, SCENE_FILE_HEADER, 0)
    same("magic", SCENE_FILE_MAGIC, magic)
    same("version", SCENE_FILE_VERSION, version)
    same("size", len(data), size)
    values, at = read(data, SCENE_FILE_SCENE, at)
    v = list(values)
    scene = c_scene(text)
    same("yfov_degrees", scene["yfov_degrees"], v[0])
    same("aspect", scene["aspect"], v[1])
    same("znear", scene["znear"], v[2])
    same("zfar", scene["zfar"], v[3])
    same("view", scene["view"], v[4:20])
    same("focus", scene["focus"], v[20:23])
    same("fog", [scene.get("fog_near", 0.0), scene.get("fog_far", 0.0)], v[23:25])
    same("fog_colour", scene.get("fog_colour", [0, 0, 0]), list(v[25]))
    same("has_background", scene.get("has_background", 0), v[26])
    same("background", scene.get("background", [0, 0, 0]), list(v[27]))
    same("has_light", scene.get("has_light", 0), v[28])
    same("light_direction", scene.get("light_direction", [0.0, 0.0, 0.0]), list(v[29:32]))
    same("light_colour", scene.get("light_colour", [0, 0, 0]), list(v[32]))
    same("light_ambient", scene.get("light_ambient", [0, 0, 0]), list(v[33]))
    texture_count, texture_at, mesh_count, mesh_at, mover_count, mover_at = v[34:40]
    same("texture_count", scene.get("texture_count", 0), texture_count)
    same("mesh_count", scene["mesh_count"], mesh_count)
    same("mover_count", scene.get("mover_count", 0), mover_count)

    def offset_ok(what, offset):
        if offset % 8:
            problems.append(f"{what}: at {offset}, not aligned to 8")

    textures = c_table(text, "scene_texture_t")
    same("textures", len(textures), texture_count)
    for t, c in enumerate(textures):
        (width, height, flags, soft_alpha, index_bits, palette_colours, texels, texel_bytes, palette), _ = read(
            data, SCENE_FILE_TEXTURE, texture_at + t * struct.calcsize(SCENE_FILE_TEXTURE))
        same(f"texture {t} size", (c["width"], c["height"]), (width, height))
        for bit, name in enumerate(TEXTURE_FLAGS):
            same(f"texture {t} {name}", c.get(name, 0), (flags >> bit) & 1)
        same(f"texture {t} soft_alpha", c.get("soft_alpha", 0), soft_alpha)
        same(f"texture {t} index_bits", c.get("index_bits", 0), index_bits)
        same(f"texture {t} palette_colours", c.get("palette_colours", 0), palette_colours)
        offset_ok(f"texture {t} texels", texels)
        same(f"texture {t} texels", arrays[c["texels"]][1], list(data[texels:texels + texel_bytes]))
        if "palette" in c:
            offset_ok(f"texture {t} palette", palette)
            same(f"texture {t} palette", arrays[c["palette"]][1], file_array(data, palette, "H", palette_colours))
        else:
            same(f"texture {t} palette", 0, palette)

    meshes = c_table(text, "scene_mesh_t")
    same("meshes", len(meshes), mesh_count)
    for m, c in enumerate(meshes):
        (vertices, index_count, texture, mover, flags, shade, positions, colours, texcoords, indices, normals), _ = read(
            data, SCENE_FILE_MESH, mesh_at + m * struct.calcsize(SCENE_FILE_MESH))
        same(f"mesh {m} vertex_count", c["vertex_count"], vertices)
        same(f"mesh {m} index_count", c["index_count"], index_count)
        same(f"mesh {m} texture", c["texture"], texture)
        same(f"mesh {m} mover", c.get("mover", 0), mover)
        for bit, name in enumerate(MESH_FLAGS):
            same(f"mesh {m} {name}", c.get(name, 0), (flags >> bit) & 1)
        same(f"mesh {m} shade_colour", c.get("shade_colour", [0, 0, 0]), list(shade))
        for what, offset in (("positions", positions), ("colours", colours), ("indices", indices)):
            offset_ok(f"mesh {m} {what}", offset)
        same(f"mesh {m} positions", arrays[c["positions"]][1], file_array(data, positions, "f", 3 * vertices))
        same(f"mesh {m} colours", arrays[c["colours"]][1], list(data[colours:colours + 4 * vertices]))
        same(f"mesh {m} indices", arrays[c["indices"]][1], file_array(data, indices, "H", index_count))
        if c["texcoords"] != "NULL":
            offset_ok(f"mesh {m} texcoords", texcoords)
            same(f"mesh {m} texcoords", arrays[c["texcoords"]][1], file_array(data, texcoords, "f", 2 * vertices))
        else:
            same(f"mesh {m} texcoords", 0, texcoords)
        if "normals" in c:
            offset_ok(f"mesh {m} normals", normals)
            same(f"mesh {m} normals", arrays[c["normals"]][1], file_array(data, normals, "f", 3 * vertices))
        else:
            same(f"mesh {m} normals", 0, normals)

    movers = c_table(text, "scene_mover_t")
    same("movers", len(movers), mover_count)
    names = ("swing_degrees", "swing_seconds", "roll_radius", "slide_metres", "slide_seconds", "swing_phase",
             "slide_phase", "wave_metres", "wave_seconds", "wave_length", "wave_depth", "wave_shade", "spin_seconds")
    for n, c in enumerate(movers):
        values, _ = read(data, SCENE_FILE_MOVER, mover_at + n * struct.calcsize(SCENE_FILE_MOVER))
        same(f"mover {n} matrix", c["matrix"], list(values[:16]))
        for name, value in zip(names, values[16:]):
            same(f"mover {n} {name}", c.get(name, 0.0), value)
    return problems


if __name__ == "__main__":
    found = check(sys.argv[1], sys.argv[2])
    for line in found:
        print(line)
    print(f"{sys.argv[2]}: {'the same as its C' if not found else f'{len(found)} differences'}")
    sys.exit(1 if found else 0)
