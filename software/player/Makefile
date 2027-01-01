V = 0

LIBDRAGON_CLI_VER = 12.2.1
LIBDRAGON_MAKEFILE = Makefile.libdragon

ARES ?= ares
# On macOS, the ares app that `make emulate` opens (open -a), by its name in
# Applications or its path.
ARES_APP ?= ares
HOST_CC ?= cc
NPX ?= npx

LIBDRAGON_CLI = $(NPX) --yes libdragon@$(LIBDRAGON_CLI_VER)
# The toolchain runs in the libdragon CLI's container, or, where it's
# installed locally (N64_INST set), directly.
# objcopy too, for verify's same-bytes check (in the container, it takes
# paths relative to where it's run).
ifeq ($(N64_INST),)
LIBDRAGON_MAKE = $(LIBDRAGON_CLI) make -f $(LIBDRAGON_MAKEFILE)
OBJCOPY = $(LIBDRAGON_CLI) exec mips64-elf-objcopy
else
LIBDRAGON_MAKE = $(MAKE) --no-print-directory -f $(LIBDRAGON_MAKEFILE)
OBJCOPY = $(N64_INST)/bin/mips64-elf-objcopy
endif

# The ROMs, all in build/ (Makefile.libdragon lists what each one is);
# build/hicart.z64 is the one for the cart.
OUT_Z64 = build/hicart.z64
OUT_FAKE_Z64 = build/hicart-fake.z64
OUT_DEV_Z64 = build/hicart-dev.z64
# The full card's ROM is one a region, as its image is (cards/scripts/card-images.sh).
FULL_REGION = $(if $(filter PAL,$(ARES_REGION)),pal,ntsc)
OUT_FULL_Z64 = build/hicart-full-$(FULL_REGION).z64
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
# The software is step 3 (NOTES, "The restructure"), and libdragon's
# container sees only software/ (where .libdragon/ is: this folder, the
# bring-up's and libdragon). So what the ROMs read from the cards step is
# put here first, into build/: the test card's image (a hard link to
# ../../cards/build/test.img: instant, no copy), and the dev and full cards'
# for emulate-dev and emulate-full. The cards are made by the cards step
# (the top Makefile makes the test card before anything here runs); this
# Makefile never makes them. The tests' own card images are made from the
# test card's, in the tools container (Dockerfile.tools: mkfs.fat and
# mtools, kept out of the toolchain's image). Each is made again only when
# what it's made from changes.
CARDS = ../../cards/build
DOCKER ?= docker
TOOLS_IMAGE = hi-player-tools
# Where the toolchain is local (N64_INST set: Claude's workspace, set up by
# scripts/workspace-setup.sh, with mtools and mkfs.fat), the tools are too,
# and run directly; otherwise in the tools container.
ifeq ($(N64_INST),)
TOOLS = $(DOCKER) run --rm --platform linux/amd64 --user "$$(id -u):$$(id -g)" \
	-v "$(CURDIR)":/work -w /work $(TOOLS_IMAGE)
TOOLS_READY = build/.tools-image
else
TOOLS =
TOOLS_READY =
endif

build/.tools-image: Dockerfile.tools
	mkdir -p build
	$(DOCKER) build --platform linux/amd64 -t $(TOOLS_IMAGE) - < Dockerfile.tools
	touch $@

build/test.img build/dev.img build/full-pal.img build/full-ntsc.img: build/%.img: $(CARDS)/%.img
	mkdir -p build
	ln -f $< $@ 2>/dev/null || cp $< $@
$(CARDS)/%.img:
	@echo "no cards/build/$*.img: make the card first (at the top: make card-$(firstword $(subst -, ,$*)))" >&2
	@$(if $(filter full-%,$*),echo "(a full card made before 11-03 has one image of both: make card-full-feed makes the region's)" >&2;) exit 1

build/stream-test.img: build/test.img scripts/make-stream-test-image.sh | $(TOOLS_READY)
	$(TOOLS) scripts/make-stream-test-image.sh build/test.img $@
build/two-decoders.img: build/test.img scripts/make-two-decoders-image.sh | $(TOOLS_READY)
	$(TOOLS) scripts/make-two-decoders-image.sh build/test.img $@

# The title (TITLE.md, "Step 6: into the player"): what it's built from,
# made here, outside the toolchain's container. Every ROM's filesystem
# carries the cart's scenes (Makefile.libdragon).
#
# The scenes, from art/scenes/ (REQUIREMENTS.md there has the rules): an
# attempt at a subject, as subject/number, its file scene.glb, turned into
# the file the title loads (TITLE.md, "Step 2: a scene is a file") in
# build/scenes/. Our choices for a scene, beside it (shot.json, if it has
# one: its framing), are part of its file: a change to them builds it again.
# Then the cart's scenes are checked for an order in which every change
# works, or the build stops, saying why (scripts/title/scene_order.py;
# TITLE.md, "Step 4c").
include scenes.mk
PYTHON ?= python3
SCENES_DIR = ../../art/scenes
CART_SCENE_FILES = $(CART_SCENES:%=build/scenes/%/scene.scene)
define scene_from_glb
build/scenes/$(1)/scene.scene: $(SCENES_DIR)/$(1)/scene.glb scripts/title/glb2scene.py $(wildcard $(SCENES_DIR)/$(1)/shot.json)
	@mkdir -p $$(dir $$@)
	$(PYTHON) scripts/title/glb2scene.py $$< $$@
endef

# The scenes the title alone carries (Makefile.libdragon, "The title alone";
# TITLE.md, "Step 3"). By default the cart's: what Alex gets is what's
# built, unless we say otherwise (Nelson). While working on one,
# SCENE=house/003b, so the cart flashes quickly; a few, shown in their
# order, SCENES="house/003b horse/002b". The title shows the first, and
# C-right steps on. Each choice its own ROM, named for it:
# build/hicart-title-alone-cart.z64, -house-003b, -house-003b-and-more.
SCENES ?= $(if $(SCENE),$(SCENE),cart)
TITLE_SCENE_LIST = $(if $(filter cart,$(SCENES)),$(CART_SCENES),$(SCENES))
TITLE_TAG = $(if $(filter cart,$(SCENES)),cart,$(subst /,-,$(firstword $(TITLE_SCENE_LIST)))$(if $(word 2,$(TITLE_SCENE_LIST)),-and-more))
TITLE_SCENE_FILES = $(TITLE_SCENE_LIST:%=build/scenes/%/scene.scene)
TITLE_ALONE_Z64 = build/hicart-title-alone-$(TITLE_TAG).z64

$(foreach s,$(sort $(CART_SCENES) $(TITLE_SCENE_LIST)),$(eval $(call scene_from_glb,$(s))))

# The title's lettering, drawn once (scripts/title/lettering.py, with
# Pillow) into assets/title/, which is committed; here only turned into C,
# needing no Pillow.
build/lettering.c: assets/title/title.png assets/title/press-start.png scripts/title/png2c.py scripts/title/glb2scene.py
	@mkdir -p $(dir $@)
	$(PYTHON) scripts/title/png2c.py $@ lettering_title=assets/title/title.png lettering_press_start=assets/title/press-start.png

.PHONY: title-inputs
title-inputs: $(CART_SCENE_FILES) build/lettering.c
	$(PYTHON) scripts/title/scene_order.py $(CART_SCENE_FILES)

# The title alone, with the scenes named (above): built, checked for an
# order, in ares (title-emulate), pictures of it running where there's no
# screen (title-shots, AT=2,5: in build/title-shots/, the VI's 640x480 on
# NTSC, as a TV gets the 320x240 frame). CFLAGS_EXTRA, the debugging
# switches, for the title's code (TITLE.md; "make title-clean" first when
# they change: they aren't tracked).
.PHONY: title title-emulate title-shots title-clean
title: build/lettering.c $(TITLE_SCENE_FILES)
	$(PYTHON) scripts/title/scene_order.py $(TITLE_SCENE_FILES)
	$(LIBDRAGON_MAKE) title TITLE_SCENE_LIST="$(TITLE_SCENE_LIST)" TITLE_TAG=$(TITLE_TAG) \
		$(if $(CFLAGS_EXTRA),TITLE_CFLAGS_EXTRA="$(CFLAGS_EXTRA)")
title-emulate: title
	$(call ares_open,$(TITLE_ALONE_Z64))
AT ?= 2,5
title-shots: title
	../scripts/ares-shot.sh $(TITLE_ALONE_Z64) build/title-shots --at $(AT) --size 640x480
title-clean:
	$(LIBDRAGON_MAKE) title-clean

.PHONY: test-inputs
test-inputs: build/test.img build/stream-test.img build/two-decoders.img title-inputs

.PHONY: clean
clean:
	$(LIBDRAGON_MAKE) clean

# The product, for the cart. It boots with Nintendo's IPL3 (NOTES, "the
# stage after Nintendo's IPL3"): IPL3=nintendo, the default, put in here,
# on the host, once it's built, from IPL3_SOURCE, a ROM of your own
# (software/ipl3/ipl3.py checks it's the right IPL3, and stops the build
# if there's none). IPL3=libdragon, asked for by name, boots with
# libdragon's own, as the tests do: for a workspace with no such ROM,
# never for the gift (NOTES, "the RI's current is the difference").
# HI_RI_AUTO=1, HI_PAL_AREA=1, HI_VI_DUMP=1, HI_BARS=1 and HI_GAMMA=1 (experiments, Makefile.libdragon) and IPL3 are handed
# down by name: the libdragon CLI's container doesn't see this make's
# variables otherwise.
IPL3 ?= nintendo
ifeq ($(filter $(IPL3),nintendo libdragon),)
$(error IPL3=$(IPL3): the cart's boot is nintendo (the default) or libdragon)
endif
IPL3_SOURCE ?= ../../roms/sm64.z64
.PHONY: build
build: title-inputs
	$(LIBDRAGON_MAKE) all $(if $(HI_RI_AUTO),HI_RI_AUTO=$(HI_RI_AUTO)) $(if $(HI_PAL_AREA),HI_PAL_AREA=$(HI_PAL_AREA)) $(if $(HI_VI_DUMP),HI_VI_DUMP=$(HI_VI_DUMP)) $(if $(HI_BARS),HI_BARS=$(HI_BARS)) $(if $(HI_GAMMA),HI_GAMMA=$(HI_GAMMA)) IPL3=$(IPL3)
ifeq ($(IPL3),nintendo)
	python3 ../ipl3/ipl3.py assemble $(IPL3_SOURCE) $(OUT_Z64)
endif

# Every ROM.
.PHONY: build-roms
build-roms: test-inputs
	$(LIBDRAGON_MAKE) roms

# The product for ares: it streams from a simulated SD card
# (src/sd/sd_fake.c, build/test.img) through the real FatFs + SD card driver,
# since ares has no cart MCU. `emulate` opens it in ares, to play with.
.PHONY: build-fake
build-fake: build/test.img title-inputs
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

# The product on the dev card: the test card's Vines and the egg (VINES,
# "The feed: a list on the card"). Make the card first: `make card-dev`.
.PHONY: emulate-dev
emulate-dev: build/dev.img title-inputs
	$(LIBDRAGON_MAKE) dev
	$(call ares_open,$(OUT_DEV_Z64))

# The product on the full card: all of Alex's Vines and the egg. Make the
# card first: `make card-full`. With the full card on it, the ROM is over
# 64 MB, and ares then turns off ISViewer, the window in the ROM's address
# space the log goes out through ("ROM is too big so ISViewer is
# disabled"): the ROM plays, and the terminal shows nothing. In homebrew
# mode (ARES_SETTINGS) the log goes out through ares's emulator extensions
# instead (libdragon's debug_init_emulog takes either). Tried with a 137 MB
# card, 10-24 (NOTES). Both regions are over a ROM's ~252 MB, so the card's
# image, and the ROM, are the region's: ARES_REGION=PAL for PAL's (11-03).
.PHONY: emulate-full
emulate-full: build/full-$(FULL_REGION).img title-inputs
	$(LIBDRAGON_MAKE) full FULL_REGION=$(FULL_REGION)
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
build-playback: build/test.img title-inputs
	$(LIBDRAGON_MAKE) playback

.PHONY: ares-test
ares-test: build-playback
	ARES="$(ARES)" scripts/ares-test.sh $(OUT_PLAYBACK_Z64)

# Stream test (fake SD): reads the media through streams and compares every
# byte with FatFs. Prints STREAM lines, then STREAM TEST PASSED/FAILED.
.PHONY: build-stream-test
build-stream-test: build/stream-test.img title-inputs
	$(LIBDRAGON_MAKE) stream-test

.PHONY: ares-test-stream
ares-test-stream: build-stream-test
	ARES="$(ARES)" scripts/ares-test.sh $(OUT_STREAM_TEST_Z64)

# Two decoders (fake SD): two video decoders taking turns, every picture
# checked against the clip decoded alone; memory and time per picture.
# Prints TD lines, then TWO DECODERS PASSED/FAILED.
.PHONY: build-two-decoders
build-two-decoders: build/two-decoders.img title-inputs
	$(LIBDRAGON_MAKE) two-decoders

.PHONY: ares-test-two-decoders
ares-test-two-decoders: build-two-decoders
	ARES="$(ARES)" scripts/ares-test.sh $(OUT_TWO_DEC_Z64)

# Reopen test (fake SD): a deck takes another clip at once while the RDP
# still holds a frame of the one before; the held picture stays intact, the
# next clip plays as it does alone, and the heap comes back the same. Prints
# REOPEN lines, then REOPEN TEST PASSED/FAILED.
.PHONY: build-reopen
build-reopen: build/test.img title-inputs
	$(LIBDRAGON_MAKE) reopen

.PHONY: ares-test-reopen
ares-test-reopen: build-reopen
	ARES="$(ARES)" scripts/ares-test.sh $(OUT_REOPEN_Z64)

# Flip test (fake SD): the crash cut, flipped by a script: both ways, round
# the feed's ends, a burst of presses; each press's frame 0 next, and the
# heap the same across flips. Prints FLIP lines, then FLIP TEST
# PASSED/FAILED.
.PHONY: build-flip
build-flip: build/test.img title-inputs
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
build-front-door: build/test.img title-inputs
	$(LIBDRAGON_MAKE) front-door

.PHONY: ares-test-front-door
ares-test-front-door: build-front-door
	ARES="$(ARES)" scripts/ares-test.sh $(OUT_FRONT_DOOR_Z64)

# The 3D title inside the player (TITLE.md, "Step 6", part 3): software/
# title's code and the cart's scenes built into a player ROM, the title
# opened, run through its scenes' changes and closed, giving back everything
# it made. The title's scenes and lettering are made by its Makefile, outside
# the toolchain's container (title-inputs). Prints TITLE IN PLAYER lines,
# then TITLE IN PLAYER TEST PASSED/FAILED.
.PHONY: build-title-in-player
build-title-in-player: build/test.img title-inputs
	$(LIBDRAGON_MAKE) title-in-player

.PHONY: ares-test-title-in-player
ares-test-title-in-player: build-title-in-player
	ARES="$(ARES)" scripts/ares-test.sh build/hicart-title-in-player.z64

# Sync test: the Vine's sync, which picks the frame on screen
# (src/vines/vine_sync.c), through made-up timings (tests/sync_test.c). Prints SYNC
# lines, then SYNC TEST PASSED/FAILED. sync-test-host runs it on this
# machine in milliseconds (plain C, no libdragon); the others on the
# console's own C library, in ares.
.PHONY: sync-test-host
sync-test-host:
	mkdir -p build/host
	$(HOST_CC) -std=gnu11 -O2 -Wall -Isrc -I. -o build/host/sync-test \
		src/vines/vine_sync.c tests/sync_test.c tests/sync_test_host.c -lm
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

# The door to the files (src/io/file.c), on the host, in front of stand-in
# volumes (tests/file_test_host.c): each call reaches the right volume, and
# each answer comes back as the door's. Prints FILE TEST PASSED or FAILED.
.PHONY: file-test-host
file-test-host:
	mkdir -p build/host
	$(HOST_CC) -std=gnu11 -O2 -Wall -Wextra -Werror -Itests/host -Isrc -I. -o build/host/file-test \
		src/io/file.c tests/file_test_host.c
	build/host/file-test

# The walker's card images (scripts/make-fat32-test-images.py: mkfs.fat and
# mtools, as the card's own images are made), for the FAT32 and card_file
# tests; made again when the script changes. FatFs, the oracle in both, is
# libdragon's copy, built for this machine with warnings off: it's not our
# code.
FATFS_DIR = ../libdragon/src/fatfs
FAT32_IMAGES = build/fat32-images/.made

$(FAT32_IMAGES): scripts/make-fat32-test-images.py | $(TOOLS_READY)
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
build-sync-test: title-inputs
	$(LIBDRAGON_MAKE) sync-test

.PHONY: ares-test-sync
ares-test-sync: build-sync-test
	ARES="$(ARES)" scripts/ares-test.sh $(OUT_SYNC_TEST_Z64)

# The checks, in tiers by what a change can break (scripts/verify.sh says
# what each covers and when to use it). Each prints one screen and exits 1 on
# a failure.
#   make verify               tier 0, seconds: every ROM builds, host tests
#   make verify BASE=<ref>    ...and every ROM's code is the same bytes as BASE's
#   make verify BASE=<ref> ASSERTS=out
#                             ...with the asserts compiled out on both sides,
#                             for a rename inside an assert's condition
#   make verify-smoke         tier 1, about a minute: the playback test (2
#                             passes, NTSC and PAL) and the sync test in ares
#   make verify-full          tier 2, a few minutes: everything in ares
#   make verify-baseline TIER=smoke|full
#                             record tests/baselines/ (after an approved change
#                             of behavior)
VERIFY = LIBDRAGON_MAKE="$(LIBDRAGON_MAKE)" OBJCOPY="$(OBJCOPY)" ARES="$(ARES)" HOST_CC="$(HOST_CC)" \
	BASE="$(BASE)" ASSERTS="$(ASSERTS)" scripts/verify.sh

.PHONY: verify verify-smoke verify-full verify-baseline
verify: test-inputs
	$(VERIFY) build
verify-smoke: test-inputs
	$(VERIFY) smoke
verify-full: test-inputs
	$(VERIFY) full
verify-baseline: test-inputs
	$(VERIFY) baseline $(TIER)

# To put it on the cart: make flash-player or run-player, at the top.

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
