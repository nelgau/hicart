# jacket 002b: a note

Made by Claude Opus 5.6, who made 002, on 2026-12-24, from
`REQUIREMENTS.md`, `../BRIEF.md`, its references, and the project's own
Claude's message.

## What's in it

- 1,362 triangles: him 1,200, the wall 162 (33 of them on the screen).
- 13.3 ms of 22, by `glb2c.py`, over the preview and the whole film: him
  10.8, the wall 2.5. No holes, no warnings. Estimated only: it hasn't run
  on the cart.
- `turned.png`: the finished scene with his eyes and head turned, by a test
  of mine that uses `glb2c.py`'s own drawing. Nothing in the file turns them.

| Texture | Size | Kept as |
|---|---|---|
| skin (half his face, used twice) | 64 by 64 | 16 colours |
| the jacket's print | 64 by 32 | 16 colours |
| zipper | 16 by 16 | 16 colours |
| eye | 32 by 32 | 16-bit colour |
| the light on the wall | 64 by 64 | 8-bit grey |

The first four are 002's, byte for byte.

## What changed

- **The script.** `jacket.py` makes everything, and nothing is read from the
  page. Before changing anything I compared it with 002's model part by part:
  every point, colour, texture coordinate and texture was the same.
- **What's never seen is gone.** The cart draws triangles that face away, so
  the back of the hood and the insides were costing time. He's looked at from
  12.5 degrees round and 8.8 up and down each way, from up to 1.4 times as
  far, and with his head turned; whatever none of that shows is left out. The
  same model whole takes 17.1 ms, and 10.7 without it. If the framing ever
  goes further round than that, raise `LOOK_ROUND` and run it again.
  `--keep-hidden` keeps everything.
- **The eyes** are whole balls, `eye_left` and `eye_right` (his left and
  right), with their origins at their centres. Tested to 20 degrees each way:
  they touch nothing and show no edge.
- **The head** is its own node too, its origin between his ears. It turns or
  tilts 15 degrees each way, and looks down 15 and up 10, without touching
  the hood.
- **The drawstring** sways again, 5.7 degrees each way every 3.3 s.
- **The T-junction** at the zipper's top is gone. A second, at the top of the
  hood, showed up on the way, and is gone too.
- **Texture loads** went from 12 a frame to 7: one a node for each texture.

## The background: yes

The other six scenes fill the frame with a place and its light. Beside them
the plain black looked unfinished rather than dark. But a room would compete
with him, so he has a wall in the same dark: plum and violet, from the dark in
Nelson's photo, lit by the red screen that lights his face, with his shadow
thrown up it.

- The shadow is really his: every triangle projected from the light onto the
  wall. The drawstring is left out of it, since the real one sways and a
  painted one can't.
- With `"backdrop": true` taken out, `glb2c.py` finds no bare edge and enough
  room to reframe every way. I left `framing.json` alone, but that flag can go
  now, so the checks run.
- `framing.json` and the camera otherwise suit it as they are.
- Its tiles are small enough that none on the screen comes near the cart's
  guard band: there's about 10% to spare. The first version's were too big,
  and the light slid on the cart (`glb2c.py` warns of it now). The picture
  the preview draws is the same with either.

## For when the eyes move

What the first viewer did, which Nelson liked:

- A new place to look every 1.7 s, reached by covering 35% of what's left each
  frame (it ran at about 30 a second), then held still.
- About 11 degrees at most from side to side, and 9 up and down.
- The head turned the same way, about 4 degrees.
- After the pointer stopped, he held the look for 3 s before wandering again.

One thing to know first: `glb2c.py` gives each mesh to the nearest moving node
above it, and that node's place is fixed. The eyes are under the head, so if
both move, the eyes won't follow the head until one movement can carry another.

## The limit that held it back most

That one: a node has one movement, and it doesn't add to its parent's. With
more, he'd breathe: the whole of him rising and falling a little, his head
turning after his eyes, as in the viewer. I'd pay from the 8.7 ms he leaves.

Not judged: how his reds hold up over composite on a real TV.
