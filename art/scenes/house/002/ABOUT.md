# house 002

Made by Claude Opus 5.5, the project's own Claude, on 2026-12-23, from
`../BRIEF.md` ("In winter") and Alex's Vine of 2015-11-25
(`../references/`). House 001's house, shed and shore, made over in
`house.py` (`cd art && uv run --group render scenes/house/002/house.py`
writes `scene.glb`).

- The first scene with fog, the N64's: Tiny3D puts each vertex's
  distance in its alpha, from 0 to 30 m, and the RDP's blender fades the
  pixel to the fog's grey by it, in one pass (one cycle a pixel). The fog
  and the background, which is the same grey, are the Blender scene's
  properties (`fog_near`, `fog_far`, `fog_colour`, `background`); glb2c
  writes them into the scene. No sky is drawn: the background is the sky.
- Seen from up on the rocks, further back than 001, the house at the
  left edge; a thin post braced both ways in front, as in the Vine (001's
  tall pole isn't in it).
- Winter: snow on the roof and on whatever faces up on the rocks, the
  ground's texture snow with earth showing through, dry grass to the
  right of the view; an overcast light.
- 1,588 triangles: the ground 782, the rocks 630 (21 of them).
