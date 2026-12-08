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
