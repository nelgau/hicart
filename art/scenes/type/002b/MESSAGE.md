I'll start with the zip: the new requirements, the framing, and where the set runs out.

The warnings reproduce here. Before rebuilding, I'm working out where the brass and book can sit so the title gets dark table behind it. These are flat mock-ups under your framing.

The film is clean. Now a last read through the script, then validating the file and testing it outside this folder.

I'm so glad you love it! The new pass is done, and the F moves now. Watch `type-film.gif` first, since whether the lean feels right is your call. The rest is a note you can hand to your Claude.

---

**Checks:** no magenta, and "room to reframe: enough, every way". There are no guard-band, hole or T-junction warnings. The estimate is 11.6 ms of 22, over the film and two minutes of drift. My camera is unchanged. It hasn't run on a cart.

**The title**
- **Brass:** it's now down the right side, a bit smaller than the photo's and clear of the title at your framing, all through the drift.
- **Book:** it moved further into the top-left corner, because its yellow was close to the title's gold.
- **Table:** it falls into shadow behind the title. Average brightness there went from 108 to 28 out of 255.

**What moves**
- **The F:** it tips about 3° onto its right foot, away from the A, then settles back, every 4.7 seconds. It looks like the letter tilting its head. Its shadow on the table is baked, so that stays still. To stop the lean, set `F_LEAN = 0` in the script.
- **The A:** it's its own node too, with its origin on its left foot. It stays still until you give it a swing.
- **For the stick later:** both letters are built to turn 15°. I checked the F there and no edge shows.
- **The glare:** it still slides across the brass with the camera.

**The note**
- **Triangles:** 475, about 210 of them on screen at once, plus 180 or so in the background.
- **Textures:** 56, all with palettes: 47 at 64×32 with 256 colours, 8 at 64×64 with 16, and 1 at 64×32 with 16.
- **Shading:** baked as before, from one soft lamp plus ambient light. New this time is the pool of light around the type.
- **Background:** the table, book and brass are all flagged as background, which is why a bigger set costs less than the old one (14.4 ms at your framing).
- **Limits:** none held this one back.

The script now reads `framing.json` beside the `.glb` and builds the set to fill it. If you reframe beyond the spare room, rerun it.

Files are in /home/claude/work:
- type-film.gif
- type-preview.png
- type.glb
- make_type_scene.py
