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
#   art/         the drawn things: the title's 3D scenes (art/scenes/), their
#                lettering's font, and the title's layout (art/composition/)
#
#   make help                everything below, and the cart's commands; also what a
#                            bare `make` does
#   make masters             the masters (mastering: uv run master build)
#   make card-test           the test card (its fixture, copied); card-dev, card-full
#   make card-full-feed      the full card's feed again from the ratings (after make masters),
#                            and its images: no encoding
#   make player              the player's ROM; make player-<target> runs any of the
#                            player's own targets (player-verify, player-emulate, ...),
#                            the test card made first, since the ROMs read it
#
# The player's targets are listed in software/player/Makefile, the cards' in
# cards/Makefile, mastering's in mastering/README.md.
#
# The bench (the cart, the console's power) is the rest: `make help`. Only
# this Makefile touches the hardware; the projects below it make files
# (NOTES, "the top level's names, decided").

.DEFAULT_GOAL := help

# The bench's hardware: which board is on it, the JTAG adapter, the
# flash's layout, the iBoot, the YKUSH. There are two benches, a file
# each, named for their consoles' boards: bench-09.env, the dev board's
# in the -09 (the default), and bench-03.env, the gift board's in the
# harness console, an -03 (NOTES, "two benches"). The command line
# chooses (make power-cycle BENCH=bench-03.env); the environment
# doesn't, as within the files.
BENCH = bench-09.env
include $(BENCH)

# The board the gateware is built for, from the bench's file; the command line
# wins (make run-player BOARD=dev_b). Every target that builds or sends
# the gateware follows it.
export BOARD

# The region the CIC starts in, for a test: make send REGION=ntsc or pal.
# Left out, the cart starts in the region it saved, as Alex's will. Only
# for what's gone at power-off (send, cold-boot, run-*): flash-gateware
# refuses it, so a forced region never reaches a cart that boots alone.
export REGION
ECPPROG_DEVICE = -d $(JTAG_DEVICE) -I $(JTAG_INTERFACE)

TESTROM ?= roms/sm64.z64

# --- The names (NOTES, "the top level's names, decided") -------------------
#
# What's done to the cart is a verb; what happens inside a project is
# prefixed by its name. `make help` lists them.

BITSTREAM = gateware/build/$(BOARD)/top.bit
PLAYER_ROM = software/player/build/hicart.z64
BRINGUP_ROM = software/bringup/hicart.z64
BARS_ROM = software/bars/bars.z64
IBOOT = scripts/set_power_state.sh --host $(IBOOT_HOST)
YKUSH = ykushcmd ykushxs -s $(YKUSH_SERIAL)

# What a bench doesn't have, a target that needs it says so and stops:
# $(call needs,IBOOT_HOST,the console's power). bench-03.env has no YKUSH
# and no log port.
needs = @test -n "$($(1))" || { echo "$(BENCH) has no $(1), for $(2)."; exit 2; }

.PHONY: help
help:
	@echo "To the cart (the bench's hardware is in bench-09.env, the -09's with the"
	@echo "dev board; BENCH=bench-03.env for the harness console's, the gift board's):"
	@echo "  make send               the bitstream to the FPGA (built first if needed);"
	@echo "                          REGION=ntsc or pal to start the CIC in that region"
	@echo "  make send-file FILE=X   a bitstream file as it is, nothing built first (an"
	@echo "                          experiment's); make send puts the cart's back"
	@echo "  make flash-player       the player's ROM to flash at $(ROM_OFFSET) (built first if needed)"
	@echo "                          (it boots with Nintendo's IPL3, from roms/sm64.z64; IPL3=libdragon not to)"
	@echo "  make flash-bringup      the bring-up's ROM, the same way"
	@echo "  make flash-bars         the color bars' ROM, the same way"
	@echo "  make flash-testrom      a test ROM (TESTROM=$(TESTROM))"
	@echo "  make flash-gateware     the bitstream to flash at 0, for the cart to start alone"
	@echo "                          (each flash-* checks the flash first, and writes only"
	@echo "                          if it differs)"
	@echo "  make power-on, power-off, power-cycle"
	@echo "                          the console, through the iBoot"
	@echo "  make board-power-on, board-power-off"
	@echo "                          the board's USB power, through the YKUSH (the board"
	@echo "                          stays on while the console is: see cold-boot)"
	@echo "  make cold-boot          everything off, then back: console off, board off and"
	@echo "                          on, the bitstream sent, console on. For a board JTAG"
	@echo "                          can't reach; power-cycle is enough for the rest"
	@echo "  make run-player         flash the player, send the bitstream, power-cycle;"
	@echo "                          run-bringup, run-bars, run-testrom the same"
	@echo "  make log                the console's log, as it arrives (scripts/log.py);"
	@echo "                          LOG_ARGS=\"--save FILE --until TEXT --seconds N\""
	@echo ""
	@echo "Inside the projects:"
	@echo "  make firmware           the soft cores' firmware (firmware/cic, firmware/mcu)"
	@echo "  make gateware           the bitstream, for the bench's BOARD"
	@echo "                          (BOARD=dev_a, dev_b or gift_a to choose)"
	@echo "  make gateware-test      the gateware's tests (seconds)"
	@echo "  make gateware-test-full ...with the CIC test too (minutes)"
	@echo "  make bringup            the bring-up's ROM"
	@echo "  make bars               the color bars' ROM (software/bars), for measuring"
	@echo "                          the picture"
	@echo "  make ramtest            the RAM test's ROM (software/ramtest): to the cart with"
	@echo "                          make run-testrom TESTROM=software/ramtest/ramtest.z64"
	@echo "  make title              the title alone (SCENE=house/003b); title-emulate,"
	@echo "                          title-shots (AT=2,5: pictures, where there's no screen)"
	@echo "  make player             the player's ROM"
	@echo "  make player-<target>    any of the player's own targets: player-verify,"
	@echo "                          player-emulate, player-emulate-full, ..."
	@echo ""
	@echo "The Vines: make masters, card-test, card-dev, card-full (see the top of this file)."

# Inside the projects.

.PHONY: firmware gateware gateware-test gateware-test-full bringup ramtest bars player title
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
ramtest:
	$(MAKE) -C software/ramtest build
bars:
	$(MAKE) -C software/bars build
# The title alone, the player's (software/player/Makefile, "The title
# alone"): SCENE=house/003b, SCENES="...", CFLAGS_EXTRA as there.
title:
	$(MAKE) -C software/player title
# Named one by one: a pattern (title-%) would also claim a ROM called
# title-something, as make flash-testrom's TESTROM.
TITLE_GOALS = clean emulate shots
$(TITLE_GOALS:%=title-%): title-%: FORCE
	$(MAKE) -C software/player title-$*
# The player's, after the test card it reads. (The title's scenes and
# lettering the player's Makefile makes itself.)
player:
	$(MAKE) -C cards card-test
	$(MAKE) -C software/player build
player-%: FORCE
	$(MAKE) -C cards card-test
	$(MAKE) -C software/player $*

# To the cart. Writing the flash leaves the FPGA blank (NOTES, "step
# zero"), so a run sends the bitstream after the flash, then cycles the
# console.

#
# A flash is written only if the flash doesn't already hold those bytes:
# it's checked first (scripts/flash-if-changed.sh: about 10 s for a full
# ROM, against 6 minutes to write one).

FLASH = scripts/flash-if-changed.sh

.PHONY: send flash-gateware flash-player flash-bringup flash-bars flash-testrom no-forced-region
send: gateware
	ecpprog $(ECPPROG_DEVICE) -S $(BITSTREAM)
# A bitstream file as it is, to the FPGA's RAM: an experiment's, say.
# Nothing is built first; `make send` puts the
# cart's own back. Not BITSTREAM=, which make hands down to the gateware's
# build too, where it names nothing, so the cart's is rebuilt for nothing.
.PHONY: send-file
send-file:
	@test -n "$(FILE)" || { echo "make send-file FILE=path/to/some.bit"; exit 2; }
	ecpprog $(ECPPROG_DEVICE) -S $(FILE)
flash-gateware: no-forced-region gateware
	$(FLASH) $(BITSTREAM) ecpprog $(ECPPROG_DEVICE)
flash-player: player
	$(FLASH) $(PLAYER_ROM) ecpprog $(ECPPROG_DEVICE) -o $(ROM_OFFSET)
flash-bringup: bringup
	$(FLASH) $(BRINGUP_ROM) ecpprog $(ECPPROG_DEVICE) -o $(ROM_OFFSET)
flash-bars: bars
	$(FLASH) $(BARS_ROM) ecpprog $(ECPPROG_DEVICE) -o $(ROM_OFFSET)
flash-testrom: $(TESTROM)
	$(FLASH) $(TESTROM) ecpprog $(ECPPROG_DEVICE) -o $(ROM_OFFSET)

# Before anything's built: a forced region stays off flash.
no-forced-region:
	@if [ -n "$(REGION)" ]; then \
		echo "REGION=$(REGION) is for send: flash is for a cart that boots alone, in the region it saved."; \
		exit 1; \
	fi

.PHONY: power-on power-off power-cycle
power-on:
	$(call needs,IBOOT_HOST,the console's power)
	$(IBOOT) --state 1
power-off:
	$(call needs,IBOOT_HOST,the console's power)
	$(IBOOT) --state 0
power-cycle:
	$(call needs,IBOOT_HOST,the console's power)
	$(IBOOT) --state 0
	$(IBOOT) --state 1

# The board's own power (the bench's YKUSH_SERIAL). The board runs from the
# console's 3.3 V when the console is on, so the board is really off only
# with both off: cold-boot does it in that order. Coming back, the FPGA
# loads whatever bitstream the flash holds; cold-boot sends the build's,
# so what runs never depends on what was left there.
BOARD_OFF_SECONDS = 2

.PHONY: board-power-on board-power-off cold-boot
board-power-on:
	$(call needs,YKUSH_SERIAL,the board's USB power)
	$(YKUSH) -u
	scripts/wait_for_usb.sh $(BOARD_SERIAL)
board-power-off:
	$(call needs,YKUSH_SERIAL,the board's USB power)
	$(YKUSH) -d
# A bench without a YKUSH has a board with no USB power (the gift board):
# the console's off is the board's off, and coming back the FPGA loads the
# flash's bitstream (make flash-gateware puts the build's there).
ifneq ($(YKUSH_SERIAL),)
cold-boot: gateware
	$(call needs,IBOOT_HOST,the console's power)
	$(IBOOT) --state 0
	$(YKUSH) -d
	sleep $(BOARD_OFF_SECONDS)
	$(YKUSH) -u
	scripts/wait_for_usb.sh $(BOARD_SERIAL)
	ecpprog $(ECPPROG_DEVICE) -S $(BITSTREAM)
	$(IBOOT) --state 1
else
cold-boot:
	$(call needs,IBOOT_HOST,the console's power)
	$(IBOOT) --state 0
	sleep $(BOARD_OFF_SECONDS)
	$(IBOOT) --state 1
endif

.PHONY: log
log:
	$(call needs,BOARD_SERIAL,the log)
	uv run --project gateware --locked python scripts/log.py --serial $(BOARD_SERIAL) --baud $(BOARD_BAUD) $(LOG_ARGS)

.PHONY: run-player run-bringup run-bars run-testrom
run-player run-bringup run-bars run-testrom: run-%:
	$(MAKE) flash-$*
	$(MAKE) send
	$(MAKE) power-cycle

.PHONY: masters
masters:
	cd mastering && uv run master build

CARDS_TARGETS = card-test card-dev card-full card-test-encode card-test-feed card-dev-feed card-full-feed media-image
.PHONY: $(CARDS_TARGETS)
$(CARDS_TARGETS):
	$(MAKE) -C cards $@

# FORCE: player-<target> runs even if a file of that name is here.
.PHONY: FORCE
FORCE: ;
