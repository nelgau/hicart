#!/usr/bin/env bash
#
# Encode every video in media/ into sdcard/ (the files that go on the SD
# card), build the fake SD card image (sdimg/sd.img) from them, and record how
# it was done.
#
# Normally run inside the media image via `make media`. It builds videoconv64
# and audioconv64 from the libdragon submodule (so the encoder always matches
# the libdragon commit we're on), encodes, and writes media/MANIFEST.txt.
#
# The Vines live only on the card: filesystem/ is the ROM's own assets (title
# screens and the like), and everything there is packed into the ROM. The
# manifest lives in media/, next to the sources.

set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
LIBDRAGON="${LIBDRAGON:-$ROOT/libdragon}"
SRC_DIR="$ROOT/media"
OUT_DIR="$ROOT/sdcard"
TOOLS_DIR="$ROOT/build-media"
MANIFEST="$SRC_DIR/MANIFEST.txt"
SD_IMAGE="$ROOT/sdimg/sd.img"

# Encoder settings: keep in one place, they are recorded in the manifest.
#
# The -threads pin is required for reproducibility. ffmpeg's mpeg1video
# encoder splits each picture into one slice per thread, and by default the
# thread count follows the CPU count (cores + 1). Without the pin, a 2-core
# machine and a 14-core machine produce different bitstreams from identical
# inputs and tools. The slice count is capped at the number of macroblock
# rows, so 16 means "one slice per macroblock row" for any height up to
# 256 px (14 slices at 224). See NOTES.md, 2026-10-14.
VIDEOCONV_FLAGS=(--codec mpeg1 -w 224 --quality 70 --quick --seek 5 --ffmpeg-opts "-threads 16")

# --- Build the conversion tools from the submodule ------------------------

echo "[media] building videoconv64 + audioconv64 from $LIBDRAGON"
make -C "$LIBDRAGON/tools" -j"$(nproc)" audioconv64 videoconv64 >/dev/null

# videoconv64 finds audioconv64 at $N64_INST/bin, so give it a private prefix.
mkdir -p "$TOOLS_DIR/bin"
cp "$LIBDRAGON/tools/audioconv64/audioconv64" "$TOOLS_DIR/bin/"
cp "$LIBDRAGON/tools/videoconv64/videoconv64" "$TOOLS_DIR/bin/"
export N64_INST="$TOOLS_DIR"
VIDEOCONV="$TOOLS_DIR/bin/videoconv64"

# --- Encode ---------------------------------------------------------------

mkdir -p "$OUT_DIR"
shopt -s nullglob
sources=("$SRC_DIR"/*.mp4)
if [ ${#sources[@]} -eq 0 ]; then
    echo "[media] no .mp4 files in $SRC_DIR" >&2
    exit 1
fi

for src in "${sources[@]}"; do
    echo "[media] encoding $(basename "$src")"
    "$VIDEOCONV" -o "$OUT_DIR" "${VIDEOCONV_FLAGS[@]}" "$src"
done

# --- Fake SD card image (emulator builds only) ----------------------------

"$ROOT/scripts/make-sd-image.sh" "$OUT_DIR" "$SD_IMAGE"

# --- Manifest -------------------------------------------------------------

{
    echo "# Media manifest: written by scripts/encode-media.sh, do not edit."
    echo "# To reproduce: make media (outputs should match these hashes)."
    echo
    echo "ffmpeg:     $(ffmpeg -version | head -1)"
    echo "libdragon:  $(git -C "$LIBDRAGON" rev-parse HEAD 2>/dev/null || echo unknown)"
    echo "platform:   $(uname -m), $(. /etc/os-release && echo "$NAME $VERSION_ID")"
    echo "flags:      ${VIDEOCONV_FLAGS[*]}"
    echo "mtools:     $(mcopy --version | head -1)"
    echo "dosfstools: $(mkfs.fat --help 2>&1 | grep -m1 '^mkfs.fat [0-9]')"
    echo
    echo "## sources"
    (cd "$SRC_DIR" && sha256sum -- *.mp4)
    echo
    echo "## outputs"
    (cd "$OUT_DIR" && sha256sum -- *.m1v *.wav64 *.seek)
    echo
    echo "## fake SD image (scripts/make-sd-image.sh)"
    (cd "$ROOT" && sha256sum -- "${SD_IMAGE#$ROOT/}")
} > "$MANIFEST"

echo "[media] wrote $MANIFEST"
