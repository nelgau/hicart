# The scenes

The 3D rooms the title shows, each a `.glb` that
`software/player/scripts/title/glb2scene.py` turns into the file the title
loads. The cart's seven, in the order they're listed in
`software/player/scenes.mk`.

- `REQUIREMENTS.md`: what any scene must be. Give it to whoever makes one.
- One folder per subject (`gallery/`), with its `BRIEF.md`: what was asked,
  as little as will do, so whoever makes it uses their own judgment; its
  `references/`: the frames of Alex's Vines and the photos it's made from;
  and the attempt the cart shows, named for the chat that made it, its
  passes lettered: the chat "horse 002-A" is `horse/002a`, its second pass
  `002b` (letters, not hyphens: the folder's name becomes a C name). In
  it: `scene.glb`, the script that made it and anything the script reads,
  `ABOUT.md` (who made it, from what), our `shot.json`, and the maker's
  own words, `MESSAGE.md` (its reply) and any note.

Only what goes forward is kept (Nelson, 2026-12-28): the earlier attempts,
the subjects that didn't make the cart (the escalator, the stage) and the
ideas not tried are in git's history, the last commit that had them
3f3a217 (`git show 3f3a217:art/scenes/gallery/004/ABOUT.md`, or
`git checkout 3f3a217 -- art/scenes/gallery/004` to have one back).

A new attempt is a new folder beside the one it replaces, which goes when
the new one is on the cart; the title draws one at a time
(`make title SCENE=gallery/006c`; the cart's seven if none is named,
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
further away: smaller). `"backdrop": true` says the background color is
the scene's backdrop by design (the jacket's black), so the preview
doesn't warn that the set runs out. `glb2scene.py --preview` draws the scene
framed, under the title, with what a TV cropping 5% would show outlined
(for judging how things sit), and marks in magenta wherever the set runs
out, anywhere in the frame: some screens show all of it.
