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
# into C before the toolchain runs, named after its folder (gallery/006c
# becomes scene_gallery_006c).
SCENES_DIR = ../../art/scenes
SCENE ?= gallery/006c
SCENE_SRC = build/scenes/$(SCENE)/scene.c
# And as a file, for the ROM's filesystem (TITLE.md, "Step 2: a scene is a
# file"): the same scene, loaded while the title runs.
SCENE_FILE = build/scenes/$(SCENE)/scene.scene

# Each scene makes its own ROM, named after it: title-stage-001.z64.
OUT_Z64 = title-$(subst /,-,$(SCENE)).z64

.DEFAULT_GOAL := build

# The title's lettering, drawn once (scripts/lettering.py, with Pillow) into
# assets/, which is committed; here only turned into C, needing no Pillow.
LETTERING_SRC = build/lettering.c
$(LETTERING_SRC): assets/title.png assets/press-start.png scripts/png2c.py scripts/glb2c.py
	$(PYTHON) scripts/png2c.py $@ lettering_title=assets/title.png lettering_press_start=assets/press-start.png

.PHONY: build
build: $(SCENE_SRC) $(SCENE_FILE) $(LETTERING_SRC)
	$(LIBDRAGON_MAKE) all SCENE=$(SCENE) $(if $(CFLAGS_EXTRA),CFLAGS_EXTRA="$(CFLAGS_EXTRA)")

# A scene's framing, ours, beside it (framing.json, if it has one), is part
# of its C: a change to it builds the scene again.
.SECONDEXPANSION:
build/scenes/%/scene.c: $(SCENES_DIR)/%/scene.glb scripts/glb2c.py $$(wildcard $(SCENES_DIR)/$$*/framing.json)
	@mkdir -p $(dir $@)
	$(PYTHON) scripts/glb2c.py $< $(subst /,_,$*) $@
build/scenes/%/scene.scene: $(SCENES_DIR)/%/scene.glb scripts/glb2c.py $$(wildcard $(SCENES_DIR)/$$*/framing.json)
	@mkdir -p $(dir $@)
	$(PYTHON) scripts/glb2c.py $< $(subst /,_,$*) $@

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
