# Manufacturing: every decision about making the board

The programs that use these are in ../scripts/, and the Makefile runs
them: `make panel`, then `make fab`. The notes (the deviations from JLC's
rules, the outputs) are in ../docs/manufacturing.txt.

- `kikit.json`: the panel. JLC assembles nothing under 70 mm a side, so
  the board goes to them in a frame, held by mouse-bite tabs. The bites
  follow JLC's guide (jlcpcb.com/blog/mouse-bite-panelization-guide):
  0.6 mm holes, 0.35-0.4 mm between them, a third of each hole inside the
  board, a 2 mm gap. Four fiducials on the frame, as in JLC's examples. The frame's
  side rails are cut across (mouse bites) at the board's top and bottom
  edges, and nowhere else: the top and bottom rails snap off first, then
  each side rail comes away at its two tabs.
- `tabs.json`: where the tabs go, where the shell has room for what a tab
  leaves (docs/GIFT-BOARD.md, "The shield's gaps, for panel tabs"). Each
  tab is a point on the board's edge, in KiCad's mm, and the direction it
  reaches out of the board (0: out of the left edge, 180: out of the
  right). In order: left upper window (3 to 16.5 mm from the top), left
  lower window (between the gold strips), right upper window (2.5 to 16),
  right lower window (between the gold strips).
- `fiducials.json`: how far one of the four fiducials moves along the
  rail. Four symmetric fiducials match a panel loaded the wrong way round
  as well as the right one; with one moved, the machine refuses a wrong
  panel. JLC asks for exactly this: four 1 mm fiducials, 3.85 mm from the
  edge, one offset by 5 mm for error prevention. The one that moves is
  the fiducial nearest the panel's top right corner, front and back,
  toward the middle of the rail.
- `jlc-corrections.csv`: corrections to JLC's placement, per LCSC part,
  for where JLC's part orientation differs from KiCad's.

The panel comes from scripts/make-panel.py: the tabs into a copy of the
board, KiKit, then KiKit's own footprints out of the placement file. The
same board makes the same panel, byte for byte: it seeds KiCad's id
generator (without that, KiKit's random ids shuffled the gerbers).
scripts/outline-template.py draws the outline at 1:1 to print and fit in
the shell; with `--tabs`, the tabs and their holes, placed as KiKit
places them.
