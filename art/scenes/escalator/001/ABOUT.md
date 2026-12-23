# escalator 001

Made by Claude Opus 5.5, the project's own Claude, on 2026-12-23, from
`../BRIEF.md` and the Vine of 2013-11-16 (htOmQYDp322; frames in
`../references/`). Modelled and baked in Blender: `escalator.py`
(`cd art && uv run --group render scenes/escalator/001/escalator.py`
writes `scene.glb`).

- The first scene with glass: the balustrades, a pale blue at 22%,
  blended with what's behind them, drawn after everything else.
- The first with something that slides: the steps, under the empty
  `steps` along the slope, slide down by one step every 0.9 s and start
  again, so they move without a seam. Their lower end runs under the
  landing's curve, where it's hidden.
- The near side is open between its cladding and its deck, as in the
  Vine, so the steps show side on.
- The handrails have T-junctions where their band meets itself (glb2c
  lists them); they're black and thin, so cracks there hardly show.

1,172 triangles, four textures.
