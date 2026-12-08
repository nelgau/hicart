INSTALL_STAMP := .install.stamp
PDM := $(shell command -v pdm 2> /dev/null)

PACKAGE_ROOT := src/hicart
BITSTREAM := build/top.bit

SRCS := $(shell find $(PACKAGE_ROOT) -name "*.py")
FIRMWARE_BINS := ../firmware/cic/build/cic.bin ../firmware/mcu/build/mcu.bin

# The bench's hardware (../bench.env): the JTAG adapter, the iBoot.
include ../bench.env
ECPPROG_DEVICE = -d $(JTAG_DEVICE) -I $(JTAG_INTERFACE)
POWER = ../scripts/set_power_state.sh --silent --host $(IBOOT_HOST)

.DEFAULT_GOAL := help

.PHONY: help
help:
	@echo "Please use 'make <target>' where <target> is one of:"
	@echo ""
	@echo "  install    Install packages and prepare environment"
	@echo "  uninstall  Delete environement"
	@echo "  clean      Remove all temporary files"
	@echo "  build      Build design"
	@echo "  send       Send bitstream to device"
	@echo "  program    Write bitstream to flash"
	@echo "  run        Send bitstream to device and cycle power"
	@echo "  test       Run all the tests"

PDM_NOT_FOUND = "PDM could not be found. See https://pdm.fming.dev/latest/"

install: $(INSTALL_STAMP)
$(INSTALL_STAMP): pyproject.toml pdm.lock
	@if [ -z $(PDM) ]; then echo $(PDM_NOT_FOUND); exit 2; fi
	$(PDM) install
	touch $(INSTALL_STAMP)

.PHONY: uninstall
uninstall:
	$(PDM) venv remove -y in-project
	rm -rf .pdm-build
	rm -rf $(INSTALL_STAMP)

.PHONY: clean
clean:
	find . -type d -name "__pycache__" | xargs rm -rf {};
	rm -rf $(INSTALL_STAMP) build .pytest_cache

.PHONY: build
build: $(BITSTREAM)

.PHONY: send
send: $(BITSTREAM)
	ecpprog $(ECPPROG_DEVICE) -S $(BITSTREAM)

.PHONY: program
program: $(BITSTREAM)
	ecpprog $(ECPPROG_DEVICE) $(BITSTREAM)

.PHONY: run
run: send
	$(POWER) --state 0
	$(POWER) --state 1

.PHONY: test
test: $(INSTALL_STAMP)
	$(PDM) run pytest

$(BITSTREAM): $(INSTALL_STAMP) $(SRCS) $(FIRMWARE_BINS)
	$(PDM) run python -m hicart.design.cart

../firmware/cic/build/cic.bin:
	$(MAKE) -C ../firmware/cic

../firmware/mcu/build/mcu.bin:
	$(MAKE) -C ../firmware/mcu
