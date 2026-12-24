I'll build the close-up of the A and F as a baked `.glb`, checking it in your converter as I go. First, a closer look at the photo.

The type scene is done: the A and the F standing on the dark table, with the brass disc and the yellow book behind them. `glb2c.py` estimates 14.5 ms, against your 22. I stepped through the whole drift in the preview's renderer and no gaps opened. The file loads back in your converter with no T-junction warnings. It hasn't been on a real cart.

**The note**
- **Triangles:** 334, about 325 of them on screen. I left out any triangle the camera never sees.
- **Textures:** 32, all with palettes.
  - 8 are 64×64 with 16 colours.
  - 1 is 64×32 with 16 colours.
  - 23 are 64×32 with 256 colours, for the table and the brass.
- **Shading:** I worked out the photo's camera from the corners of the type. The script then traces soft shadows from one lamp, plus ambient light. On textured surfaces that light is in the texture, and `COLOR_0` is one flat tint. Everything else is shaded in its vertex colours.

**What I decided**
- **The F:** its bottom serif is shorter than in the photo, because at this size the long one read as an E. I also thickened the hairlines.
- **Which way they face:** the A is mirrored, as type is cut, but the F's arms point right. That's how the photo has them, so I kept it.
- **The ink:** the red and green traces are roughly where they are on his type.
- **The brass:** a soft glare slides across it in time with the camera's 14-second sway. It's the only thing that moves.
- **The book:** I moved it left, mostly clear of the logo.

**Check on your side**
- **The logo:** its box is dark table on the left and gold brass on the right, so it has to read on both.
- **Size:** the scene is life size, so the type is 23 mm tall. If the cart's vertex scale expects a room, change `METRES` in the script and everything scales together.

**The limit that held it back most** was 32 textures. The table gets about one texel for every 1.4 × 1.9 pixels. Another 16 would make its grain and dust nearly pixel-sharp for about 1 ms, which this scene has to spare.

Files are in /home/claude/work:
- type.glb
- make_type_scene.py
- type-preview.png
