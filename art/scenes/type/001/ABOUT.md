# type 001

Made by Claude Opus 5.5, the project's own Claude, on 2026-12-23, from
`../BRIEF.md` and Alex's photo of his A and F (`../references/`).
Modelled and baked in Blender: `type.py`
(`cd art && uv run --group render scenes/type/001/type.py` writes
`scene.glb`).

- The first scene at a desk's scale: the sorts are type-high (23.3 mm)
  on a body 15 mm along the letters and 10.5 mm across (taller than
  wide, as Alex's are), the camera 8 cm from them. Tiny3D's units are
  fine for it (render_t3d.c). Set as in the photo: side by side,
  touching, the F a little toward the letters' feet.
- The letters are geometry, not texture: each face triangulated with the
  letter's outline as edges, the letter raised 0.9 mm on its shoulder, so
  the lamp shapes it. Serif capitals with thick and thin strokes, slanted
  12 degrees to the left: Alex's italic leans the reverse of the usual,
  and his A has its thick stroke on the left. The thinnest strokes are
  0.7 mm, about four pixels here.
- The photo's look (shadows lifted toward purple-maroon, highlights to
  cream, darker corners) is a grade on the baked vertex colours.
- No T-junctions: the desk is triangulated round the feet of the sorts,
  the dish and the book, and its points kept off their edges.
- 870 triangles: the dish's 40 sides are 280 of them.
