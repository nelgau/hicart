# The gallery: notes, 006c

The umbrella is now the scene's own object, and the cloth is the cool one.
Everything else is as it was.

**The count.** 764 triangles in the file, 126 of them the canopy's, in 32
meshes. 12.8 ms of the 22 by the preview, the same as your test, over all 210
frames of the film. No holes, no T-junctions, room to reframe every way,
nothing past the guard band.

**The textures.** 25, all 8-bit grey, 66 KB. The canopy has none.

**The light.** The room is baked by the script's path tracer, as before, and
this is yesterday's bake, so its texels are the same ones. The canopy is lit
as it turns, by the light in the scene's extras.

## The umbrella

- `canopy-spin` is where the umbrella node was, turned as it was, with
  `spin_seconds: 2`. Under it, `canopy` is at scale 1.1, with `lit: true`.
- `focus` is an empty at the same place. It has only a position, since the
  drift only needs a point.
- `gallery.py` reads the canopy from `umbrella.glb` and copies it as it is, so
  keep that file beside the script. It's needed to make the scene, not to
  build the cart.
- Your canopy had no indices, and REQUIREMENTS asks for indexed triangles, so
  I gave it 0 to 377, in order. The vertices are untouched.
- No node is named `umbrella` any more: the converter would draw its built-in
  one there too.

## What I checked

- The canopy's positions, normals and colours are the same bytes as in
  `umbrella.glb`.
- Every other mesh and texture, and the camera, are identical to
  `gallery-cool-cloth.glb` from the last round.
- I ran your `make_test_scene.py` on that file and compared 50 moments of the
  drift and spin with mine: no pixel differs. Against 006b's test, none
  differs off the cloth.
- Against the umbrella the converter still draws itself, one pixel differs in
  all 50 moments together. Your test has the same one.

## The script

The cool cloth is simply the cloth now, so `--cool-cloth` is gone.
`python3 gallery.py gallery.glb` takes about five minutes on two cores;
`--quick` is under two, and noisier. It needs numpy, numba and triangle. A
new bake is the same picture, give or take its noise.

## The limit that held it back most

None did.
