# house 001

Made by Claude Opus 5.5, the project's own Claude, on 2026-12-23, from
`../BRIEF.md` and a frame of Alex's Vine of 2015-06-06 (eMDXFIFjgHx; not
kept here). Modelled and baked in Blender: `house.py`
(`cd art && uv run --group render scenes/house/001/house.py` writes
`scene.glb`).

- The first scene with textures in colour: the grass, the sky, and the
  window and door (16 bits a texel); the siding, the roof and the rocks
  are grey, multiplied by their colours. Six textures.
- No umbrella: the camera drifts round the empty `focus`, at the house.
- It reaches 445 m (the sea, the far shore, the sky behind), so Tiny3D
  draws it in units of about a centimetre, not a millimetre.
- No T-junctions: every wall is triangulated with its trim and openings
  as edges, the roof with the walls' tops, the ground round every foot.
- The laundry on the line isn't there yet.

720 triangles: the grass 354, the rocks 150, the house 90, the sea and the
far shore 110, the rest the shed, the pole and the sky.
