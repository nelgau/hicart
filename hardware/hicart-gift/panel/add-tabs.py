# Draft: put KiKit's tab markers into a COPY of the board, for `kikit panelize`.
# Usage: python3.12 add-tabs.py <board> <out board> <kikit.pretty dir>
# Tabs are where the shell has room for what a tab leaves (GIFT-BOARD.md,
# "The shield's gaps, for panel tabs"): two per side, none on top or bottom.
# The angle is the direction the tab reaches out of the board.
import sys, pcbnew

TABS = [  # (x, y) on the edge, in KiCad mm; angle
    (100.0, 83.75, 0),     # left, upper window (3 to 16.5 from the top)
    (100.0, 111.0, 0),     # left, lower window, between the gold strips
    (199.5, 83.25, 180),   # right, upper window (2.5 to 16)
    (200.0, 111.0, 180),   # right, lower window, between the gold strips
]

board = pcbnew.LoadBoard(sys.argv[1])
for i, (x, y, a) in enumerate(TABS, 1):
    fp = pcbnew.FootprintLoad(sys.argv[3], "Tab")
    fp.SetFPID(pcbnew.LIB_ID("kikit", "Tab"))
    fp.SetReference(f"KT{i}")
    fp.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y)))
    fp.SetOrientationDegrees(a)
    for item in fp.GraphicalItems():
        if isinstance(item, pcbnew.PCB_TEXT) and item.GetText().startswith("KIKIT:"):
            item.SetText("KIKIT: width: 5mm")
    board.Add(fp)
board.Save(sys.argv[2])
