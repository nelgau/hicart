# The cards: step 2 (NOTES, "The restructure"), masters →
# what goes on the SD card (DESIGN, "The feed: a list on the card"). Each
# card is made from its named sources, and played by a command with its name
# in it. Nothing switches on its own; a card whose sources aren't there
# isn't made.
#
#   card       made from (mastering/build/masters/)   played by                        in git
#   test       test/                                  make player-emulate, the checks  its fixture
#   dev        test/, and media/full/egg              make player-emulate-dev          no
#   full       full/, and media/full/egg              make player-emulate-full,        no
#                                                     and the SD card
#
# On the card: vines/feed.txt (the weights, and each Vine's name and rating),
# vines/pal/ and vines/ntsc/ (each Vine's .m1v, .wav64, .seek; the cart picks
# the folder at boot), egg/.
#
# A card is made in build/: build/<name>/, <name>.img and <name>.manifest,
# never committed (the full card's images are one a region: full-pal.img,
# full-ntsc.img; both regions are over what a ROM can hold, 11-03). The dev and full cards are encoded (`make card-dev`,
# `make card-full`); the test card is its fixture, committed in fixtures/,
# copied (`make card-test`). To change the fixture (the test Vines or their
# encoding changed): `make card-test-encode`, look, then
# `scripts/fixture.sh freeze`, and commit.
#
# Encoding runs in its own image (Dockerfile.media), not the libdragon
# toolchain's, with the whole repo mounted: it reads media/ and libdragon's
# converters.

REPO := $(abspath ..)
DOCKER ?= docker
MEDIA_IMAGE = hi-player-media
MEDIA = $(DOCKER) run --rm --platform linux/amd64 --user "$$(id -u):$$(id -g)" \
	-v "$(REPO)":/work -w /work $(MEDIA_IMAGE)

.PHONY: media-image
media-image:
	$(DOCKER) build --platform linux/amd64 -t $(MEDIA_IMAGE) - < Dockerfile.media

# The test card: its fixture, copied.
.PHONY: card-test
card-test: build/test.img
build/test.img: fixtures/test.img fixtures/test.manifest $(wildcard fixtures/test/*)
	scripts/fixture.sh

.PHONY: card-dev card-full card-test-encode
card-dev card-full: card-%: media-image
	$(MEDIA) cards/scripts/encode-media.sh $*
card-test-encode: media-image
	$(MEDIA) cards/scripts/encode-media.sh test

# Everything after the encoding, again, without encoding: the card's feed
# from its ratings (scripts/card-feed.py; after `make masters`, which
# writes them), then its images for the emulator (scripts/card-images.sh:
# the full card's are one a region). For a change to the ratings. The test
# card's, like its encoding, is then looked at and frozen.
.PHONY: card-test-feed card-dev-feed card-full-feed
card-test-feed card-dev-feed card-full-feed: card-%-feed: media-image
	$(MEDIA) sh -c 'python3 -I cards/scripts/card-feed.py $* && cards/scripts/card-images.sh $*'
