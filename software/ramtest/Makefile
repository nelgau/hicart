V = 0
LIBDRAGON_CLI_VER = 12.2.1
LIBDRAGON_MAKEFILE = Makefile.libdragon

NPX := $(shell command -v npx 2> /dev/null)
LIBDRAGON_CLI := $(NPX) --yes libdragon@$(LIBDRAGON_CLI_VER)
LIBDRAGON_MAKE := $(LIBDRAGON_CLI) make -f $(LIBDRAGON_MAKEFILE)

OUT_Z64 := ramtest.z64

.DEFAULT_GOAL := build

.PHONY: clean
clean:
	$(LIBDRAGON_MAKE) clean

.PHONY: build
# RI_CONFIG=0x40 (say): the RI's drive current, set at the test's start
# (src/main.c). IPL3=nintendo: boot with Nintendo's IPL3 (an experiment,
# for now: NOTES, "the stage after Nintendo's IPL3"), taken from
# IPL3_SOURCE, a ROM of your own (software/ipl3/ipl3.py checks it's the
# right IPL3).
IPL3_SOURCE ?= ../../roms/sm64.z64
build:
	$(LIBDRAGON_MAKE) all $(if $(RI_CONFIG),RI_CONFIG=$(RI_CONFIG)) $(if $(IPL3),IPL3=$(IPL3))
ifeq ($(IPL3),nintendo)
	python3 ../ipl3/ipl3.py assemble $(IPL3_SOURCE) $(OUT_Z64)
endif

# To put it on the cart, at the top: make run-testrom TESTROM=software/ramtest/ramtest.z64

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
