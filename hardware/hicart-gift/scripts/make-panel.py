# The board in its frame for JLC: python3 scripts/make-panel.py <board> <panel>
# Runs with KiCad's Python and KiKit (in KiKit's container, by `make panel`).
#
#   0. Fill the board's zones, on the board alone and by its own rules, so
#      the panel carries the copper the board's DRC sees. Nothing refills
#      them later: a refill on the panel keeps copper off the mouse-bite
#      holes instead of off the board's edge, and so brings it closer to
#      the edge at the tabs (the Makefile plots without --check-zones).
#   1. Put KiKit's tab markers into a copy of the board, where
#      manufacturing/tabs.json says (the copy is kept beside the panel,
#      to look at).
#   2. Panelize it with KiKit, as manufacturing/kikit.json says.
#   3. Move one fiducial (front and back) along the rail, as
#      manufacturing/fiducials.json says, so the four aren't symmetric.
#   4. Mark KiKit's own footprints (fiducials, tooling holes) as "not in
#      the position files": they aren't parts, and JLC's placement file
#      should list only parts.
#   5. Give the panel the board's design rules (its .kicad_pro), so DRC
#      on the panel checks what the board's DRC checks.
#
# KiKit gives every item on the panel a new id, and KiCad orders what it
# plots by those ids, so with random ids each panel's gerbers came out
# shuffled. KiCad's id generator is seeded first, so the same board makes
# the same panel, byte for byte, and `make check` can compare it.
import json, os, sys
import pcbnew

pcbnew.KIID.SeedGenerator(1)

import kikit
from kikit.ui import cli

SETTINGS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "manufacturing")
TABS = json.load(open(os.path.join(SETTINGS, "tabs.json")))
FIDS = json.load(open(os.path.join(SETTINGS, "fiducials.json")))
KIKIT_FP = os.path.join(os.path.dirname(kikit.__file__), "resources", "kikit.pretty")

board_in, panel_out = sys.argv[1], sys.argv[2]
tabbed = os.path.join(os.path.dirname(panel_out), "tabbed.kicad_pcb")

# 1. The tab markers. The angle is the direction the tab reaches out.
board = pcbnew.LoadBoard(board_in)
pcbnew.ZONE_FILLER(board).Fill(board.Zones())       # 0.
for i, t in enumerate(TABS["tabs"], 1):
    fp = pcbnew.FootprintLoad(KIKIT_FP, "Tab")
    fp.SetFPID(pcbnew.LIB_ID("kikit", "Tab"))
    fp.SetReference(f"KT{i}")
    fp.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(t["x"]), pcbnew.FromMM(t["y"])))
    fp.SetOrientationDegrees(t["angle"])
    for item in fp.GraphicalItems():
        if isinstance(item, pcbnew.PCB_TEXT) and item.GetText().startswith("KIKIT:"):
            item.SetText(f"KIKIT: width: {TABS['width_mm']}mm")
    board.Add(fp)
board.Save(tabbed)

# 2. The panel.
cli.main(args=["panelize", "-p", os.path.join(SETTINGS, "kikit.json"), tabbed, panel_out],
         standalone_mode=False)

panel = pcbnew.LoadBoard(panel_out)

# 3. One fiducial off the symmetry: on each side, the one nearest the top
#    right corner moves toward the middle (found by place, not by the name
#    KiKit happens to give it).
edges = panel.GetBoardEdgesBoundingBox()
corner = pcbnew.VECTOR2I(edges.GetRight(), edges.GetTop())
fids = [fp for fp in panel.GetFootprints() if fp.GetReference().startswith("KiKit_FID")]
for flipped in (False, True):
    side = [fp for fp in fids if fp.IsFlipped() == flipped]
    fp = min(side, key=lambda f: (f.GetPosition() - corner).EuclideanNorm())
    fp.Move(pcbnew.VECTOR2I(-pcbnew.FromMM(FIDS["offset_mm"]), 0))

# 4. KiKit's footprints out of the position files.
for fp in panel.GetFootprints():
    if fp.GetReference().startswith("KiKit_"):
        fp.SetExcludedFromPosFiles(True)
panel.Save(panel_out)

# 5. The board's rules for the panel.
import shutil
shutil.copyfile(os.path.splitext(board_in)[0] + ".kicad_pro",
                os.path.splitext(panel_out)[0] + ".kicad_pro")
