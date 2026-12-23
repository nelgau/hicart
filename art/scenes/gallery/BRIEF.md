# A scene for the title screen: the gallery

This is a brief for making one 3D scene, as a single `.glb` file, for the
title screen of a Nintendo 64 cartridge. The cartridge is a gift for a
friend, and plays his old Vines. One of them, from 2013, is a rainbow
umbrella spinning in a white gallery room. The title screen already has the
umbrella, spinning in 3D. It needs the room around it.

The attached picture is a frame from that Vine (`references/`: the Vine of
2013-05-16, bEg9nFjOzqg, at 2 s and 4 s). Don't copy it exactly: make
the room an N64 game of 1998 would have had. Few polygons, small grey
textures, and all the shading baked in beforehand, since nothing is lit at
run time.

## What's in the picture

- A white gallery corner, with flat, cool fluorescent light. Almost
  everything is near-white or pale grey. What shading there is comes from
  occlusion: soft darkening in the corners, under and behind things, and in
  folds.
- On the left, a freestanding wall panel, with its edge visible. Behind the
  umbrella, two wall panels with a seam between them. On the right, a corner
  where two walls meet, with a thin bright strip where light gets in.
- On the floor, a white plastic drop sheet, crumpled and loosely spread over
  pale wooden floorboards. The boards show at the lower left. There's a small
  scrap of pink tape on the sheet.
- A white plinth (a box) stands just behind the umbrella. The umbrella rests
  in front of it, covering the top of the plinth.
- The colours: the walls go from about `#d8dadb` to `#c4c7cc`, a little
  cool. The sheet is brighter. The boards are about `#b8a98f`.

No surface should be a single flat colour. Subtle variation is what makes it
read as a place.

## The contract

The title screen loads the file with a small converter of our own, so these
rules are firm.

**Format.** glTF 2.0, binary (`.glb`), with everything embedded in the one
file.

**Units and axes.** Use metres, with +Y up, as glTF intends. The floor is
at y = 0.

**The camera.** Include one perspective camera, on a node named `camera`.
Use `yfov` 0.8727 (50°) and an `aspectRatio` of 1.3333 (the screen is
320×240). Start from (0, 1.15, 3.0), looking at the umbrella, and move it if
the picture is better for it. On the back wall, 3 to 4 m away, one pixel is
about 1.5 cm.

**The umbrella.** Don't model it: we draw it. Put an empty node named
`umbrella` where its centre goes, about (0, 1.0, 0). At scale 1 the umbrella
is 1.0 m across, a shallow dome 0.12 m deep, facing along the node's local
+Z (toward the camera), and spinning about that axis. Scale the node to make
it bigger: the real one was about 1.1 m. In any preview you make, a flat disc
of radius 0.5 m is enough of a stand-in.

**The screen's bands.** The logo covers the top of the screen, about rows 16
to 60 of 240. "PRESS START" is a line of text at about rows 210 to 224. Keep
the umbrella clear of both, and keep those bands calm (wall, floor) so the
text reads.

**Size.** No more than 1,000 triangles in all.

**Shading.** Put all of it in vertex colours, as `COLOR_0` on every
primitive: ambient occlusion and soft light, baked. Corners, the plinth's
foot, the sheet's folds and the panel seams should be darker. glTF says
`COLOR_0` is linear, so write it that way, and convert if you think in sRGB
hex values. We convert to sRGB for the N64. Vertex colours are blended across
each triangle (Gouraud). For a hard edge in colour, split the vertices.

**Textures.** Textures are optional, and greyscale only, to add grain to a
surface: the wall's paint, the floorboards, the plastic. Each one is
multiplied by the vertex colours. Use at most 4 textures. Each is at most
64×64, in power-of-two sizes, embedded as 8-bit PNG. We store them as 4- or
8-bit grey, because the N64's whole texture memory is 4 KB. They may repeat
(wrap). No alpha, no transparency.

**Materials.** Use unlit materials (`KHR_materials_unlit`). We use
`baseColorFactor` (multiplied in), `baseColorTexture` and `TEXCOORD_0`, and
nothing else.

**Geometry.** Use indexed `TRIANGLES`. Node transforms are fine, since we
apply them. Normals aren't needed. No skins, morph targets or animation.

**Layers.** The N64's depth buffer has 16 bits, so a surface lying on
another (the sheet on the boards, tape on the sheet) must sit at least
1.5 cm above it, or the two flicker as the camera moves. Where two surfaces
meet, end one at the other rather than running it through.

**Seams.** Make seams geometry, not texture: a recessed or dark strip 2 to
3 cm wide. At this resolution, a seam drawn into a texture disappears.

## What to send back

1. `gallery.glb`.
2. The script that wrote it, so the scene can be changed later. Use plain
   Python with numpy, or Blender's `bpy` if you have it.
3. If you can make one, `preview.png`: a 320×240 render from the camera.
   A simple rasterizer of your own is fine.
4. A short note: the triangle count, the textures and their sizes, how you
   baked the shading, and whether your vertex colours are linear.

Check the file by loading it back (with `pygltflib`, `trimesh` or a glTF
viewer) before sending it.
