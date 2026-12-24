# chair 001

Made by Claude Opus 5.5, the project's own Claude, on 2026-12-23, from
`../BRIEF.md` and Nelson's photo (`../references/`): as for the jacket, a
character made to Alex's proportions in the photo's pose, not his
likeness. Modelled and baked in Blender: `chair.py`
(`cd art && uv run --group render scenes/chair/001/chair.py` writes
`scene.glb`).

- The little white metal chair, turned to the camera's left: tube legs
  2.4 cm across (about four pixels: hinted, thinner would break up), the
  back legs rising into the posts, a flat seat, the backrest one closed
  curved strip.
- The figure, blocky as a 1998 game's: hips on the seat, the torso (denim
  shirt, dark vest) under it to the floor, arms out on the floor in front,
  palms up, a watch on one wrist; one leg out to the left, the other
  hooked over the backrest, its boot kicking 7 degrees every 1.3 s (the
  empty `knee`). Big black boots: grey soles, red laces, dark socks.
- The backdrop: one seamless sweep, floor curving up into the wall,
  painted pink with green at its top and bottom and under the figure (a
  64 by 32 colour texture over the whole sweep); its grid finer where the
  chair's shadow falls. The scene's background is the pink.
- 1,374 triangles; the crack hunt found none in 300 frames. glb2c warns of
  4 T-junctions: tube ends touching the seat's underside, where nothing
  meets edge to edge, so nothing can crack.
- The first try's backdrop was 4,752 triangles and the title ran out of
  memory at start: the title builds the room several times over for the
  timing experiments (plain, in quarters, reloading textures).
