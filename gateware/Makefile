INSTALL_STAMP := .install.stamp
UV := $(shell command -v uv 2> /dev/null)

PACKAGE_ROOT := src/hicart

# The board to build for: dev_a, dev_b or gift_a. Each has its own build
# folder, so switching boards never mixes up bitstreams.
BOARD ?= dev_a
BUILD_DIR := build/$(BOARD)
BITSTREAM := $(BUILD_DIR)/top.bit

SRCS := $(shell find $(PACKAGE_ROOT) -name "*.py")
FIRMWARE_BINS := ../firmware/cic/build/cic.bin ../firmware/mcu/build/mcu.bin

.DEFAULT_GOAL := help

.PHONY: help
help:
	@echo "Please use 'make <target>' where <target> is one of:"
	@echo ""
	@echo "  install    Install packages and prepare environment"
	@echo "  uninstall  Delete environement"
	@echo "  clean      Remove all temporary files"
	@echo "  build      Build design (BOARD=dev_a, dev_b or gift_a; dev_a by default)"
	@echo "  test       Run all the tests (HICART_TEST_CIC=1 for the CIC's too)"
	@echo ""
	@echo "To put the bitstream on the cart: make send or flash-gateware, at the top."

UV_NOT_FOUND = "uv could not be found. See https://docs.astral.sh/uv/ (brew install uv)"

install: $(INSTALL_STAMP)
$(INSTALL_STAMP): pyproject.toml uv.lock
	@if [ -z $(UV) ]; then echo $(UV_NOT_FOUND); exit 2; fi
	$(UV) sync --locked
	touch $(INSTALL_STAMP)

.PHONY: uninstall
uninstall:
	rm -rf .venv
	rm -rf $(INSTALL_STAMP)

.PHONY: clean
clean:
	find . -type d -name "__pycache__" | xargs rm -rf {};
	rm -rf $(INSTALL_STAMP) build .pytest_cache

.PHONY: build
build: $(BITSTREAM)

.PHONY: test
test: $(INSTALL_STAMP)
	$(UV) run --locked pytest

$(BITSTREAM): $(INSTALL_STAMP) $(SRCS) $(FIRMWARE_BINS)
	$(UV) run --locked python -m hicart.design.cart --board $(BOARD) --build-dir $(BUILD_DIR)

# The firmware goes into the bitstream, so the bitstream depends on it. The
# firmware's own Makefiles know what it's made from (its sources, headers,
# linker scripts), so they're always asked (FORCE); they rebuild only what
# changed, and the bitstream is rebuilt only if a .bin did.
../firmware/cic/build/cic.bin: FORCE
	$(MAKE) -C ../firmware/cic

../firmware/mcu/build/mcu.bin: FORCE
	$(MAKE) -C ../firmware/mcu

.PHONY: FORCE
FORCE: ;
