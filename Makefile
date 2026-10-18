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
OUT_FAKE_Z64 = hicart-fake.z64
OUT_STREAM_TEST_Z64 = hicart-stream-test.z64
OUT_TWO_DEC_Z64 = hicart-two-decoders.z64
OUT_RULE_TEST_Z64 = hicart-rule-test.z64

.DEFAULT_GOAL := build

.PHONY: clean
clean:
	$(LIBDRAGON_MAKE) clean

.PHONY: build
build:
	$(LIBDRAGON_MAKE) all

# Emulator-only build that streams from a simulated SD card (src/sd_fake.c,
# sdimg/sd.img) through the real FatFs + SD card driver. Not for the cart.
# It's the one to run in ares: the cart build (`build`) reads the Vines from
# the cart's SD card through its MCU, which ares doesn't have.
.PHONY: build-fake
build-fake:
	$(LIBDRAGON_MAKE) fake

.PHONY: emulate
emulate: build-fake
	$(ARES) $(OUT_FAKE_Z64)

# Run the fake-SD ROM in ares until it prints DONE, then print the frame-log
# summary. ARES_REGION=PAL for a 50 Hz console (see scripts/ares-test.sh).
.PHONY: ares-test
ares-test: build-fake
	ARES="$(ARES)" scripts/ares-test.sh $(OUT_FAKE_Z64)

# Stream test (fake SD): reads the media through streams and compares every
# byte with FatFs. Prints STREAM lines, then STREAM TEST PASSED/FAILED.
.PHONY: build-stream-test
build-stream-test:
	$(LIBDRAGON_MAKE) stream-test

.PHONY: ares-test-stream
ares-test-stream: build-stream-test
	ARES="$(ARES)" scripts/ares-test.sh $(OUT_STREAM_TEST_Z64)

# Two decoders (fake SD): two video decoders taking turns, every picture
# checked against the clip decoded alone; memory and time per picture.
# Prints TD lines, then TWO DECODERS PASSED/FAILED.
.PHONY: build-two-decoders
build-two-decoders:
	$(LIBDRAGON_MAKE) two-decoders

.PHONY: ares-test-two-decoders
ares-test-two-decoders: build-two-decoders
	ARES="$(ARES)" scripts/ares-test.sh $(OUT_TWO_DEC_Z64)

# Rule test: the rule that picks the picture on screen (src/vine_rule.c),
# through made-up timings. Prints RULE lines, then RULE TEST PASSED/FAILED.
.PHONY: build-rule-test
build-rule-test:
	$(LIBDRAGON_MAKE) rule-test

.PHONY: ares-test-rule
ares-test-rule: build-rule-test
	ARES="$(ARES)" scripts/ares-test.sh $(OUT_RULE_TEST_Z64)

.PHONY: program
program: build
	$(ECPPROG) -d s:0x0403:0x6010:FT5YLSVU -I B -o 8M $(OUT_Z64)

.PHONY: run
run: program
	$(ECPPROG) -d s:0x0403:0x6010:FT5YLSVU -I B -S $(BITSTREAM)
	curl -sS "http://${IBOOT_N64}/?s=0" > /dev/null
	curl -sS "http://${IBOOT_N64}/?s=1" > /dev/null

# Media encoding runs in its own image (Dockerfile.media), not the libdragon
# toolchain image. Outputs land in sdcard/, sdimg/sd.img and media/MANIFEST.txt;
# commit all three.
MEDIA_IMAGE = hi-player-media
DOCKER ?= docker

.PHONY: media-image
media-image:
	$(DOCKER) build --platform linux/amd64 -t $(MEDIA_IMAGE) - < Dockerfile.media

.PHONY: media
media: media-image
	$(DOCKER) run --rm --platform linux/amd64 --user "$$(id -u):$$(id -g)" \
		-v "$(CURDIR)":/work -w /work $(MEDIA_IMAGE) scripts/encode-media.sh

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
