# gallery.glb: note

Made by `make_gallery.py` (Python 3 and numpy only). Running it writes
`gallery.glb`, then loads that file back and renders `preview.png` from the
camera stored in it.

## Numbers

**Triangles: 828** of the 1,000 allowed, in 565 vertices and 11 primitives.

| Node | Triangles | Texture |
|---|---|---|
| `back_wall_left`, `back_wall_right` | 40 + 60 | wall |
| `seam` (3 cm strip between them) | 10 | none |
| `light_strip` (4.5 cm, right-hand corner) | 10 | none |
| `side_wall` | 60 | wall |
| `panel_front`, `panel_edge` (freestanding panel) | 50 + 10 | wall |
| `plinth` | 30 | wall |
| `sheet` (drop sheet) | 452 | plastic |
| `boards` | 104 | boards |
| `tape` | 2 | none |

**Textures: 3** of the 4 allowed, 8-bit greyscale PNG, embedded, set to repeat.

| Texture | Size | Grey levels used | One texel is about |
|---|---|---|---|
| wall paint | 32×32 | 255, 238 | 1.5 cm |
| plastic | 32×32 | 255, 238 | 2 cm |
| floorboards | 32×64 | 255, 238, 221, 204, 170, 153 | 1.25 cm across, 2.5 cm along |

Every texel is a multiple of 17, so 4-bit and 8-bit storage give the same
picture. The cost is that one step of grain is about 7%. If you store 8-bit,
`TEX_STEP` in the script makes the grain finer.

## The shading

All of it is in `COLOR_0`, baked per vertex by ray casting in the script:

1. **Ambient occlusion.** 128 cosine-weighted rays from each vertex against
   the whole scene. An open ray sees the room (brighter overhead); a blocked
   one is dimmer the nearer the hit. This gives the dark corners, wall feet,
   plinth foot and the shadow beside the freestanding panel. The umbrella
   itself casts nothing (`UMB_SHADOW` in the script turns that on).
2. **Soft light.** One wide panel overhead and in front, 24 shadow rays to
   it, for soft shadows and a gentle falloff across each surface.
3. **Folds.** On the sheet, valleys are darkened and slopes facing the light
   brightened, from the mesh's own curvature and normals.
4. A little noise and a slow warm/cool drift, so no surface is one flat colour.

The result goes through a colour ramp per material (walls `#d8dadb` down to
`#c4c7cc`, then darker and cooler in corners), then to linear.

**Vertex colours are linear**: `COLOR_0` is float RGB (VEC3, no alpha). On
textured surfaces they are divided by the texture's mean, so texture ×
colour lands on the intended tone.

## The camera and the screen

- `camera`: at (0, 0.96, 2.80), looking dead level down −Z, `yfov` 0.8727,
  `aspectRatio` 1.3333, `znear` 0.5, `zfar` 12.
- `umbrella`: empty node at (0, 1.0, 0), scale 1.1.

The plinth stands behind the umbrella (its front face is at z = −0.25), so
the whole umbrella shows and the plinth is seen below it. That let the camera
come 50 cm closer than in the first version.

| | Rows |
|---|---|
| Logo band | 16 to 60 |
| Umbrella (1.1 m) | 66 to 167, columns 110 to 210, nothing in front of it |
| Plinth | foot at 201; its top (row 149) is behind the umbrella |
| PRESS START band | 210 to 224: drop sheet from column 46 to 295, boards to the left, the side wall's foot to the right |

Looking level keeps every vertical edge on one pixel column.

## For the converter

- Node transforms are only on `camera` and `umbrella`. All meshes are in
  world space.
- Winding is counter-clockwise from the visible side. The preview drops back
  faces and leaves no pixel undrawn.
- Materials are `KHR_materials_unlit` with `baseColorFactor` 1,1,1,1.
  Untextured primitives have no `TEXCOORD_0`.
- No normals, skins, morph targets, animation, alpha or overlapping surfaces.
  The seam, the bright strip and the tape are their own geometry set into
  their surroundings, sharing edge vertices with them.
- The floor runs 5 cm behind the back and right-hand walls, so those joins
  are one surface cutting another. Lowest y in the file is 0.
- Texture coordinates stay under 250 texels from the origin.

## Checked

- Khronos glTF Validator: 0 errors, 0 warnings (one note: `umbrella` is an
  empty node, as asked).
- Loaded back with `pygltflib` and `trimesh`: 828 triangles, one embedded
  buffer, three embedded PNGs, every primitive indexed `TRIANGLES` with
  `COLOR_0`.

## Judgement calls

- The umbrella is 101 rows tall on screen. That is about the most it can be
  with a level camera while its top clears the logo and the plinth's foot
  stays above PRESS START.
- Three thin verticals cross the logo band: the seam, the panel's edge and
  the bright strip. The seam is kept faint.
- The umbrella and the plinth are 12 cm apart at the closest, allowing for
  the 0.13 m dome. If your umbrella has a handle sticking out behind it
  further than that, move `PLINTH_Z` back.
- The preview blends vertex colours in sRGB, straight across the screen, and
  multiplies by the texel, as the N64 will. The rainbow disc is in the
  preview only.
