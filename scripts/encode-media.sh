#!/usr/bin/env bash
#
# Encode every video in media/ into filesystem/ and record how it was done.
#
# Normally run inside the media image via `make media`. It builds videoconv64
# and audioconv64 from the libdragon submodule (so the encoder always matches
# the libdragon commit we're on), encodes, and writes media/MANIFEST.txt.
#
# The manifest lives in media/, not filesystem/, because everything in
# filesystem/ gets packed into the ROM.

set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
LIBDRAGON="${LIBDRAGON:-$ROOT/libdragon}"
SRC_DIR="$ROOT/media"
OUT_DIR="$ROOT/filesystem"
TOOLS_DIR="$ROOT/build-media"
MANIFEST="$SRC_DIR/MANIFEST.txt"

# Encoder settings: keep in one place, they are recorded in the manifest.
VIDEOCONV_FLAGS=(--codec mpeg1 -w 224 --quality 70 --quick --seek 5)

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

# --- Manifest -------------------------------------------------------------

{
    echo "# Media manifest: written by scripts/encode-media.sh, do not edit."
    echo "# To reproduce: make media (outputs should match these hashes)."
    echo
    echo "ffmpeg:     $(ffmpeg -version | head -1)"
    echo "libdragon:  $(git -C "$LIBDRAGON" rev-parse HEAD 2>/dev/null || echo unknown)"
    echo "platform:   $(uname -m), $(. /etc/os-release && echo "$PRETTY_NAME")"
    echo "flags:      ${VIDEOCONV_FLAGS[*]}"
    echo
    echo "## sources"
    (cd "$SRC_DIR" && sha256sum -- *.mp4)
    echo
    echo "## outputs"
    (cd "$OUT_DIR" && sha256sum -- *.m1v *.wav64 *.seek)
} > "$MANIFEST"

echo "[media] wrote $MANIFEST"
