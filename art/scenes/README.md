# The scenes

3D rooms tried for the title screen, each a `.glb` that
`software/title/scripts/glb2c.py` turns into C.

- `REQUIREMENTS.md`: what any scene must be. Give it to whoever makes one.
- One folder per subject (`gallery/`), with its `BRIEF.md`: what was asked.
- In it, one numbered folder per attempt (`001/`, `002/`, …): `scene.glb`,
  the script that made it, and `ABOUT.md` (who made it, from what).

A new attempt is a new number; the title builds the ones listed in
`software/title/Makefile` (`SCENES`).
