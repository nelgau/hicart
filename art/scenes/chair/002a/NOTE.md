# The chair: a note

**Triangles.** 2,194 in the file, about 1,600 on the screen.

**Time.** 15.5 ms of the 22, by `glb2c.py`'s estimate, the same at the worst of
44 moments through the drift as at the preview's four. It hasn't been on a cart.

**Textures.** 28 of the 32, 52 KB loaded a frame.

| What | Size | Kind |
|---|---|---|
| Backdrop, 17 tiles | 64×64 each | 16-colour palette |
| Lowered boot; raised boot | 64×64; 32×64 | 16-colour palette |
| Chair frame; seat | 64×64; 64×16 | 16-colour palette |
| Backrest (its light) | 64×32 | grey |
| Jeans; denim; jacket | 64×64; 64×64; 32×32 | grey |
| Face | 32×32 | 16-colour palette |
| Loose laces, two | 16×32; 16×16 | 16-colour palette, cut out |

**Shading.** Ray traced from a soft key light (left, above, in front), a dim
room all round, and one bounce, then stored at the vertices. Leather, jacket and
jeans have a little shine baked in for this camera. Two places keep their light
in a texture instead, because the shadow there has an edge: the floor, and the
backrest, where the raised leg's shadow falls.

**How it was matched.** I solved the photo's camera from the chair's corners and
traced the limbs' outlines at their depths. The title's camera stands in the same
spot, turned so the figure runs from row 64 to row 208. None of the photo's
pixels are used.

## What I decided

- **The pose follows the photo where the brief is looser.** I read him as face
  down on the seat, folded through the open back, shoulders on the floor behind.
- **The pink doesn't take in the shade.** In the photo the green survives under
  the chair, so here his shadow is the green showing through. The chair's open
  back is green too, as in the photo; it's a sheet between the pipes, so it stays
  put as the camera drifts.
- **Three things move.** Both boots rock slowly at the ankle, out of step (5° and
  4.5°), and the loose laces swing (9°). To stop one, delete `swing_degrees` and
  `swing_seconds` from its node.
- **The face is invented**: plain, wide-eyed, smiling. I turned it further towards
  us than in the photo. At the left of the drift both eyes clear the chair leg.
- **The boot's patch is a plain shield**, not the maker's badge.
- **The green edge is redrawn for a wide screen**, and kept clear of the logo and
  PRESS START.

## If you change it

`python3 chair_scene.py chair.glb` rebuilds the same file, in about 20 seconds.
Triangles the camera never sees are left out, for a drift of 2.5° by 0.8°. If
`title.c`'s drift grows, raise `DRIFT_SWAY` and `DRIFT_BOB` and rebuild, or holes
will show at the edges.

## The limit that held it back

The screen's bands. The photo is tall, and between the logo and PRESS START he
gets 144 rows of 240, which leaves his face about 14 pixels wide. With 30 more
rows I'd make him a fifth bigger, and the hands and face would gain the most.
The 6.5 ms to spare should cover it. If it didn't, I'd make the backdrop's painted
edge coarser, in fewer tiles.
