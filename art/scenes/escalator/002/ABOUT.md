# escalator 002

Made by Claude Opus 5.5, the project's own Claude, on 2026-12-23, from
`../BRIEF.md` ("The close-up") and the Vine of 2015-05-05 (eZ6ZtaHUe95;
a frame in `../references/`). Modelled and baked in Blender:
`escalator.py` (`cd art && uv run --group render
scenes/escalator/002/escalator.py` writes `scene.glb`).

- Seen from off its near side, as from the next escalator, a little over
  the handrail's height: the steps through the near glass, below the near
  handrail; over it, through the far glass, the hall below, with a white
  tub chair, two black pillars and a brick wall. The Vine's phone saw
  about 37 degrees; so does this camera.
- Glass over most of the picture, in two panes (near and far), each
  vertex its own alpha: white wedges where the light catches it.
- The steps slide up one step every 0.9 s and start again, as escalator
  001's slide down. Their light isn't baked from the room (its shadows
  would ride along on them): treads lit, risers a little less, the same on
  every step.
- The cleats: grooves four texels apart, one every 27 mm, three times a
  real step's. At two texels apart (16 mm) they beat into moire at this
  distance, moving or not.
- Found here: the renderers drew moving things over the glass in front
  of them. Fixed in both (NOTES, "glass in front of what moves"); 001
  had it too.
- 756 triangles, three textures; the crack hunt found none in 900 frames.
  glb2c warns of 14 T-junctions, all where one surface stands on another
  (the wall and the pallets on the floor, the glass on its deck, the
  steps' corners at the skirt), none along a seam that can open.
