# The panel (draft)

JLC assembles nothing under 70 mm a side, so the gift board goes to them in
a frame, held by mouse-bite tabs. Not settled yet: see docs/GIFT-BOARD.md,
"The shield's gaps, for panel tabs".

- `kikit.json`: KiKit's settings. The mouse bites follow JLC's guide
  (jlcpcb.com/blog/mouse-bite-panelization-guide): 0.6 mm holes, 0.35 mm
  between them, a third of each hole inside the board, a 2 mm gap.
- `add-tabs.py`: where the tabs go, put into a copy of the board.
- `outline-template.py`: the outline at 1:1 with rulers, to print, cut out
  and fit in the shell.

By hand, for now (KiKit 1.8, with KiCad's Python):

    python3.12 add-tabs.py ../hicart-gift.kicad_pcb /tmp/tabbed.kicad_pcb <kikit.pretty>
    kikit panelize -p kikit.json /tmp/tabbed.kicad_pcb build/panel/panel.kicad_pcb
