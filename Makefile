# hi-player: Alex's Vines, from the source media to the cart, in three steps
# (NOTES, "The restructure"). What's committed is a source; every step's
# build/ is derived, never committed, and safe to delete. A step reads what
# came before it from that step's build/; only this Makefile knows the order.
#
#   media/       the sources: test/vines (committed), full/ (yours, ignored)
#   mastering/   step 1: media → masters          (mastering/build/)
#   cards/       step 2: masters → the SD cards   (cards/build/)
#   software/    step 3: the N64 program          (software/player/build/)
#   art/         the drawn things: the title screen (art/build/)
#
#   make masters             the masters (mastering: uv run master build)
#   make card-test           the test card (its fixture, copied); card-dev, card-full
#   make card-full-feed      the full card's feed again from the ratings (after make masters),
#                            and its images: no encoding
#   make <anything else>     the software's: build, verify, emulate, ares-test, ...
#                            (the test card made first, since the ROMs read it)
#
# The software's targets are listed in software/player/Makefile, the cards' in
# cards/Makefile, mastering's in mastering/README.md.

.DEFAULT_GOAL := build

.PHONY: masters
masters:
	cd mastering && uv run master build

# The title screen, drawn (art/title/title.py), again when what draws it
# changes. The software reads it from art/build/.
.PHONY: art
art: art/build/.title
ART_SOURCES = art/title/title.py art/fonts/Bungee-Regular.ttf art/pyproject.toml
art/build/.title: $(ART_SOURCES)
	cd art && uv run title/title.py
	touch $@
$(ART_SOURCES): ;       # sources: never made, so the catch-all below leaves them be

CARDS_TARGETS = card-test card-dev card-full card-test-encode card-test-feed card-dev-feed card-full-feed media-image
.PHONY: $(CARDS_TARGETS)
$(CARDS_TARGETS):
	$(MAKE) -C cards $@

# Everything else is the software's, after the test card and the title screen.
# (FORCE: a name that's also a folder here, like build, still runs.)
Makefile: ;
%: FORCE
	$(MAKE) -C cards card-test
	$(MAKE) art
	$(MAKE) -C software/player $@
.PHONY: FORCE
FORCE: ;
