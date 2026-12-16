# The panel (draft)

JLC assembles nothing under 70 mm a side, so the gift board goes to them in
a frame, held by mouse-bite tabs. Not settled yet: see docs/GIFT-BOARD.md,
"The shield's gaps, for panel tabs".

- `kikit.json`: KiKit's settings. The mouse bites follow JLC's guide
  (jlcpcb.com/blog/mouse-bite-panelization-guide): 0.6 mm holes, 0.35 mm
  between them, a third of each hole inside the board, a 2 mm gap.
  Four fiducials on the frame, as in JLC's examples.
- `tabs.json`: where the tabs go, read by both scripts below.
- `add-tabs.py`: puts the tabs into a copy of the board, for KiKit.
- `outline-template.py`: the outline at 1:1 with rulers, to print, cut out
  and fit in the shell; with `--tabs`, the tabs and their holes drawn on,
  placed as KiKit places them (checked against a panel it made).

`make panel` (in hardware/hicart-gift/) runs both, with KiKit in Docker.

Open, not yet solved:
- KiKit gives the panel's parts new random ids on every run, and KiCad
  orders what it plots by them, so the gerbers from two runs hold the same
  shapes in a different order: `make check` can't compare them byte for
  byte yet.
- KiKit's fiducials and tooling holes come out in the placement file.
