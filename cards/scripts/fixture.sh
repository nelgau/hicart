#!/usr/bin/env bash
#
# The test card's fixture (NOTES, "The restructure"): the committed test
# card, cards/fixtures/test/, test.img and test.manifest, and the two test
# images made from test.img (stream-test.img, two-decoders.img: made where
# mtools is, so the toolchain never needs it). A source, like
# media/: frozen, already encoded, what the checks use; so no build/ is ever
# committed, and the test card's build is a copy, with nothing to encode.
#
#   cards/scripts/fixture.sh           the fixture into cards/build/: the test card
#   cards/scripts/fixture.sh freeze    the other way, after `make card-test-encode`
#                                      (the test Vines or their encoding changed):
#                                      cards/build/'s test card becomes the fixture,
#                                      to look at and commit
#
set -euo pipefail

CARDS="$(cd "$(dirname "$0")/.." && pwd)"
case "${1:-copy}" in
    copy)   FROM="$CARDS/fixtures"; TO="$CARDS/build" ;;
    freeze) FROM="$CARDS/build";    TO="$CARDS/fixtures" ;;
    *)      echo "usage: cards/scripts/fixture.sh [freeze]" >&2; exit 2 ;;
esac

for f in test test.img test.manifest stream-test.img two-decoders.img; do
    [ -e "$FROM/$f" ] || { echo "[fixture] no ${FROM#$CARDS/}/$f" >&2; exit 1; }
done
mkdir -p "$TO"
rm -rf "$TO/test"
cp -R "$FROM/test" "$TO/test"
cp "$FROM/test.manifest" "$FROM/stream-test.img" "$FROM/two-decoders.img" "$TO/"
cp "$FROM/test.img" "$TO/test.img"      # last: a rule that waits on the image sees the card whole
echo "[fixture] the test card: ${FROM#$CARDS/}/ -> ${TO#$CARDS/}/"
