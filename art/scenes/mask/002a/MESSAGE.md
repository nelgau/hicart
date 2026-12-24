I'll make the mask scene: a clear painted mask modelled from the still, checked through your preview tool as I go. You'll get back the `.glb`, its script, the preview and a short note.

Strong start: it already reads as the mask. Now I'll look closer at the plastic, the rim and the sculpt.

The shadow as a second face works well. One doubt: a beige wall behind clear plastic reads as skin. I'll compare wall colours before going further.

The tilt works well. One real flaw: the string dips into the nose by a millimetre. I'll make the script hold it clear of the face, then tidy up and validate.

One last flaw at the cart's size: the thin dark line inside the rim breaks into dots at upper right. I'll soften it, then make the final files.

The dots come from the ring next to the rim, which I'd forced darker than the rest. Fixing that directly.

The mask scene is done. The mask hangs in the air and slowly tilts its head. A lamp shines through it, so its painted face lands on the wall behind as a second, blurred one. The tilted angle and the string across the nose come from the still.

I've only seen this in your preview tool, not on a cart or a TV.

## The note

- **Time:** 18.0 ms of the 22, at the worst of 40 moments I sampled across the whole drift and swing.
- **Triangles:** 1,512. The clear plastic is 1,007, the paint 337, the string 80, the shadow 48, the wall 32 and the gleam 8.
- **Textures:** 14, all in 16-bit colour. Eight are 64×32 for the wall and six are 32×64 for the shadow. The mask itself has none.
- **Shading:**
  - The mask is lit by a lamp and a ceiling bounce, baked into its vertices. The script adds vertices where the shading bends most.
  - The shadow is worked out by shining the lamp through the finished mask.
- **Checks:** the `.glb` loads back with no T-junctions and passes the glTF validator without errors. The C that `glb2c.py` writes compiles against a stand-in `scene.h` I wrote. The mask stays between rows 62 and 208, clear of the logo and PRESS START.

**What I decided that the brief didn't say**
- **The wall is pale green, not the still's beige.** Beige behind clear plastic looked like skin.
- **The mask sits left of centre,** to leave room for its shadow.
- **It swings 13° each way over 9 seconds,** and the shadow turns with it.
- **The lower lip gleams** as the mask passes through the middle of its swing. To remove it, delete the `gleam` node in the script.
- **The shadow is a sheet of glass 2 cm in front of the wall,** so that it can move. That's far enough apart not to flicker, but check it on the cart.
- **The lips are a strong red,** toned down slightly from the still. Check them on a TV over composite.

**The limit that held me back most:** glass takes its transparency only from vertices, never from a texture. Every soft edge on the plastic (the rouge, the reflections) therefore costs triangles, and the plastic alone takes 6.3 ms. With transparency in a texture, I'd paint those at full detail on far fewer triangles. That should pay for itself, so I wouldn't need to give anything up.

Files are in /home/claude/out:
- mask.glb
- make_mask.py
- mask-preview.png
- mask-turning.gif