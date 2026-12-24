# The hobby horse: a note

**Triangles:** 1,658 in the file, 1,513 on the screen at the worst of the preview's four moments. Horse 1,160, room 492 (246 of them the carpet), garden 6.

**Time:** 20.2 ms by `glb2c.py --preview`. I also drew all 420 frames of a full 14-second sway: the worst was 20.4 ms, and the background never showed through.

**Textures:** nine, 11 KB a frame.

| Texture | Size | Kept as |
|---|---|---|
| Seat back's painted flower | 64x64 | 16 colours |
| Rockers' yellow swags | 16x16, repeating | 16 colours |
| Eye | 32x32 | 16 colours |
| Mask's rubber hide | 32x32 | grey |
| Mane | 32x32 | grey |
| Carpet | 64x64 | grey |
| Mahogany | 64x32 | 16 colours |
| Garden, out of focus | 64x32 | 16 colours |
| Clock | 16x16 | 4 colours |

**Shading:** ray-cast in the script into `COLOR_0`: sky through the window, sun, and three bounces round the room, then a soft fill from the camera's side. The window's shine on the rubber and paint is baked as seen from the resting camera. The sun's patches on the carpet are cut into its mesh, so their edges are real edges.

**What moves:** the horse rocks 4 degrees each way every 2.8 s, rolling on its rockers' own circle. The leaves outside sway a little. That's two movers of the four.

**Checked:** no T-junctions; no triangle passes through another; the horse clears the carpet and wall right through its swing; the Khronos glTF validator gives no errors or warnings. Triangles the camera never sees are left out. Compared with the whole model at 17 moments, that changed at most 4 pixels in a frame.

## What I decided

- The camera is turned a little more square to the wall than in the photo, and the sill is lower, so the logo sits almost wholly on dark wood. PRESS START sits mostly in the horse's shadow.
- The sun is stronger and warmer than the photo's.
- The wall, wood and rockers are browner than pure red, for composite. Not judged on a TV.
- The dark thing on the floor at the photo's left edge is left out; I expected it to read as a hole at this size.
- I couldn't read the photo's clock, so it says 9:29, for the N64's North American launch on 29 September. It's `tex_clock` in the script.
- The shadow on the carpet is baked, so it stays still while the horse rocks.

## The limit that held it back most

Rows: 13.1 of the 20.2 ms. With more, I'd give the flowers rounder petals and the mane finer, looser hair. To pay for it I'd take the carpet first: its light costs about 3.4 ms in triangles and rows, and softer patches would need far fewer.

## Making it again

`python3 hobby_horse.py hobby-horse.glb` writes the same file each time, in about 8 seconds. It needs `pip install numpy pillow shapely triangle manifold3d embreex` (made with manifold3d 4.0.0, embreex 4.4.0, shapely 2.2.0). The numbers most worth changing are at the top.
