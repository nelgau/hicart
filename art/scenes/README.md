# The scenes

3D rooms tried for the title screen, each a `.glb` that
`software/title/scripts/glb2c.py` turns into C.

- `REQUIREMENTS.md`: what any scene must be. Give it to whoever makes one.
- One folder per subject (`gallery/`), with its `BRIEF.md`: what was asked,
  as little as will do, so whoever makes it uses their own judgment; and
  its `references/`: the frames of Alex's Vines and the photos it's made
  from.
- `ideas/`: subjects not yet tried, and their references.
- In it, one numbered folder per attempt (`001/`, `002/`, …): `scene.glb`,
  the script that made it, and `ABOUT.md` (who made it, from what). An
  attempt made in its own chat from a package is named for that chat, its
  passes lettered: the chat "horse 002-A" is `horse/002a`, its second
  pass `002b` (letters, not hyphens: the folder's name becomes a C name).
  Beside them, its own words: `MESSAGE.md` (its reply) and any note.

A new attempt is a new number; the title draws one at a time
(`make title SCENE=gallery/004`; gallery/001 if none is named).
