# The gallery: notes

**The count.** 599 triangles in the file (687 on the screen at the worst
moment, the umbrella's included), 26 meshes. 17.8 ms of the 22, by the
preview: 10.9 of it rows, 4.7 pixels, 1.3 textures, 0.8 triangles. Across 35
moments of the drift it stays between 17.4 and 17.8, no background shows
through anywhere, and there are no T-junctions.

**The textures.** 21, all 8-bit grey, 58 KB: ten 64×32, eight 64×64, three
32×64. They're lightmaps: thirteen on the cloth, one or two on each wall.

**The light.** Baked by a path tracer in the script: sun and sky come in
through two skylights and two windows, all out of sight, plus frosted lights
in the hall's ceiling, and bounce between the walls. Each surface's light is
a grey texture; its tint is in the vertex colours. The walls now use 21 of a
colour's 32 levels (18 of them in the shade alone).

The sunlight on the walls is geometry, not texture: each pane's outline is
cut into the wall twice, with a soft edge about two pixels wide between. That
keeps its edges clean, and lets it be warm while the shade is cool.

**Not what a camera would see.** Three things are pushed past the bake, all
set near the top of the script:

- The folds are shaded by a light from behind, as in the Vine. In a white
  room, light from everywhere flattened them.
- Corners and wall feet are darkened a little more, about five pixels wide,
  in place of the Vine's thin black gaps.
- The cloth's front edge is lighter, so it's clear against the boards.

## What the brief didn't say

- **The room is bigger than the Vine's.** The lens is wider, and the back
  panel is now a low partition with a tall hall behind it. The logo sits
  almost wholly on the hall's far wall, a slow change from 100 to 195 with no
  edge in it but the left wall's, at the box's left end.
- **The folds are the Vine's.** I traced them over the frame at 2.0 s and
  made them a quarter taller. The left side is close; the right is stretched,
  because our room is wider there. The big ones are in the mesh as well as
  the shading, so they shift as the camera drifts.
- **The cloth's edge is smooth**, not crinkled.
- **The plinth is wider** than the Vine's, so PRESS START fits on its plain
  front.
- **The scrap of pink** on the cloth is there.
- The umbrella node is at scale 1.1, faces the camera, and the bake has its
  shadow and its averaged colour in it.

## The limit that held it back most

One texture a surface, and it can only multiply the vertex colour. So a
lightmap says how light a place is but not what colour the light is, and warm
sun in cool shade needs triangles cut along its edge. That works on flat
walls. Across the folded cloth it doesn't, so the cloth has one tint for sun
and shade both.

More textures wouldn't fix it. What would is letting a grey texture blend
between two colours, a shade colour and a light colour, instead of
multiplying one. I believe the RDP's combiner does this in one cycle:
(SHADE − ENV) × TEXEL0 + ENV, with the shade colour in ENV for each mesh.
That should cost nothing more a pixel, but I haven't tried it, so it's one
for your cost bench.

With it I'd have cool shade and warm sun on the cloth too. If it did cost
something, I'd pay by taking some of the folds out of the mesh, since the
texture carries them anyway.

Neither limit of your own (22 ms, 32 textures) got in the way.

## Changing it

`python3 gallery.py gallery.glb` takes about five minutes on two cores;
`--quick` is under two, and noisier. It needs numpy, numba and triangle.
