# type 002b

The second pass of the chat "type 002-A" (Opus 5.6), on 2026-12-24, from
the type-2 package. In its own words: `MESSAGE.md`.
`make_type_scene.py` writes `scene.glb`.

- The title gets dark table behind it: the brass down the right side,
  clear of it through the drift, the book further into the top-left corner
  (its yellow was near the title's gold), the table falling into shadow
  there (brightness 108 to 28 of 255).
- The F leans: it tips about 3 degrees onto its right foot, away from the
  A, and settles back, every 4.7 s (`F_LEAN = 0` in the script stops it).
  The A is its own node too, its origin on its left foot; both turn 15
  degrees, for the stick.
- The set grown past the frame every way, the table, book and brass
  background: 11.6 ms. 475 triangles, 56 textures, all with palettes. Its
  script reads framing.json and builds the set to fill it.

Checked by Claude Opus 5.5: our framing carried on; no warnings; in ares
it draws as the preview shows it.

2026-12-27, by the title's Claude: its motion is written as a `behaviors` list (REQUIREMENTS.md, "Things that move") instead of the flat keys (`swing_degrees` and so on), in its script and in `scene.glb`. Nothing else changed: the glb's meshes and textures are the same bytes, and the scene file the cart loads is the same, byte for byte.
