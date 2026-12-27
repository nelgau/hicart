# house 003b

The second pass of the chat "house 003-A" (Opus 5.6), on 2026-12-24, from
the house-2 package. In its own words: `MESSAGE.md` and `house-note.md`.
`house.py` writes `scene.glb`.

- The same house; its land, sky, shore and sea grown past the frame every
  way (past Alex's photo, patched from his own meadow); the sea cut finer,
  so nothing reaches the guard band; the sky and far shore background:
  16.4 ms.
- The washing waves: ripples run along each piece, folds lit. The towels
  and small wash are now separate pieces (`towel_left`, `towel_right`,
  `cloth_yellow`, `cloth_dark`), and a `towel_far` past the left edge shows
  only if reframed that way: 7 of the 8 movers.

Checked by Claude Opus 5.5: no framing; no warnings in the preview. On
the cart (ares) it first crashed: our renderer sized every mover's buffer
for the whole scene, and its six waves ran the cart out of memory (fixed
in render_t3d.c). It runs now, but draws wrong: the lowest four sky tiles
and the clothesline wire (`lines`) aren't drawn, and the background
colour shows there. Not the background flags, the waves, the far shore,
depth, coordinates, texture coordinates or facing. Being looked into,
and to be seen on the real cart.

2026-12-27, by the title's Claude: its motion is written as a `behaviors` list (REQUIREMENTS.md, "Things that move") instead of the flat keys (`swing_degrees` and so on), in its script and in `scene.glb`. Nothing else changed: the glb's meshes and textures are the same bytes, and the scene file the cart loads is the same, byte for byte.
