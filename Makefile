# Home Invader 64: the cart, and Alex's Vines from the source media to it.
#
# The Vines go to the cart in three steps (NOTES, "The restructure"). What's
# committed is a source; every step's build/ is derived, never committed, and
# safe to delete. A step reads what came before it from that step's build/;
# only this Makefile knows the order.
#
#   media/       the sources: test/vines (committed), full/ (yours, ignored)
#   mastering/   step 1: media → masters          (mastering/build/)
#   cards/       step 2: masters → the SD cards   (cards/build/)
#   software/    step 3: the N64 program          (software/player/build/)
#   art/         the drawn things: the title screen (art/build/)
#
#   make masters             the masters (mastering: uv run master build)
#   make card-test           the test card (its fixture, copied); card-dev, card-full
#   make card-full-feed      the full card's feed again from the ratings (after make masters),
#                            and its images: no encoding
#   make <anything else>     the player's: build, verify, emulate, ares-test, ...
#                            (the test card made first, since the ROMs read it)
#
# The player's targets are listed in software/player/Makefile, the cards' in
# cards/Makefile, mastering's in mastering/README.md.
#
# The bench (the gateware, the bring-up program, the console's power):
#
#   make send-gateware       the bitstream to the FPGA (gateware/)
#   make program-gateware    the bitstream to the config flash
#   make program-software    the bring-up program to the config flash (software/bringup/)
#   make program-testrom     a test ROM (TESTROM, roms/sm64.z64 by default) to the flash
#   make n64-up, n64-down    the console on (after the bitstream) or off, by the iBoot

.DEFAULT_GOAL := build

# The bench's hardware: the JTAG adapter, the flash's layout, the iBoot.
include bench.env
ECPPROG_DEVICE = -d $(JTAG_DEVICE) -I $(JTAG_INTERFACE)
POWER = scripts/set_power_state.sh --silent --host $(IBOOT_HOST)

TESTROM ?= roms/sm64.z64

# --- The new names (NOTES, "the top level's names, decided") ---------------
#
# Beside the old ones below until they've run on the bench; then the old go.
# What's done to the cart is a verb; what happens inside a project is
# prefixed by its name. `make help` lists them.

BITSTREAM = gateware/build/top.bit
PLAYER_ROM = software/player/build/hicart.z64
BRINGUP_ROM = software/bringup/hicart.z64
IBOOT = scripts/set_power_state.sh --host $(IBOOT_HOST)

.PHONY: help
help:
	@echo "To the cart (the bench's hardware is in bench.env):"
	@echo "  make send               the bitstream to the FPGA (built first if needed)"
	@echo "  make flash-player       the player's ROM to flash at $(ROM_OFFSET) (built first if needed)"
	@echo "  make flash-bringup      the bring-up's ROM, the same way"
	@echo "  make flash-testrom      a test ROM (TESTROM=$(TESTROM))"
	@echo "  make flash-gateware     the bitstream to flash at 0, for the cart to start alone"
	@echo "  make power-on, power-off, power-cycle"
	@echo "                          the console, through the iBoot"
	@echo "  make run-player         flash the player, send the bitstream, power-cycle;"
	@echo "                          run-bringup, run-testrom the same"
	@echo ""
	@echo "Inside the projects:"
	@echo "  make firmware           the soft cores' firmware (firmware/cic, firmware/mcu)"
	@echo "  make gateware           the bitstream"
	@echo "  make gateware-test      the gateware's tests (seconds)"
	@echo "  make gateware-test-full ...with the CIC test too (minutes)"
	@echo "  make bringup            the bring-up's ROM"
	@echo "  make player             the player's ROM"
	@echo "  make player-<target>    any of the player's own targets: player-verify,"
	@echo "                          player-emulate, player-emulate-full, ..."
	@echo ""
	@echo "The Vines: make masters, card-test, card-dev, card-full, art (see the top of this file)."

# Inside the projects.

.PHONY: firmware gateware gateware-test gateware-test-full bringup player
firmware:
	$(MAKE) -C firmware/cic
	$(MAKE) -C firmware/mcu
gateware:
	$(MAKE) -C gateware build
gateware-test:
	$(MAKE) -C gateware test
gateware-test-full:
	HICART_TEST_CIC=1 $(MAKE) -C gateware test
bringup:
	$(MAKE) -C software/bringup build
# The player's, after the test card and the title screen it reads.
player:
	$(MAKE) -C cards card-test
	$(MAKE) art
	$(MAKE) -C software/player build
player-%: FORCE
	$(MAKE) -C cards card-test
	$(MAKE) art
	$(MAKE) -C software/player $*

# To the cart. Writing the flash leaves the FPGA blank (NOTES, "step
# zero"), so a run sends the bitstream after the flash, then cycles the
# console.

.PHONY: send flash-gateware flash-player flash-bringup flash-testrom
send: gateware
	ecpprog $(ECPPROG_DEVICE) -S $(BITSTREAM)
flash-gateware: gateware
	ecpprog $(ECPPROG_DEVICE) $(BITSTREAM)
flash-player: player
	ecpprog $(ECPPROG_DEVICE) -o $(ROM_OFFSET) $(PLAYER_ROM)
flash-bringup: bringup
	ecpprog $(ECPPROG_DEVICE) -o $(ROM_OFFSET) $(BRINGUP_ROM)
flash-testrom: $(TESTROM)
	ecpprog $(ECPPROG_DEVICE) -o $(ROM_OFFSET) $(TESTROM)

.PHONY: power-on power-off power-cycle
power-on:
	$(IBOOT) --state 1
power-off:
	$(IBOOT) --state 0
power-cycle:
	$(IBOOT) --state 0
	$(IBOOT) --state 1

.PHONY: run-player run-bringup run-testrom
run-player run-bringup run-testrom: run-%:
	$(MAKE) flash-$*
	$(MAKE) send
	$(MAKE) power-cycle

# --- The old names ---------------------------------------------------------

.PHONY: send-gateware
send-gateware:
	$(MAKE) -C gateware send

.PHONY: program-gateware
program-gateware:
	$(MAKE) -C gateware program

.PHONY: program-software
program-software:
	$(MAKE) -C software/bringup program

.PHONY: program-testrom
program-testrom: $(TESTROM)
	ecpprog $(ECPPROG_DEVICE) -o $(ROM_OFFSET) $(TESTROM)

.PHONY: n64-up
n64-up: send-gateware
	$(POWER) --state 0
	$(POWER) --state 1

.PHONY: n64-down
n64-down:
	$(POWER) --state 0

.PHONY: masters
masters:
	cd mastering && uv run master build

# The title screen, drawn (art/title/title.py), again when what draws it
# changes. The player reads it from art/build/.
.PHONY: art
art: art/build/.title
ART_SOURCES = art/title/title.py art/fonts/Bungee-Regular.ttf art/pyproject.toml
art/build/.title: $(ART_SOURCES)
	cd art && uv run title/title.py
	touch $@
$(ART_SOURCES): ;       # sources: never made, so the catch-all below leaves them be

CARDS_TARGETS = card-test card-dev card-full card-test-encode card-test-feed card-dev-feed card-full-feed media-image
.PHONY: $(CARDS_TARGETS)
$(CARDS_TARGETS):
	$(MAKE) -C cards $@

# Everything else is the player's, after the test card and the title screen.
# (FORCE: a name that's also a folder here, like build, still runs. The
# test ROM is a source too: never made, so the catch-all leaves it be.)
Makefile bench.env: ;
$(TESTROM): ;
%: FORCE
	$(MAKE) -C cards card-test
	$(MAKE) art
	$(MAKE) -C software/player $@
.PHONY: FORCE
FORCE: ;
