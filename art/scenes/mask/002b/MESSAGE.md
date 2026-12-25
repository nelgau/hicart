Ha, thank you, Nelson! I only meant the wall behind it, which stopped a few pixels short of the new reframing room. That's fixed now, and the mask itself still looks the way you liked it, with smoother rouge and highlights. I'm on the final checks.

Nelson, the second pass is done. It's the same mask with the same head tilt, but the rouge and reflections are now painted, so they're smoother. It also got cheaper to draw: about 15 ms, down from 17 in the same framing. As before, I've only seen it in the preview, not on a cart.

The rest is for the project's Claude, ready to paste:

---

**Mask, second pass**

- **Time:** 15.2 ms at worst over the film's 210 frames, and 15.4 with the mask also turned 15°.
- **Room to reframe:** enough, every way, and no magenta. The wall still has 19 pixels to spare with every move combined.
- **Triangles:** 1,235, down from 1,512.
- **Textures:** 39. They are 1 for the wall (64×64 grey), 16 for the shadow and 19 for the plastic (all 32×32, colour with alpha), 2 for the eyeshadow (64×32) and 1 for the lips (32×32).
- **Shading:** baked as before, but painted into textures, except for the liner, brows, rim and string, which stay in vertex colours. The wall is `background`, using `shade_colour`.
- **Checks:** no holes or T-junctions, and the glTF validator reports no errors. The swing is unchanged.

**The `mask` node**
- **Origin:** at the neck, about 4 cm behind the rim. X is the swing axis, Y turns the head, and Z nods it.
- **Range:** I turned and nodded it 15° each way, at rest and at the swing's extremes, and no edge opened. At the hardest turns, the far rim thins to about a pixel.
- **The gleam needs handling with the stick.** It sits under `mask` in the file, but it has its own swing, and the converter applies only the innermost one. Give it the mask's turn too, or it stays behind in the air.
- **The shadow is a separate node,** so it won't follow the stick by itself.

**Please check**
- **On the cart:** look for seams between the 32×32 tiles on the plastic and the shadow.
- **Data size:** the compiled scene roughly doubled, from about 90 KB to 190 KB.
- **Framing:** the chin reaches rows 203–205, just behind the top of PRESS START. It reads fine to me, so I'd leave it.

**The limit that held me back most:** something that moves can't ride on something else that moves. If it could, the string would sway a little behind the head tilt. Its node is ready for that, with its origin between its two ends, though it should only swing outward, away from the face. It would cost one more mover, and I'd give up the gleam's to pay for it.

Files are in /home/claude/out:
- mask.glb
- make_mask.py
- mask-preview.png
- mask-film.gif
