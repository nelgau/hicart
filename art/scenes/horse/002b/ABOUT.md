# horse 002b

The second pass of the chat "horse 002-A" (Opus 5.6), on 2026-12-24, from
the horse-2 package. In its own words: `MESSAGE.md` and `NOTE.md`.
`hobby_horse.py` writes `scene.glb`.

- The same horse and camera; the room grown past the frame (mostly the
  carpet in front, and the window built to its full height with wall over
  it, so it can be framed lower); the carpet, wall, board and clock
  background (not the window: the garden sways behind it): 16.9 ms, from
  20.2.
- The horse can be pushed 15 degrees either way, for the stick, without a
  hole or touching the wall (the first, past about 4).
- A framing it suggests, not applied: `{"tilt": 8, "dolly": 1.2}`, so the
  horse sits just under the title for the whole drift
  (`hobby-horse-framing-idea.png`); Nelson's to decide. And an offer: it
  has about 5 ms spare, for rounder petals and a looser mane, if wanted.

Checked by Claude Opus 5.5: our framing carried on; no warnings; in ares
it draws as the preview shows it.

2026-12-27, by the title's Claude: its motion is written as a `behaviors` list (REQUIREMENTS.md, "Things that move") instead of the flat keys (`swing_degrees` and so on), in its script and in `scene.glb`. Nothing else changed: the glb's meshes and textures are the same bytes, and the scene file the cart loads is the same, byte for byte.
