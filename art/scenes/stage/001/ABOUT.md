# stage 001

Made by Claude Opus 5.5, the project's own Claude, on 2026-12-23, from
`../BRIEF.md` and Alex's Vine (`../references/`). Modelled and baked in
Blender: `stage.py` (`cd art && uv run --group render
scenes/stage/001/stage.py` writes `scene.glb`).

- The shed: 6 by 3.6 m on six short stilts, its long side red clapboard
  with a small white-framed window near the far end, its gable end grey
  with a plank door, a round window in it; a low roof under snow; the pole
  leaning from the door to the rocks. The clapboard is one 32 by 32 grey
  texture, tinted by each wall's colour; the window, door and round window
  are cut into the walls' triangles, not laid over them (at 25 m, a quad a
  hair in front of a wall would flicker).
- The sea: a plane with whitecaps in a 32 by 32 colour texture, one tile
  every 5 m, sliding 5 m toward the shore every 4 s and starting over (a
  mover, `tide`), so the waves roll in forever. Seamless: frames 63 rolls
  apart, the camera's drift in the same place, are the same within the
  dither's noise. Its grid is finer near, so the fog has vertices to grade
  it.
- The waterline: the land drops steeply into the water at its edge, so the
  two cross at a sharp angle, which the depth buffer holds.
- Boulders round the stage and along the cove, smooth-shaded, snow where
  they face up; the land snow, darkening to wet shingle near the water.
- Fog from 12 m to 160 m, the mist's colour; the sea fades into it before
  it ends. A low far shore on the left, almost lost in it.
- 2,067 triangles (rocks 882, land 695, sea 336); the crack hunt found none
  in 900 frames. glb2c warns of one T-junction: the far gable's peak,
  touching the roof's ridge from underneath, where nothing can show.
