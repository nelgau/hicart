# mask 001

Made by Claude Opus 5.5, the project's own Claude, on 2026-12-23, from
`../BRIEF.md` and Alex's Vine of 2014-07-01 (`../references/`). Modelled
and baked in Blender: `mask.py` (`cd art && uv run --group render
scenes/mask/001/mask.py` writes `scene.glb`).

- The mask on its own, hung by its elastic from a nail on a warm wall,
  swinging 2.5 degrees about the nail every 1.6 s (the empty `hanger`,
  its X axis out of the wall).
- The first scene that's round all over: the mask is a shell over a face
  (brow, sockets, nose, cheekbones, lips, chin), on an 8 mm grid, its
  edge 56 points round.
- Glass and paint share one surface: the shell is triangulated with the
  paint's outlines as edges (the lash lines, lids and brows as bands
  between curves of one parameter, so they share their edges exactly),
  and each triangle is paint or glass. Nothing lies on anything.
- The glass's alpha is per vertex (glb2c takes the vertex colour's alpha
  times the material's): clearer where the plastic faces the camera,
  whiter where it turns away or catches the lamp, pink at the blush. The
  paint is glossy where the lamp shows in it.
- No T-junctions; 300 frames of the crack hunt, none.
- 2,200 triangles: the mask 1,104, the wall 1,072 (finer where the mask's
  shadow falls; it could be coarser), the elastic 24.
