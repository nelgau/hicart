# The gift board's fabrication outputs, from the board and schematic, with
# every setting written here rather than remembered by a KiCad dialog (the
# plot dialog keeps its choices only if the board is saved after plotting:
# PLAN, "The fab outputs from one command").
#
#   make panel    the board in its frame for JLC, with KiKit, into
#                 build/panel/; the outputs below are made from it
#   make fab      gerbers, drill files, BOM and placement into build/fab/,
#                 the gerbers' zip, and the placement in JLC's form (its
#                 column names, and the corrections in
#                 manufacturing/jlc-corrections.csv)
#   make check    the same outputs compared with production/$(REV)/, the
#                 files sent for that revision (timestamps aside)
#   make check-production ZIP=<the fab's archive>
#                 the fab's production files, before confirming them,
#                 against production/$(REV)/: every change they made, named
#                 by the rule of their process that explains it, or
#                 flagged (scripts/check-production.py)
#   make clean
#
# Needs kicad-cli on the PATH (KiCad 10: Homebrew's on the Mac, the KiCad
# PPA in Claude's workspace), and Docker for the panel.
#
# The folder: the design (hicart-gift.kicad_*); scripts/, every program
# run here; manufacturing/, every decision about making it (its README);
# build/, derived and never committed; production/<rev>/, what was sent.

KICAD_CLI ?= kicad-cli
BOARD := hicart-gift
PCB := $(BOARD).kicad_pcb
SCH := $(BOARD).kicad_sch
REV ?= rev-a
OUT := build/fab
KICAD_OUT := build/kicad

# The panel. KiKit runs in its own container, pinned by digest (KiKit
# 1.8.1 on KiCad 10; built for Intel only, so Rosetta runs it on an
# Apple Mac). It makes only the panel: every file JLC gets is made from
# it below, by our own kicad-cli. Where KiKit is installed natively (as in
# Claude's workspace), point KIKIT_PYTHON at a Python that has it.
KIKIT_IMAGE := yaqwsx/kikit@sha256:eb6804a47de879c8854d702a5566da4dd48167e44a0d341f364dea007587c12e
KIKIT_PYTHON ?= docker run --rm --platform linux/amd64 -v "$(CURDIR)":/work -w /work \
	--entrypoint python3 $(KIKIT_IMAGE)
PANEL_DIR := build/panel
# Named as the board is, so the files made from it keep the board's names.
PANEL := $(PANEL_DIR)/$(PCB)
# What KiCad reads of the design, copied into a folder of its own before
# the panel is made. KiCad also reacts to whatever sits beside the board:
# the lock it keeps while the project is open in KiCad shifted every ID in
# the panel by one, and so the order of every pad-carrying gerber (Dec 18).
# A file KiCad needs that's missing here shows up in `make check`.
PANEL_SRC := build/panel-src
DESIGN := $(PCB) $(BOARD).kicad_pro $(wildcard $(BOARD).kicad_dru)

# The layers JLC needs, in the order of the stackup (four copper layers).
LAYERS := F.Cu,In1.Cu,In2.Cu,B.Cu,F.Paste,B.Paste,F.Silkscreen,B.Silkscreen,F.Mask,B.Mask,Edge.Cuts

# Gerbers as rev A's were plotted: 4.6 in mm, Protel extensions, X2 only
# as comments, no netlist attributes, and the mask's openings cut out of
# the silkscreen. The zones are plotted as the panel has them, filled on
# the board alone (scripts/make-panel.py), never refilled here.
GERBER_FLAGS := --layers $(LAYERS) --precision 6 --no-x2 --no-netlist \
	--subtract-soldermask

# Drill files: Excellon in mm, decimal, PTH and NPTH apart, absolute origin.
DRILL_FLAGS := --format excellon --excellon-units mm \
	--excellon-zeros-format decimal --excellon-separate-th \
	--drill-origin absolute

# The BOM: one line per value and footprint, every reference spelled out
# (no "C1-C5" ranges: JLC reads each one), DNP parts left out. Parts
# marked "exclude from BOM" (J1, J3, H1, H2, the test points) are left out
# by KiCad itself.
BOM_FLAGS := --fields 'Reference,Value,Footprint,$${QUANTITY},MFR,MPN,LCSC' \
	--labels 'Reference,Value,Footprint,Qty,MFR,MPN,LCSC' \
	--group-by 'Value,Footprint' --ref-range-delimiter '' --exclude-dnp

# Placement: both sides in one CSV, mm, every coordinate as seen from the
# top, DNP parts left out. Footprints marked "exclude from position
# files" are left out by KiCad itself.
POS_FLAGS := --format csv --units mm --side both --exclude-dnp

.PHONY: panel fab check check-production clean
panel: $(PANEL)

$(PANEL): $(DESIGN) scripts/make-panel.py \
		manufacturing/kikit.json manufacturing/tabs.json manufacturing/fiducials.json
	rm -rf $(PANEL_DIR) $(PANEL_SRC) && mkdir -p $(PANEL_DIR) $(PANEL_SRC)
	cp $(DESIGN) $(PANEL_SRC)/
	$(KIKIT_PYTHON) scripts/make-panel.py $(PANEL_SRC)/$(PCB) $@
	rm -f $(PANEL_DIR)/~*.lck   # KiKit's locks, left when its container exits

fab: $(OUT)/.done $(OUT)/$(BOARD)-all-pos.csv

$(OUT)/.done: $(PANEL) $(wildcard *.kicad_sch) $(BOARD).kicad_pro
	rm -rf $(OUT) $(KICAD_OUT) && mkdir -p $(OUT) $(KICAD_OUT)
	$(KICAD_CLI) pcb export gerbers $(GERBER_FLAGS) -o $(OUT)/ $(PANEL)
	$(KICAD_CLI) pcb export drill $(DRILL_FLAGS) -o $(OUT)/ $(PANEL)
	$(KICAD_CLI) sch export bom $(BOM_FLAGS) -o $(OUT)/$(BOARD)-bom.csv $(SCH)
	$(KICAD_CLI) pcb export pos $(POS_FLAGS) -o $(KICAD_OUT)/$(BOARD)-pos.csv $(PANEL)
	rm -f $(OUT)/*.gbrjob
	cd $(OUT) && zip -q -X $(BOARD)-$(REV).zip *.g* *.drl
	touch $@

# The placement in JLC's form, from KiCad's: on its own, so changing a
# correction redoes only this file (KiCad isn't run again).
$(OUT)/$(BOARD)-all-pos.csv: $(OUT)/.done manufacturing/jlc-corrections.csv scripts/jlc-cpl.py
	python3 scripts/jlc-cpl.py $(KICAD_OUT)/$(BOARD)-pos.csv \
		$(OUT)/$(BOARD)-bom.csv manufacturing/jlc-corrections.csv $@

check: fab
	scripts/check-fab.sh $(OUT) production/$(REV)

check-production:
	@test -n "$(ZIP)" || { echo "make check-production ZIP=<the fab's archive>"; exit 2; }
	python3 scripts/check-production.py "$(ZIP)" production/$(REV)

clean:
	rm -rf build
