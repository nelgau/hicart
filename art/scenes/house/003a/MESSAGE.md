I'll build the house scene as a script-written `.glb`, check it through your preview as I go, and send back the four things `REQUIREMENTS.md` asks for. I'm starting with a close look at the three stills, since the shape and details matter most.

The house is done, and it comes out at 15.5 ms of its 22 in your preview. The camera stands where Alex stood when he filmed the summer Vine.

**What's in it**
- **The house:** I measured its shape from corners in all three stills. It has the white-trimmed windows, the double doors with their two white discs, and the pale roof.
- **Around it:** the pole with its two braces and pulley, the boulder, the flat rock, and the shed by the water.
- **What moves:** the purple towels, two small cloths and the big white sheet blow on the line, and the sea drifts.
- **From his own frame:** the meadow, the far shore, the flat rock and the thin cloud are painted from his 2015 still, so that's his actual grass. `house.py` needs that still to rebuild the scene.

**Where I left the photo**
- **Washing:** I moved it left, off the roof. In the still, the big sheet hides the ridge, and the house's shape seemed to matter more.
- **Pole:** I shortened it, or its top would stand behind the logo.
- **Stovepipe:** it's from the 2017 winter still. In summer the sheet covers that spot, so it may not have been there yet. The note says how to remove it.

I checked the whole camera drift. No holes or cracks show, nothing but sky gets behind the logo, and no surfaces cut through each other.

**Check on the cart:** the far shore is 110 m from the scene's origin. If your runtime packs positions into 16 bits at a fixed scale, make sure that fits.

**The limit that held me back most** was four moving things, each of them rigid. The sheets swing like boards on a hinge, and I'd have loved a ripple running through the cloth. The note says what I'd give up to pay for it.

I added one thing you didn't ask for: `house-moving.mp4`, 14 seconds of the scene in motion, because the preview can't show how the washing swings. The triangle count, textures and shading are in `house-note.md`.
