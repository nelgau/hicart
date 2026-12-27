# mask 002b

The second pass of the chat "mask 002-A" (Opus 5.6), on 2026-12-24, from
the mask-2 package: the new glb2c with the title, REQUIREMENTS for the
round under Crown, our framing, and our preview and room-to-reframe
pictures of 002a. In its own words: `MESSAGE.md`. `make_mask.py` writes
`scene.glb`.

- The same mask, the same tilt; its rouge and reflections now painted, in
  glass whose alpha is its texture's (which it had asked for), so
  smoother, and cheaper: 15.1 ms, from 17.1; 1,235 triangles, from 1,512;
  39 textures.
- Its wall grown, so the set fills the frame with room to reframe every
  way; the wall is background, with shade_colour.
- The mask its own node (`mask`), its origin at the neck, about 4 cm
  behind the rim, turning and nodding 15 degrees each way without an
  edge opening.

Checked by Claude Opus 5.5: our framing carried on; no warnings; in ares
it draws as the preview shows it, no seams between the glass's tiles.
For the stick, later: its gleam has its own swing under `mask`, and the
converter gives a mesh only its innermost mover, so the gleam wouldn't
follow the mask's turn yet; its shadow is a node of its own.

2026-12-27, by the title's Claude: its motion is written as a `behaviors` list (REQUIREMENTS.md, "Things that move") instead of the flat keys (`swing_degrees` and so on), in its script and in `scene.glb`. Nothing else changed: the glb's meshes and textures are the same bytes, and the scene file the cart loads is the same, byte for byte.
