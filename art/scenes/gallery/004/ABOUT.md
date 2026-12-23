# gallery 004

Made by Claude Opus 5.5, the project's own Claude, on 2026-12-23: 001's
room, to try moving its light from many vertices into textures (the cart
measured each triangle at about 7 µs of the RDP's time, with the depth
buffer, and a texture load at about 50 µs). `gallery.py`
(`cd art && uv run --group render scenes/gallery/004/gallery.py` writes
`scene.glb`).

- The walls are big quads (2 triangles each), each with a 64x64 grey
  texture of its own holding the light baked onto it, with 001's paint
  mottle; one colour each.
- The sheet is a coarser version of 001's (122 triangles, against 322),
  with 001's repeating plastic; its light, in its vertices, is read from
  an image baked from 001's fine sheet. (A baked texture of its own, at
  about 4 cm a texel, lost the plastic's crumple.)
- The floor and the plinth keep their light in their vertices.

400 triangles, against 001's 923; six textures.
