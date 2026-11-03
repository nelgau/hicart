V = 0

LIBDRAGON_CLI_VER = 12.2.1
LIBDRAGON_MAKEFILE = Makefile.libdragon

ARES ?= ares
# On macOS, the ares app that `make emulate` opens (open -a), by its name in
# Applications or its path.
ARES_APP ?= ares
ECPPROG ?= ecpprog
HOST_CC ?= cc
NPX ?= npx

LIBDRAGON_CLI = $(NPX) --yes libdragon@$(LIBDRAGON_CLI_VER)
# The toolchain runs in the libdragon CLI's container, or, where it's
# installed locally (N64_INST set), directly.
ifeq ($(N64_INST),)
LIBDRAGON_MAKE = $(LIBDRAGON_CLI) make -f $(LIBDRAGON_MAKEFILE)
else
LIBDRAGON_MAKE = $(MAKE) --no-print-directory -f $(LIBDRAGON_MAKEFILE)
endif

BITSTREAM = fpga/top.bit
# The ROMs, all in build/ (Makefile.libdragon lists what each one is);
# build/hicart.z64 is the one for the cart.
OUT_Z64 = build/hicart.z64
OUT_FAKE_Z64 = build/hicart-fake.z64
OUT_DEV_Z64 = build/hicart-dev.z64
OUT_FULL_Z64 = build/hicart-full.z64
OUT_PLAYBACK_Z64 = build/hicart-playback.z64
OUT_STREAM_TEST_Z64 = build/hicart-stream-test.z64
OUT_TWO_DEC_Z64 = build/hicart-two-decoders.z64
OUT_SYNC_TEST_Z64 = build/hicart-sync-test.z64
OUT_REOPEN_Z64 = build/hicart-reopen.z64
OUT_FLIP_Z64 = build/hicart-flip.z64
OUT_FRONT_DOOR_Z64 = build/hicart-front-door.z64

.DEFAULT_GOAL := build

# --- What the ROMs read that the toolchain doesn't make ----------------------
#
# The test card, from cards/ (its fixture, copied), and the tests' own card
# images, made from it in the tools container (Dockerfile.tools: mkfs.fat
# and mtools, kept out of the toolchain's image; NOTES, "The restructure").
# Every target that runs the toolchain makes these first; each is made
# again only when what it's made from changes.
DOCKER ?= docker
TOOLS_IMAGE = hi-player-tools
TOOLS = $(DOCKER) run --rm --platform linux/amd64 --user "$$(id -u):$$(id -g)" \
	-v "$(CURDIR)":/work -w /work $(TOOLS_IMAGE)

build/.tools-image: Dockerfile.tools
	mkdir -p build
	$(DOCKER) build --platform linux/amd64 -t $(TOOLS_IMAGE) - < Dockerfile.tools
	touch $@

cards/build/test.img: cards/fixtures/test.img cards/fixtures/test.manifest $(wildcard cards/fixtures/test/*)
	cards/scripts/fixture.sh
build/stream-test.img: cards/build/test.img scripts/make-stream-test-image.sh | build/.tools-image
	$(TOOLS) scripts/make-stream-test-image.sh cards/build/test.img $@
build/two-decoders.img: cards/build/test.img scripts/make-two-decoders-image.sh | build/.tools-image
	$(TOOLS) scripts/make-two-decoders-image.sh cards/build/test.img $@

.PHONY: test-inputs
test-inputs: cards/build/test.img build/stream-test.img build/two-decoders.img

.PHONY: clean
clean:
	$(LIBDRAGON_MAKE) clean

# The product, for the cart.
.PHONY: build
build:
	$(LIBDRAGON_MAKE) all

# Every ROM.
.PHONY: build-roms
build-roms: test-inputs
	$(LIBDRAGON_MAKE) roms

# The product for ares: it streams from a simulated SD card
# (src/sd/sd_fake.c, cards/build/test.img) through the real FatFs + SD card driver,
# since ares has no cart MCU. `emulate` opens it in ares, to play with.
.PHONY: build-fake
build-fake: cards/build/test.img
	$(LIBDRAGON_MAKE) fake

# On macOS ares is opened as an app (open -a), so it gets the menu bar and
# the keyboard: run as a bare binary from a terminal it can come up without
# either. -n opens a new ares even if one is running (an open ares would
# take no ROM), and --stdout and --stderr send its output (the ROM's debug
# output among it) back to this terminal. -W is meant to wait until it
# quits, but with ares it can't: open says "Unable to block on application"
# and returns while ares runs on, so the prompt comes back in the middle of
# the log (Nelson, 10-24: even plain `open -W -a ares` does it). Elsewhere
# (Linux), the binary runs directly, as the tests run it.
#
# ares keeps every --setting it's given in its settings file, so a setting a
# run leaves out is whatever the last run left there: a PAL test run once
# left later "NTSC" runs booting as PAL. So every emulate run passes each
# setting it depends on, as scripts/ares-test.sh does: a stock console, 4 MB
# with no Expansion Pak (what the player must fit in); NTSC, or PAL with
# ARES_REGION=PAL (Alex's console); paced in real time by its audio (the
# tests run unpaced); and homebrew mode, so the log can always go out
# through ares's emulator extensions (emulate-full needs it, below). The
# settings file also holds the controller's mapping, so it's never cleared.
ARES_REGION ?= NTSC
ARES_SETTINGS = --setting Nintendo64/ExpansionPak=false --setting Boot/Prefer=$(ARES_REGION) \
	--setting Audio/Blocking=true --setting General/HomebrewMode=true

.PHONY: emulate
emulate: build-fake
	$(call ares_open,$(OUT_FAKE_Z64))

# The product on the dev card: the test card's Vines and the egg (DESIGN,
# "The feed: a list on the card"). Make the card first: `make card-dev`.
.PHONY: emulate-dev
emulate-dev:
	@test -f cards/build/dev.img || { echo "no cards/build/dev.img: make card-dev first" >&2; exit 1; }
	$(LIBDRAGON_MAKE) dev
	$(call ares_open,$(OUT_DEV_Z64))

# The product on the full card: all of Alex's Vines and the egg. Make the
# card first: `make card-full`. With the full card on it, the ROM is over
# 64 MB, and ares then turns off ISViewer, the window in the ROM's address
# space the log goes out through ("ROM is too big so ISViewer is
# disabled"): the ROM plays, and the terminal shows nothing. In homebrew
# mode (ARES_SETTINGS) the log goes out through ares's emulator extensions
# instead (libdragon's debug_init_emulog takes either). Tried with a 137 MB
# card, 10-24 (NOTES).
.PHONY: emulate-full
emulate-full:
	@test -f cards/build/full.img || { echo "no cards/build/full.img: make card-full first" >&2; exit 1; }
	$(LIBDRAGON_MAKE) full
	$(call ares_open,$(OUT_FULL_Z64))

ifeq ($(shell uname -s),Darwin)
ares_open = open -n -W -a "$(ARES_APP)" --stdout "$$(tty)" --stderr "$$(tty)" --args $(ARES_SETTINGS) "$(abspath $(1))"
else
ares_open = $(ARES) $(ARES_SETTINGS) $(1)
endif

# The playback test (tests/playback.c), on the simulated card: plays the clip
# HI_PASSES times (default 10), then prints the logs' summaries. ares-test
# runs it in ares until it prints DONE and shows the frame-log summary.
# ARES_REGION=PAL for a 50 Hz console (see scripts/ares-test.sh).
.PHONY: build-playback
build-playback: cards/build/test.img
	$(LIBDRAGON_MAKE) playback

.PHONY: ares-test
ares-test: build-playback
	ARES="$(ARES)" scripts/ares-test.sh $(OUT_PLAYBACK_Z64)

# Stream test (fake SD): reads the media through streams and compares every
# byte with FatFs. Prints STREAM lines, then STREAM TEST PASSED/FAILED.
.PHONY: build-stream-test
build-stream-test: build/stream-test.img
	$(LIBDRAGON_MAKE) stream-test

.PHONY: ares-test-stream
ares-test-stream: build-stream-test
	ARES="$(ARES)" scripts/ares-test.sh $(OUT_STREAM_TEST_Z64)

# Two decoders (fake SD): two video decoders taking turns, every picture
# checked against the clip decoded alone; memory and time per picture.
# Prints TD lines, then TWO DECODERS PASSED/FAILED.
.PHONY: build-two-decoders
build-two-decoders: build/two-decoders.img
	$(LIBDRAGON_MAKE) two-decoders

.PHONY: ares-test-two-decoders
ares-test-two-decoders: build-two-decoders
	ARES="$(ARES)" scripts/ares-test.sh $(OUT_TWO_DEC_Z64)

# Reopen test (fake SD): a deck takes another clip at once while the RDP
# still holds a frame of the one before; the held picture stays intact, the
# next clip plays as it does alone, and the heap comes back the same. Prints
# REOPEN lines, then REOPEN TEST PASSED/FAILED.
.PHONY: build-reopen
build-reopen: cards/build/test.img
	$(LIBDRAGON_MAKE) reopen

.PHONY: ares-test-reopen
ares-test-reopen: build-reopen
	ARES="$(ARES)" scripts/ares-test.sh $(OUT_REOPEN_Z64)

# Flip test (fake SD): the crash cut, flipped by a script: both ways, round
# the feed's ends, a burst of presses; each press's frame 0 next, and the
# heap the same across flips. Prints FLIP lines, then FLIP TEST
# PASSED/FAILED.
.PHONY: build-flip
build-flip: cards/build/test.img
	$(LIBDRAGON_MAKE) flip

.PHONY: ares-test-flip
ares-test-flip: build-flip
	ARES="$(ARES)" scripts/ares-test.sh $(OUT_FLIP_Z64)

# Front door test (fake SD): the screens in main's order, pressed through by
# a script: the logo, then the title and the Vines five times, START in and
# B out; every screen returning at its press, and the heap the same every
# time the title comes up from the third time on. Prints FRONT DOOR lines,
# then FRONT DOOR TEST PASSED/FAILED.
.PHONY: build-front-door
build-front-door: cards/build/test.img
	$(LIBDRAGON_MAKE) front-door

.PHONY: ares-test-front-door
ares-test-front-door: build-front-door
	ARES="$(ARES)" scripts/ares-test.sh $(OUT_FRONT_DOOR_Z64)

# Sync test: the Vine's sync, which picks the frame on screen
# (src/core/vine_sync.c), through made-up timings (tests/sync_test.c). Prints SYNC
# lines, then SYNC TEST PASSED/FAILED. sync-test-host runs it on this
# machine in milliseconds (plain C, no libdragon); the others on the
# console's own C library, in ares.
.PHONY: sync-test-host
sync-test-host:
	mkdir -p build/host
	$(HOST_CC) -std=gnu11 -O2 -Wall -Isrc -I. -o build/host/sync-test \
		src/core/vine_sync.c tests/sync_test.c tests/sync_test_host.c -lm
	build/host/sync-test

# I/O test: the I/O layer (src/io/io.c) on this machine, against a fake card
# whose reads and copies finish when the test says so (tests/io_test_host.c).
# tests/host/ stands in for the one piece of libdragon it uses (assertf).
# Prints IO TEST PASSED/FAILED.
.PHONY: io-test-host
io-test-host:
	mkdir -p build/host
	$(HOST_CC) -std=gnu11 -O2 -Wall -Werror -Itests/host -Isrc -I. -o build/host/io-test \
		src/io/io.c tests/io_test_host.c
	build/host/io-test

# The walker's card images (scripts/make-fat32-test-images.py: mkfs.fat and
# mtools, as the card's own images are made), for the FAT32 and card_file
# tests; made again when the script changes. FatFs, the oracle in both, is
# libdragon's copy, built for this machine with warnings off: it's not our
# code.
FATFS_DIR = libdragon/src/fatfs
FAT32_IMAGES = build/fat32-images/.made

$(FAT32_IMAGES): scripts/make-fat32-test-images.py | build/.tools-image
	rm -rf build/fat32-images
	$(TOOLS) scripts/make-fat32-test-images.py build/fat32-images
	touch $@

build/host/%.o: $(FATFS_DIR)/%.c
	mkdir -p build/host
	$(HOST_CC) -std=gnu11 -O2 -w -I$(FATFS_DIR) -c -o $@ $<

HOST_FATFS = build/host/ff.o build/host/ffunicode.o

# FAT32 test: the walker (src/fat/fat32.c) on this machine, against FatFs as
# the oracle (tests/fat32_test_host.c), on FAT32 images made to vary where a
# walker could go wrong. Prints FAT32 TEST PASSED/FAILED.
.PHONY: fat32-test-host
fat32-test-host: $(FAT32_IMAGES) $(HOST_FATFS)
	$(HOST_CC) -std=gnu11 -O2 -Wall -Wextra -Werror -Itests/host -Isrc -I$(FATFS_DIR) \
		-o build/host/fat32-test src/fat/fat32.c tests/fat32_test_host.c $(HOST_FATFS)
	build/host/fat32-test build/fat32-images/*.img

# Card file test: the card's files (src/io/card_file.c), each operation's
# life, through the I/O layer and the walker, against a fake card serving
# one of the walker's images, with FatFs saying what the bytes are
# (tests/card_file_test_host.c). Prints CARD FILE TEST PASSED/FAILED.
.PHONY: card-file-test-host
card-file-test-host: $(FAT32_IMAGES) $(HOST_FATFS)
	$(HOST_CC) -std=gnu11 -O2 -Wall -Wextra -Werror -Itests/host -Isrc -I. -I$(FATFS_DIR) \
		-o build/host/card-file-test src/io/card_file.c src/io/io.c src/fat/fat32.c \
		tests/card_file_test_host.c $(HOST_FATFS)
	build/host/card-file-test build/fat32-images

.PHONY: build-sync-test
build-sync-test:
	$(LIBDRAGON_MAKE) sync-test

.PHONY: ares-test-sync
ares-test-sync: build-sync-test
	ARES="$(ARES)" scripts/ares-test.sh $(OUT_SYNC_TEST_Z64)

# The checks, in tiers by what a change can break (scripts/verify.sh says
# what each covers and when to use it). Each prints one screen and exits 1 on
# a failure.
#   make verify               tier 0, seconds: every ROM builds, host tests
#   make verify BASE=<ref>    ...and every ROM's code is the same bytes as BASE's
#   make verify-smoke         tier 1, about a minute: the playback test (2
#                             passes, NTSC and PAL) and the sync test in ares
#   make verify-full          tier 2, a few minutes: everything in ares
#   make verify-baseline TIER=smoke|full
#                             record tests/baselines/ (after an approved change
#                             of behavior)
VERIFY = LIBDRAGON_MAKE="$(LIBDRAGON_MAKE)" ARES="$(ARES)" HOST_CC="$(HOST_CC)" \
	BASE="$(BASE)" scripts/verify.sh

.PHONY: verify verify-smoke verify-full verify-baseline
verify: test-inputs
	$(VERIFY) build
verify-smoke: test-inputs
	$(VERIFY) smoke
verify-full: test-inputs
	$(VERIFY) full
verify-baseline: test-inputs
	$(VERIFY) baseline $(TIER)

.PHONY: program
program: build
	$(ECPPROG) -d s:0x0403:0x6010:FT5YLSVU -I B -o 8M $(OUT_Z64)

.PHONY: run
run: program
	$(ECPPROG) -d s:0x0403:0x6010:FT5YLSVU -I B -S $(BITSTREAM)
	curl -sS "http://${IBOOT_N64}/?s=0" > /dev/null
	curl -sS "http://${IBOOT_N64}/?s=1" > /dev/null

# The cards (DESIGN, "The feed: a list on the card"): each made from its
# named sources, played by a command with its name in it. Nothing switches
# on its own; a card whose sources aren't there isn't made.
#
#   card       made from                            played by            in git
#   test       media/test/vines                     make emulate, checks  yes
#   dev        media/test/vines, media/full/egg     make emulate-dev      no
#   full       media/full/vines, media/full/egg     make emulate-full,    no
#                                                   and the SD card
#
# A card is made in cards/build/: cards/build/<name>/, <name>.img and
# <name>.manifest (never committed; NOTES, "The restructure"). The dev and
# full cards are encoded (`make card-dev`, `make card-full`); the test card
# is its fixture, committed in cards/fixtures/, copied (`make card-test`).
# To change the fixture (the test Vines or their encoding changed): `make
# card-test-encode`, look, then cards/scripts/fixture.sh freeze, and commit.
# Media encoding runs in its own image (cards/Dockerfile.media), not the
# libdragon toolchain image.
MEDIA_IMAGE = hi-player-media

.PHONY: media-image
media-image:
	$(DOCKER) build --platform linux/amd64 -t $(MEDIA_IMAGE) - < cards/Dockerfile.media

.PHONY: card-test
card-test:
	cards/scripts/fixture.sh

.PHONY: card-test-encode card-dev card-full
card-dev card-full: card-%: media-image
	$(DOCKER) run --rm --platform linux/amd64 --user "$$(id -u):$$(id -g)" \
		-v "$(CURDIR)":/work -w /work $(MEDIA_IMAGE) cards/scripts/encode-media.sh $*
card-test-encode: media-image
	$(DOCKER) run --rm --platform linux/amd64 --user "$$(id -u):$$(id -g)" \
		-v "$(CURDIR)":/work -w /work $(MEDIA_IMAGE) cards/scripts/encode-media.sh test

.PHONY: libdragon-install
libdragon-install:
	$(LIBDRAGON_CLI) install

.PHONY: libdragon-start
libdragon-start:
	$(LIBDRAGON_CLI) start

.PHONY: libdragon-stop
libdragon-stop:
	$(LIBDRAGON_CLI) stop

ifneq ($(V),1)
.SILENT:
endif
