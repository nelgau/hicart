# The gallery: notes, second pass

The set now reaches past the frame. Inside the frame it's the same picture.

**The count.** 638 triangles in the file, 482 on the screen besides the
background's 215 (the umbrella included), 31 meshes. 12.8 ms of the 22 by the
preview, over all 210 frames of the film. No holes, no T-junctions, nothing
past the guard band.

**The textures.** 25, all 8-bit grey, 66 KB. Four are new, for the floor
nearer the camera; the walls' own were stretched to cover more.

**The light.** Baked by the script's path tracer, as before: sun and sky
through skylights and windows out of sight, bouncing between the walls. How
light a place is goes in a grey texture, its tint in the vertex colours, and
the walls' sunlight is cut into them as triangles.

## What changed

- **Room to reframe: enough, every way.** I sized it for more than the
  preview checks: a pan, a tilt and 10% further back all at once, at the
  drift's extremes, and nothing runs out.
- **The guard band.** No triangle passes it, as framed or with any of the
  five moves. Each wall is cut across just above the screen's top.
- **The walls and the hall's floor are background** (a node named `room`).
  This wasn't asked for. It takes the estimate from 17.9 ms to 12.8, and I
  compared 66 views drawn both ways, over the drift and the reframings: not
  one pixel differs. The saving is the converter's estimate, so it's worth
  timing on the cart. To undo it, take `background` off the `room` node.
- **Nothing moves**, so there are no new nodes for that.

## What's out there, past the frame

- Tilted down to, the plinth stands on the cloth, and the cloth ends just in
  front of it. The Vine doesn't show that, so those folds are mine.
- The right wall carries on over the first quarter metre of what is really a
  window, and the far wall carries on up past the real ceiling. You'd only
  see either in a reframing, and they read as plain wall.

## If you'd like it: the cool cloth

`gallery-cool-cloth.glb` is the same scene with your two-colour textures on
the cloth, so its shade is cool like the hall and its sun is warm like the
patches on the walls. `cloth-comparison.png` has them side by side. The folds
are as light and dark as before, and the time is the same. To use it, put it
in place of `gallery.glb`.

## The limit that held it back most

None did, this time. Last time it was one tint for sun and shade alike, and
`shade_colour` fixes that.

## Changing it

`python3 gallery.py gallery.glb` takes about five minutes on two cores. Add
`--cool-cloth` for the other cloth, or `--quick` for a noisier trial in under
two. It needs numpy, numba and triangle.
