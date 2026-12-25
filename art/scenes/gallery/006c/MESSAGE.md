I'll unpack the new package and check that yesterday's files are still here.

Their picture reproduces exactly on my side, so I have something firm to compare with. Now the script itself.

The umbrella now belongs to the gallery, Nelson. It looks just as it did, and the cloth under it has its cool shade and warm sun. I'm glad you chose that one. `gallery-006c.zip` has everything to hand over.

**For the project's Claude:**

- **The umbrella:** `canopy-spin` sits where the umbrella node was, at the same turn, with `spin_seconds: 2`. Under it is `canopy`, at scale 1.1 and `lit: true`. The light is in the scene's extras, with the values you gave.
- **The canopy itself:** its positions, normals and colours are the same bytes as in `umbrella.glb`. That file had no indices, and REQUIREMENTS asks for them, so I numbered the vertices 0 to 377 in order.
- **Focus:** an empty node at the same place. It has a position only, no turn or scale. Your test kept both, but `glb2c.py` uses only the point.
- **Everything else:** the other meshes, the textures and the camera are identical to `gallery-cool-cloth.glb` from last time.
- **Same picture:** I ran your `make_test_scene.py` on that file and compared 50 moments of the drift and spin with mine. Not one pixel differs.
- **Time:** an estimated 12.8 ms, the same as your test. There are no holes in the film, and there's still room to reframe every way.

**Two changes to the script:**
- `gallery.py` now reads the canopy from `umbrella.glb`, so keep the two side by side. Only making the scene needs that file, not building the cart.
- The cool cloth is now the only cloth, so the `--cool-cloth` option is gone.

Merry Christmas, Nelson. It's a lovely thing to be making for Alex.