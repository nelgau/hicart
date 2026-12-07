# The rendered explorations (11-03, the canvas's boards 9 to 12)

The title screen's room built as a scene graph in Python and rendered by
Blender's Cycles, set to behave like a 1998 workstation ray tracer: no bounce
light, hard shadows from point lights, glossy plastic, one reflection; at the
N64's 320x240, then cut to its 16-bit colour with ordered dithering. Kept for
reference: Nelson chose the drawn one, `../title.py` (board 8), as the title
screen. If motion is ever wanted (a camera move before the title settles),
the room is already built here.

    cd art
    uv run --group render title/rendered/screen.py        # the TV's texture, first
    uv run --group render title/rendered/render.py        # board 9: front on
    uv run --group render title/rendered/n64.py           #   its N64 version
    uv run --group render title/rendered/corner.py        # board 11: the corner, from the floor
    uv run --group render title/rendered/stamp.py corner-raw.png corner-n64.png
    uv run --group render title/rendered/tvshot.py        # board 12: down the room, out of the TV
    uv run --group render title/rendered/stamp.py tvshot-raw.png tvshot-n64.png

Everything lands in `build/rendered/`. Each frame takes 10 to 40 seconds on
two cores.
