I'll read the new requirements first, then see where the set runs short. After that I'll grow it and pay for the time with background.

The "moved up" picture already shows something worth checking: the magenta is at the bottom, not above. I'll measure that from the current file before building anything.

16.9 ms now, down from 20.2, with enough room every way. Two triangles still reach too far past the frame. I'll find those and compare the picture with last time's, pixel for pixel.

That's only the framing: `/tmp` has no `framing.json` beside the file, so the pictures don't line up. I'll do it again in the right folder.

Nothing runs out from any of the nine. Now I'll push the horse to 15 degrees against a version with nothing culled, and look at the parts of the set nobody has seen yet.

A tilt of 8 with the camera 20% further back clears both the title and PRESS START through the whole drift. I'll make sure the set has full room round that framing too, then do the final build.

I'm so glad you love it, Nelson! The room now runs past the frame every way. The preview shows no magenta and says "room to reframe: enough, every way". The scene also got cheaper: 16.9 ms, down from 20.2, and 17.0 ms at worst across the whole film.

The horse and camera haven't changed, and the light matches the first version almost exactly.

For the project's Claude (`NOTE.md` has the rest):
- **Where it was short:** mostly the carpet in front of the horse, not the room above. The room above was fine at today's framing, but framing the horse lower would have used it up, so I built the window to its full height with some wall over it.
- **Background:** the carpet, wall, dark board and clock are background. The window isn't, because the garden sways behind it and needs something with depth to hide it.
- **Stick:** the horse can now be pushed 15 degrees either way without showing a hole or touching the wall. The first version would have shown gaps past about 4 degrees.
- **Head and eyes:** these can't turn on their own, because the horse is one solid piece. If you want the stick to move them, I'd need to change the model.

**A framing to try:** the horse is taller than the gap between the title and PRESS START, so tilting alone pushes its rockers into PRESS START. `{"tilt": 8, "dolly": 1.2}` sits it just under the title for the whole drift, and at its lowest dip the rockers touch PRESS START by a pixel at most. The horse is a bit smaller, and you see more of the window. It's drawn in `hobby-horse-framing-idea.png`; I left your `framing.json` alone.

That leaves about 5 ms spare. Would you like me to spend some of it on rounder flower petals and a looser mane? I left the horse alone this time because you hadn't asked for changes to it.

Files are in /home/claude/hobby:
- hobby-horse.glb
- hobby_horse.py
- hobby-horse-preview.png
- hobby-horse-film.gif
- hobby-horse-framing-idea.png
- NOTE.md