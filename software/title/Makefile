V = 0

LIBDRAGON_CLI_VER = 12.2.1
LIBDRAGON_MAKEFILE = Makefile.libdragon
NPX ?= npx

# The toolchain runs in the libdragon CLI's container, or, where it's
# installed locally (N64_INST set: Claude's workspace), directly. Either
# way it's software/libdragon, the player's own, as software/.libdragon
# says.
LIBDRAGON_CLI = $(NPX) --yes libdragon@$(LIBDRAGON_CLI_VER)
ifeq ($(N64_INST),)
LIBDRAGON_MAKE = $(LIBDRAGON_CLI) make -f $(LIBDRAGON_MAKEFILE)
else
LIBDRAGON_MAKE = $(MAKE) --no-print-directory -f $(LIBDRAGON_MAKEFILE)
endif


PYTHON ?= python3

# The scene, from art/scenes/ (REQUIREMENTS.md there has the rules): an
# attempt at a subject, as subject/number, its file scene.glb. It's turned
# into the file the title loads before the toolchain runs (TITLE.md, "Step
# 2: a scene is a file"), and goes into the ROM's filesystem named after
# its folder (gallery/006c becomes gallery-006c.scene).
SCENES_DIR = ../../art/scenes

# The scenes a build carries (TITLE.md, "Step 3"). By default, the cart's:
# what Alex gets is what's built, unless we say otherwise (Nelson). While
# working on one, SCENE=house/003b, so the cart flashes quickly; a few,
# shown in their order, SCENES="house/003b horse/002b". The title shows
# the first, and C-right steps on.
include ../player/scenes.mk
SCENES ?= $(if $(SCENE),$(SCENE),cart)
SCENE_LIST = $(if $(filter cart,$(SCENES)),$(CART_SCENES),$(SCENES))
SCENE_FILES = $(SCENE_LIST:%=build/scenes/%/scene.scene)

# Each build makes its own ROM, named for what it carries: one scene's
# after it (title-stage-001.z64), the cart's set title-cart.z64, any other
# list after its first scene (title-house-003b-and-more.z64).
ROM_TAG = $(if $(filter cart,$(SCENES)),cart,$(subst /,-,$(firstword $(SCENE_LIST)))$(if $(word 2,$(SCENE_LIST)),-and-more))
OUT_Z64 = title-$(ROM_TAG).z64

.DEFAULT_GOAL := build

# The title's lettering, drawn once (scripts/lettering.py, with Pillow) into
# assets/, which is committed; here only turned into C, needing no Pillow.
LETTERING_SRC = build/lettering.c
$(LETTERING_SRC): ../player/assets/title/title.png ../player/assets/title/press-start.png ../player/scripts/title/png2c.py ../player/scripts/title/glb2scene.py
	$(PYTHON) ../player/scripts/title/png2c.py $@ lettering_title=../player/assets/title/title.png lettering_press_start=../player/assets/title/press-start.png

# What the toolchain needs, made outside its container: the scenes' files,
# checked for an order in which every change works, or the build stops,
# saying why (../player/scripts/title/scene_order.py; docs/TITLE.md, "Step 4c"); and the
# lettering as C. The player's Makefile asks for them too.
.PHONY: inputs
inputs: $(SCENE_FILES) $(LETTERING_SRC)
	$(PYTHON) ../player/scripts/title/scene_order.py $(SCENE_FILES)

.PHONY: build
build: inputs
	$(LIBDRAGON_MAKE) all SCENE_LIST="$(SCENE_LIST)" ROM_TAG=$(ROM_TAG) $(if $(CFLAGS_EXTRA),CFLAGS_EXTRA="$(CFLAGS_EXTRA)")

# Our choices for a scene, beside it (shot.json, if it has one: its
# framing), are part of its file: a change to them builds the scene again.
.SECONDEXPANSION:
build/scenes/%/scene.scene: $(SCENES_DIR)/%/scene.glb ../player/scripts/title/glb2scene.py $$(wildcard $(SCENES_DIR)/$$*/shot.json)
	@mkdir -p $(dir $@)
	$(PYTHON) ../player/scripts/title/glb2scene.py $< $@

.PHONY: clean
clean:
	$(LIBDRAGON_MAKE) clean

# In the ares app (on the Mac), as the bring-up does.
.PHONY: emulate
emulate: build
	../../scripts/run_in_ares.sh $(OUT_Z64)

# Pictures of it running, where there's no screen (Claude's workspace):
# make shots AT=2,5,10 puts them in build/shots/. The VI's picture, 640x480
# on NTSC, as a TV gets the 320x240 frame.
AT ?= 2,5
.PHONY: shots
shots: build
	../scripts/ares-shot.sh $(OUT_Z64) build/shots --at $(AT) --size 640x480
