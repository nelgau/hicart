I'll unpack the kit, read its notes on what a layout has to live with, then try framings and send back sheets with their scripts.

The measurements now match the real renderer. Most scenes can move only 3 to 15 pixels before the set ends. Now a broad first pass over many placements, all on the default framing.

Several of these have promise. The four-line block at left is strong type, but it needs a pan the scenes can't give. Next I'll frame the likelier ones scene by scene.

The split title works across most scenes, but the type scene is tight there. Next, the left-justified candidates with their own framings.

Two real constraints turned up. The jacket can't go closer than its default frame without passing 22 ms, and the gallery shows a stray gap somewhere. I'll find that gap.

The gallery only stays clean at about its default distance, so I'll frame it there. Now the four layouts as proper scripts, each with its own framing table.

Nearly there. Two tweaks: the house is cropped at right in the corner layout, and at that size BRAINWORMS reads as two words in the bookends. Then I'll check the drift sheets.

The corner layout holds at both ends of the swing. Now the house framing comparison, which failed on a bug in my test script.

One stray pixel shows up in the horse at some point in the drift. I'll find it, and also work out how far the type scene would need to pull back for the bookends to clear it.

I'd choose the corner layout: the title as a left-justified block, low in the frame. I made three layouts, each with a sheet and the script that draws it. The eighth cell of each sheet shows the lettering alone in the safe area.

**1. Corner (my pick).** FERKOVIAN sits small over a large BRAIN / WORMS, all cut to one width, with PRESS START on the same left edge.
- **Why it works:** Each subject moves up and right and just reaches into the block: the umbrella slides behind it, and the shed sits on top of FERKOVIAN. The faces stay clear.
- **Type scene:** The A and F stay about 40 pixels from the title, the most of the three.
- **Where it struggles:** BRAINWORMS breaks over two lines, and FERKOVIAN is only 13 pixels tall. At one end of the camera's swing, the title clips the corner of the mask's lips.

**2. Bookends (centred).** FERKOVIAN is at the top and BRAINWORMS at the bottom, with the subject between them.
- **Why it works:** It has the biggest lettering and the most title-screen presence. The scenes are already built around a centred subject, so they need little reframing. The boot, the mane and the washing-line pole all tuck up into FERKOVIAN.
- **Where it struggles:** In the type scene, A and F sit 3 pixels from the title, which is the cluster you warned about. Pulling back about 1.25 times would give 12 pixels, but the table ends before that.

**3. Caption (one line).** The title runs low across the full safe width.
- **Why it works:** The scenes look their best here, large and almost uncovered.
- **Where it struggles:** At 13 pixels tall, the title reads more like a credit than a logo.

**Why the corner:** it's the only one that follows both of your lessons in all seven scenes, a slight overlap everywhere and type kept apart. It also held steady in the mid-crossfade frames I tried. If you extend the table in the type scene, bookends becomes a real rival.

Some things I found along the way:
- **The scenery ends almost at the default frame.** Panning or pulling back soon shows bare edges, so big sideways moves are out. All my framings stay clear of the edges through the whole drift.
- **Drawing time is tight for two scenes.** By `glb2c.py`'s estimate, the jacket takes 21.8 ms and the horse 21.7 ms of the 22 ms budget. That estimate is only good to about 8%, so check both on the cart. The jacket can't come any closer.
- **PRESS START needs a full dark outline, not just a shadow.** In the corner and caption layouts it nearly disappears on the horse's pale floor and the gallery's cloth. It's also weak on the chair's pink in all three.

I judged these on a screen, not over composite on a TV. The small FERKOVIAN in the corner layout is the first thing I'd check there.

To run a script, put it beside `compose.py`. Adding `--moments` draws every scene at the three drift moments.

I'd go with the corner layout. The three sheets and their scripts are attached: `layout_corner`, `layout_bookends` and `layout_caption`, each as a `.png` and a `.py`.

The quickest way to test the choice is to put the corner layout on a real TV over composite and see whether the small FERKOVIAN still reads. If it doesn't, the block can go up a size (18, 32 and 30 pixels instead of 17, 30 and 28), though it then sits closer to the mask's lips and the A/F blocks.
