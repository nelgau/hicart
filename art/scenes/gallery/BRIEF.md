# A scene for the title screen: the gallery

One of Alex's Vines, from 2013, is a rainbow umbrella spinning in a white
gallery room (2013-05-16, bEg9nFjOzqg; frames in `references/`). The title
screen already draws the umbrella, spinning. This scene is the room around
it, as an N64 game of 1998 would have had it.

**The umbrella.** Don't model it: we draw it. Put an empty node named
`umbrella` where its centre goes. At scale 1 it's 1.0 m across, a shallow
dome 0.12 m deep, facing along the node's local +Z and spinning about that
axis; scale the node to size it (the real one was about 1.1 m). The
preview draws it as the title will, and counts its time (about 2 ms) in
the scene's.

## What we're after

In Nelson's words: open and spacious. Soft gallery light from above, with
very little directional light: no sunbeams, no window shapes on the walls;
too much of it is drama that's trying too hard. The contrast comes from
the room itself: bright spots where light gets in (like the slit between
the walls at the right-hand corner), soft shade into corners and behind
things, and walls broken up by their texture. A good range of values
across the scene and across each wall.

`references/gallery-001-the-light-we-like.png` is an earlier attempt
(gallery 001), drawn by the preview: the light we like. Its drop cloth is
the part to do better.

## What we've learned

From the attempts so far (`001`, `005-A`, `005-B`, `006-A`):

- The drop cloth's folds, traced from the frames, are what made the room
  recognizable. They're worth the care.
- Even light from the whole ceiling left the white walls flat: their
  light used about 7 of the 32 levels a colour has, so the dither showed.
  Light with more range uses more of them.
- Thin dark seams at the foot of the walls broke into dashes, and the
  crinkled edge of the cloth against the floor read as a glitch at 240
  lines, though both are true to the Vine.
- Strong sun through windows, and beams across the walls, made the room
  dramatic, and made the umbrella look pasted on: the title lights it
  softly from above, mostly ambient, and a room whose light agrees with
  that makes it belong.
- A small umbrella in a big room reads as spacious; the closer the
  camera, the smaller the room feels.
