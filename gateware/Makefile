INSTALL_STAMP := .install.stamp
PDM := $(shell command -v pdm 2> /dev/null)

PACKAGE_ROOT := src/hicart
BITSTREAM := build/top.bit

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
	@echo "  build      Build design"
	@echo "  test       Run all the tests (HICART_TEST_CIC=1 for the CIC's too)"
	@echo ""
	@echo "To put the bitstream on the cart: make send or flash-gateware, at the top."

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

.PHONY: test
test: $(INSTALL_STAMP)
	$(PDM) run pytest

$(BITSTREAM): $(INSTALL_STAMP) $(SRCS) $(FIRMWARE_BINS)
	$(PDM) run python -m hicart.design.cart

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
