V = 0
LIBDRAGON_CLI_VER = 12.2.1
LIBDRAGON_MAKEFILE = Makefile.libdragon

NPX := $(shell command -v npx 2> /dev/null)
LIBDRAGON_CLI := $(NPX) --yes libdragon@$(LIBDRAGON_CLI_VER)
LIBDRAGON_MAKE := $(LIBDRAGON_CLI) make -f $(LIBDRAGON_MAKEFILE)

OUT_Z64 := bars.z64

.DEFAULT_GOAL := build

.PHONY: clean
clean:
	$(LIBDRAGON_MAKE) clean

# The color bars (src/main.c), a ROM for measuring the picture. It boots
# the way the player does, with Nintendo's IPL3 (NOTES, "the stage after
# Nintendo's IPL3"), taken from IPL3_SOURCE, a ROM of your own
# (software/ipl3/ipl3.py checks it's the right IPL3); IPL3=libdragon, asked
# for by name, boots with libdragon's own, for a workspace with no such
# ROM. IPL3 is handed down by name: the libdragon CLI's container doesn't
# see this make's variables otherwise.
IPL3 ?= nintendo
ifeq ($(filter $(IPL3),nintendo libdragon),)
$(error IPL3=$(IPL3): the boot is nintendo (the default) or libdragon)
endif
IPL3_SOURCE ?= ../../roms/sm64.z64
.PHONY: build
build:
	$(LIBDRAGON_MAKE) all IPL3=$(IPL3)
ifeq ($(IPL3),nintendo)
	python3 ../ipl3/ipl3.py assemble $(IPL3_SOURCE) $(OUT_Z64)
endif

# On the cart, from the top: make run-bars.

.PHONY: emulate
emulate: build
	../../scripts/run_in_ares.sh $(OUT_Z64)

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
