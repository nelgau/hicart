# chair 002b

The second pass of the chat "chair 002-A" (Opus 5.6), on 2026-12-24, from
the chair-2 package (the round under Crown). In its own words:
`MESSAGE.md` and `chair-note.md`. `chair_scene.py` writes `scene.glb`.

- The same chair and camera, the boot still just reaching into the title;
  the set grown past the frame every way; the backdrop now background, so
  cheaper: 12.9 ms, from 15.5. 2,537 triangles, 33 textures.
- The boots ready for the stick: the raised heel went into the chair's
  back at about 6 degrees, so that boot was brought slightly nearer along
  the camera's line of sight; both now turn 15 degrees without touching.
- For the stick, later: the loose laces don't follow the lowered boot
  (one moving node can't carry another); his head and eyes are painted,
  and would need remaking to turn.

Checked by Claude Opus 5.5: no framing (its camera suits the title); no
warnings; in ares it draws as the preview shows it.

2026-12-27, by the title's Claude: its motion is written as a `behaviors` list (REQUIREMENTS.md, "Things that move") instead of the flat keys (`swing_degrees` and so on), in its script and in `scene.glb`. Nothing else changed: the glb's meshes and textures are the same bytes, and the scene file the cart loads is the same, byte for byte.
