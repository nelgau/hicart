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
# into C before the toolchain runs, named after its folder (gallery/001
# becomes scene_gallery_001).
SCENES_DIR = ../../art/scenes
SCENE ?= gallery/001
SCENE_SRC = build/scenes/$(SCENE)/scene.c

# What draws the 3D: gl (libdragon's GL) or t3d (Tiny3D). Each renderer and
# scene makes its own ROM: title.z64, title-t3d.z64, and for another scene,
# its name after (title-t3d-gallery-004.z64).
RENDERER ?= gl
OUT_Z64 = title$(if $(filter t3d,$(RENDERER)),-t3d)$(if $(filter-out gallery/001,$(SCENE)),-$(subst /,-,$(SCENE))).z64

.DEFAULT_GOAL := build

.PHONY: build
build: $(SCENE_SRC)
	$(LIBDRAGON_MAKE) all RENDERER=$(RENDERER) SCENE=$(SCENE) $(if $(CFLAGS_EXTRA),CFLAGS_EXTRA="$(CFLAGS_EXTRA)")

build/scenes/%/scene.c: $(SCENES_DIR)/%/scene.glb scripts/glb2c.py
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
