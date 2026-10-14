V = 0

LIBDRAGON_CLI_VER = 12.2.1
LIBDRAGON_MAKEFILE = Makefile.libdragon

ARES ?= ares
ECPPROG ?= ecpprog
NPX ?= npx

LIBDRAGON_CLI = $(NPX) --yes libdragon@$(LIBDRAGON_CLI_VER)
LIBDRAGON_MAKE = $(LIBDRAGON_CLI) make -f $(LIBDRAGON_MAKEFILE)

BITSTREAM = fpga/top.bit
OUT_Z64 = hicart.z64

.DEFAULT_GOAL := build

.PHONY: clean
clean:
	$(LIBDRAGON_MAKE) clean

.PHONY: build
build:
	$(LIBDRAGON_MAKE) all

.PHONY: emulate
emulate: build
	$(ARES) $(OUT_Z64)

.PHONY: program
program: build
	$(ECPPROG) -d s:0x0403:0x6010:FT5YLSVU -I B -o 8M $(OUT_Z64)

.PHONY: run
run: program
	$(ECPPROG) -d s:0x0403:0x6010:FT5YLSVU -I B -S $(BITSTREAM)
	curl -sS "http://${IBOOT_N64}/?s=0" > /dev/null
	curl -sS "http://${IBOOT_N64}/?s=1" > /dev/null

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
