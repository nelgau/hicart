I'm glad you love it! I'll start with the zip and the new requirements, then grow the set and try waves on the washing.

The ground is there. Next come the sky, shore and sea, then the washing.

Every check passes. The numbers don't tell me how it looks, though, so I'm looking at the pictures and the motion next.

Every move you asked for is covered. My stricter test, a diagonal pan plus 10% further back, runs about five rows short at the bottom, so I'll extend that too and then look at what's been added.

The second pass of the house is done, and the washing really blows now. Watch `house-film.gif` first: ripples run along each piece, so the hems rise and fall and the folds travel. Your title looks great over it.

**For your project's Claude**
- **Room to reframe:** the preview says "enough, every way", with no magenta. I also tried the diagonal moves with the camera 10% further back, over the whole drift, and nothing ran out.
- **Time:** 16.4 ms of the 22 in the preview, and 16.6 ms at worst across the film. The waves add about 0.9 ms of CPU time.
- **Guard band:** the 10 triangles were all in the sea. They're cut smaller, and the warning is gone.
- **Camera:** exactly as it was, with no `framing.json`.
- **Renamed nodes:** `towels` and `small_wash` are now separate pieces: `towel_left`, `towel_right`, `cloth_yellow` and `cloth_dark`. Anything that looks them up by name needs updating.
- **Moving things:** the scene uses 7 of the 8. One is `towel_far`, an extra towel past the left edge that only shows if you reframe that way.

In the frame, everything but the washing looks as it did, except at the far right, where there's a little less cloud and fewer stones on the shore. Past the edges of Alex's photo the land is made up, mostly patched from open parts of his own meadow.

**An idea for the runtime:** 12 of this scene's 49 texture loads each frame are for things off the screen, about 0.7 ms. If the cart skipped those, the extra room around every scene would cost almost nothing.

The full texture list and wave settings are in `house-note.md`.
