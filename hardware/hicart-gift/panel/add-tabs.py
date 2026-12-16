# Draft: put KiKit's tab markers into a COPY of the board, for `kikit panelize`.
# Usage: python3 add-tabs.py <board> <out board>, with KiCad's Python and
# KiKit (its own footprint library holds the tab marker).
# Where the tabs go is in tabs.json, beside this file.
import json, os, sys, pcbnew, kikit

TABS = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "tabs.json")))

KIKIT_FP = os.path.join(os.path.dirname(kikit.__file__), "resources", "kikit.pretty")

board = pcbnew.LoadBoard(sys.argv[1])
for i, t in enumerate(TABS["tabs"], 1):
    x, y, a = t["x"], t["y"], t["angle"]
    fp = pcbnew.FootprintLoad(KIKIT_FP, "Tab")
    fp.SetFPID(pcbnew.LIB_ID("kikit", "Tab"))
    fp.SetReference(f"KT{i}")
    fp.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y)))
    fp.SetOrientationDegrees(a)
    for item in fp.GraphicalItems():
        if isinstance(item, pcbnew.PCB_TEXT) and item.GetText().startswith("KIKIT:"):
            item.SetText(f"KIKIT: width: {TABS['width_mm']}mm")
    board.Add(fp)
board.Save(sys.argv[2])
