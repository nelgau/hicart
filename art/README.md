# The art

The drawn things the cart shows.

- `scenes/`: the title's 3D scenes, the cart's seven, each with its brief,
  its references and what its maker made (its README; REQUIREMENTS.md is
  what a maker gets).
- `composition/`: the title's layout over the scenes, the mockups it was
  decided from and the script that draws them (its README).
- `fonts/`: Bungee, the title's lettering's (drawn by
  `software/player/scripts/title/lettering.py`), with its license.

The Python here (`pyproject.toml`, through uv) is for the makers' scripts:
Pillow, and Blender as a library (`uv run --group render`) for scenes made
with it. The first title screen, Home Invaders, drawn here until
2026-12-28, is a keepsake in `docs/keepsakes/`.
