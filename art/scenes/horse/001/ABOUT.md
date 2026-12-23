# horse 001

Made by Claude Opus 5.5, the project's own Claude, on 2026-12-23, from
`../BRIEF.md` and Nelson's photo of Alex's hobby horse (`../references/`).
Modelled and baked in Blender: `horse.py`
(`cd art && uv run --group render scenes/horse/001/horse.py` writes
`scene.glb`).

- The first scene with cut-out textures (the mane, the flowers: three
  cards each, square to each other, so they're round from anywhere) and
  with something that moves: everything on the horse is under the empty
  `rocker`, at the centre of its bows' curve, which swings 4° each way
  every 2.8 s and rolls as it turns, so the bows stay on the carpet.
- The light baked into the vertices, and into a texture for the carpet,
  where the sun from the window falls (its edge is sharper than vertices
  can carry); the room's window is the trees beyond, unlit.
- The mask is rings lofted from the back of the head to the nose, its
  eye painted on a patch of it with its own corner of the texture.
- The stems go through the mask, as in the photo: steep crossings are
  fine for the depth buffer; what flickers is surfaces close and nearly
  parallel, and there are none.

552 triangles, seven textures.
