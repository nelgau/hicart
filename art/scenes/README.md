# The scenes

3D rooms tried for the title screen, each a `.glb` that
`software/player/scripts/title/glb2scene.py` turns into the file the title loads.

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
(`make title SCENE=gallery/004`; the cart's seven if none is named,
`SCENES` for a few: software/player/Makefile, "The title alone").

**The shot is ours, kept apart.** An attempt's `scene.glb` stays as its
maker sent it. How we frame it under the title goes in a `shot.json`
beside it (`framing.json` until 2026-12-26; docs/TITLE.md, "Step 4c"),
applied to its camera when it's turned into its file (so the cart gets it
too), each change its own commit saying what moved and why:

    { "tilt": 6, "dolly": 1.1, "why": "less of the forehead (Nelson)" }

`pan` moves the whole scene that many pixels right (negative, left),
`tilt` that many down (negative, up), by turning the camera; `dolly` moves
the camera that many times as far from the point it drifts round (1.1,
further away: smaller). `"backdrop": true` says the background colour is
the scene's backdrop by design (the jacket's black), so the preview
doesn't warn that the set runs out. `glb2scene.py --preview` draws the scene
framed, under the title, with what a TV cropping 5% would show outlined
(for judging how things sit), and marks in magenta wherever the set runs
out, anywhere in the frame: some screens show all of it.
