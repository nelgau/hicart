I'll build the horse in its room as a scripted model with the light baked in. I'll check it in your previewer as I go, then send back the four things `REQUIREMENTS.md` asks for.

The hobby horse is ready: Alex's horse in its room, with the rubber mask, the startled eye, and the three plastic flowers in its mouth. It rocks gently on its own rockers, sun comes through the window onto the carpet, and the leaves outside sway a little.

- **Time:** `glb2c.py --preview` estimates 20.2 ms against the 22 ms limit. I also drew every frame of a 14-second sway, and the worst was 20.4 ms.
- **Size:** it has 1,658 triangles and nine small textures.
- **Checks:** I loaded the file back. There are no T-junctions, nothing passes through anything else, and no gaps showed in those 14 seconds. It hasn't been on a real cart or a TV.

These are the choices you may want to look at:
- **Framing:** I turned the camera slightly and lowered the sill, so the logo sits almost entirely on dark wood. PRESS START falls mostly in the horse's shadow.
- **Colour:** I kept the wall and rockers browner than the photo because of your warning about reds. Only a TV over composite will show if that's enough.
- **Shadow:** the horse's shadow is baked into the carpet, so it stays still while the horse rocks.
- **Clock:** I couldn't read the one on the sill in the photo, so it says 9:29, for the N64's North American launch date. You can change it in the script.

The limit that held it back most was the cost of rows of pixels, at 13.1 of the 20.2 ms. With more, I'd give the flowers rounder petals and the mane looser hair. I'd pay for it by softening the sun patches on the carpet.

I added a short film of it rocking, since the preview only shows stills. It's drawn with the preview's own code, so it should be close to what the cart will show.

Files are in /home/claude/hobby:
- hobby-horse.glb
- hobby_horse.py
- hobby-horse-preview.png
- NOTE.md
- hobby-horse-rocking.mp4
