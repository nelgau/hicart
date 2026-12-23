# gallery.glb

**Triangles:** 996 of the 1,000 allowed, 811 vertices, in 10 named meshes. More than half (543) are the sheet.

**Textures:** three, all greyscale 8-bit PNG, and all wrap.

| Texture | Size | On | Store as | Bytes |
|---|---|---|---|---|
| `paint` | 64x32 | walls, left panel, plinth | I8 | 2,048 |
| `plastic` | 64x32 | sheet | I8 | 2,048 |
| `wood` | 64x64 | floorboards | I4 | 2,048 |

`wood` only uses the 16 levels I4 has, so storing it as I4 loses nothing. `paint` and `plastic` are too faint
for I4: keep them at I8. The seams, light gap, board gaps and tape have no texture and no `TEXCOORD_0`.

**Vertex colours:** linear, as glTF says. `COLOR_0` is float32 VEC3, with no alpha. They are divided by each
texture's average, so the colours in the brief come out after the texture multiplies them. `baseColorFactor` is white.

**How the shading was baked:** 1,024 rays from each vertex. A ray that leaves the room sees a flat bright ceiling and a
dimmer room behind the camera; one that hits something picks up bounced light, over four bounces. The umbrella is in the
bake as a disc, so the wall and plinth are shaded by it. The light then picks a colour between each surface's lit and
shade hex values, and goes darker than the shade value in corners.

**Umbrella and plinth:** the umbrella is in front of the plinth, as in the Vine. (The brief had them the other way
round.) The umbrella node is at (0, 1.0, 0), scale 1.1, no rotation. The front of the plinth is 0.16 m behind it, and the
dome is 0.13 m deep at that scale, so they cannot touch whichever way the dome is placed on the node.

**Camera:** (0, 1.50, 2.25), looking slightly above the umbrella, near 0.5, far 10. It is higher and closer than the
brief's start. The umbrella spans about rows 73 to 200, clear of both text bands. The plinth's foot is at about row 227,
just below PRESS START, so the words lie on the plinth's face, which is about 70 pixels wide.

**On a 16-bit framebuffer** the pale greys pick up faint green and pink specks, since 5 bits is coarse this near white.
Dithering or a 32-bit framebuffer should clear it.

**Checked with** the Khronos glTF validator (no errors or warnings), pygltflib, trimesh, and three.js, whose picture
matches `preview.png`. The converter itself and real hardware have not been tried.
