#!/usr/bin/env bash
#
# A card's images for the emulator, from its folder: cards/scripts/card-images.sh
# test|dev|full. Run by encode-media.sh after it encodes and makes the feed,
# or alone after the feed (`make card-full-feed`), without encoding again. Each image's hash
# goes at the end of the card's manifest, in place of the last ones.
#
# ares reads the card out of the ROM, and a ROM's address space ends near
# 252 MB (0x10000000 to 0x1FC00000). The full card, both regions, is over it
# (314 MB, 11-03: ares wouldn't boot it), so its images are one a region,
# full-pal.img and full-ntsc.img: the feed, that region's folder, and the
# egg; the player only ever reads its own region's folder. The real SD card
# is the card's folder, both regions. The test and dev cards are small, and
# keep one image of both (<card>.img).

set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
CARD="${1:-}"
case "$CARD" in
    test|dev|full) ;;
    *) echo "usage: cards/scripts/card-images.sh test|dev|full" >&2; exit 2 ;;
esac
BUILD="$ROOT/cards/build"
OUT_DIR="$BUILD/$CARD"
MANIFEST="$BUILD/$CARD.manifest"
if [ ! -f "$OUT_DIR/vines/feed.txt" ] || [ ! -f "$MANIFEST" ]; then
    echo "[media] no $CARD card to image: make it first (make card-$CARD)" >&2
    exit 1
fi

IMAGES=()
if [ "$CARD" = full ]; then
    rm -f "$BUILD/$CARD.img"                                # the one image of both: too big
    for region in pal ntsc; do
        stage="$BUILD/$CARD-$region.stage"
        rm -rf "$stage"
        mkdir -p "$stage/vines"
        cp -l "$OUT_DIR/vines/feed.txt" "$stage/vines/"     # hard links: nothing copied
        cp -al "$OUT_DIR/vines/$region" "$stage/vines/"
        if [ -d "$OUT_DIR/egg" ]; then
            cp -al "$OUT_DIR/egg" "$stage/"
        fi
        "$ROOT/cards/scripts/make-sd-image.sh" "$stage" "$BUILD/$CARD-$region.img"
        rm -rf "$stage"
        IMAGES+=("$BUILD/$CARD-$region.img")
    done
else
    "$ROOT/cards/scripts/make-sd-image.sh" "$OUT_DIR" "$BUILD/$CARD.img"
    IMAGES=("$BUILD/$CARD.img")
fi

# The manifest's last section: the images' hashes, the last ones taken out.
kept="$(awk '/^## fake SD image/ { exit } { print }' "$MANIFEST")"
{
    printf '%s\n\n' "$kept"                 # one blank line before the section
    echo "## fake SD image (cards/scripts/make-sd-image.sh)"
    (cd "$ROOT" && sha256sum -- "${IMAGES[@]#$ROOT/}")
} > "$MANIFEST.tmp"
mv "$MANIFEST.tmp" "$MANIFEST"
for image in "${IMAGES[@]}"; do
    echo "[media] ${image#$ROOT/}: $(( $(stat -c %s "$image") / 1000000 )) MB"
done
