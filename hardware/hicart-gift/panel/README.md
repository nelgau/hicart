# The panel (draft)

JLC assembles nothing under 70 mm a side, so the gift board goes to them in
a frame, held by mouse-bite tabs. Not settled yet: see docs/GIFT-BOARD.md,
"The shield's gaps, for panel tabs".

- `kikit.json`: KiKit's settings. The mouse bites follow JLC's guide
  (jlcpcb.com/blog/mouse-bite-panelization-guide): 0.6 mm holes, 0.35 mm
  between them, a third of each hole inside the board, a 2 mm gap.
  Four fiducials on the frame, as in JLC's examples.
- `tabs.json`: where the tabs go, read by both scripts below.
- `make-panel.py`: makes the panel: tabs into a copy of the board, then
  KiKit, then KiKit's own footprints out of the placement file.
- `outline-template.py`: the outline at 1:1 with rulers, to print, cut out
  and fit in the shell; with `--tabs`, the tabs and their holes drawn on,
  placed as KiKit places them (checked against a panel it made).

`make panel` (in hardware/hicart-gift/) runs it, with KiKit in Docker.

The same board makes the same panel, byte for byte: make-panel.py seeds
KiCad's id generator (without it, KiKit's random ids shuffled the gerbers).
