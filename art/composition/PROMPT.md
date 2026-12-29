# Laying out the title screen

The title screen of an N64 cart draws one of seven small 3D scenes,
crossfading from one to the next, with the title over them: FERKOVIAN
BRAINWORMS, and PRESS START. We're deciding how the title sits over the
scenes: centered, left-justified, or something else. We'd like a fresh
eye's ideas for how the elements could be placed.

`compose.py` draws each scene as the cart does, framed as you choose, with
the title where you choose. Its notes say what a layout has to live with.
`python3 compose.py example out.png` is a start.

What we'd like back:

- Two to four layouts you'd try. For each, one sheet: all seven scenes
  with the title, each scene framed to suit it, and the script that made
  it.
- For each, a few sentences: why it works, and where it struggles.
- Which you'd choose, and why.

What we've learned: the title and the scene don't need clearance between
them. A slight overlap, the subject reaching into the title, can make it
feel composed, a decision made on purpose. Where the scene is lettering
itself (type), keep them apart: together they become one cluster of
typography.
