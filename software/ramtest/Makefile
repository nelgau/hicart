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
# (src/main.c).
build:
	$(LIBDRAGON_MAKE) all $(if $(RI_CONFIG),RI_CONFIG=$(RI_CONFIG))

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
