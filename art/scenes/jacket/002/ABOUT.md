# jacket 002

Made by an Opus 5.6 instance on 2026-12-23, in its own viewer
(`jacket-head-64.html`, the page as it made it), from the jacket's
reference, a little about the project, and none of this folder's
requirements: Nelson wanted to see what would come back with no other
expectations. Brought into the title by Claude Opus 5.5, the project's own
Claude: `convert.py` (`cd art && uv run
scenes/jacket/002/convert.py` writes `scene.glb` from the page).

- A wide-eyed bald head inside the checked hood, both hands pulling it
  open, the zipper's slider and its red cord below. 1,619 triangles, light
  in the vertex colours (the viewer's TV glow), four small textures, seen
  as the viewer opens (34 degrees, turned 0.35 radians).
- Its textures go in byte for byte. Three are PNGs with palettes, the skin
  among them (64 by 64 in 15 colours), and the cart draws them as palette
  textures. (Until 2026-12-24 the skin went in as grey with its hue in the
  vertex colours, before the cart had palettes; that lost the brown at the
  brows.) What the cart couldn't take as it was: no mipmaps on the checks
  (the viewer has three levels), and the eyes don't follow anything.
- Its hood rises into the logo's band (rows 16 to 60). Left as it is: this
  is for seeing him on the cart, and measuring him.
- The crack hunt found none in 900 frames. glb2c warns of one T-junction,
  the zipper's top at the slider.

For its maker, coming back to it under Crown (2026-12-24): `nodes.png`
is the scene with each node in its own colour and named, from its own
camera, so the page's parts can be found in `scene.glb`; `preview-crown.png`
is `glb2c.py --preview` with our framing (`framing.json`) and the title.
