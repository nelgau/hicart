#!/usr/bin/env bash
#
# Encode every video in media/test/vines/ into cards/test/ (the files that go
# on the test card), build its image for the emulator (cards/test.img), and
# record how it was done (cards/test.manifest). DESIGN, "The feed: a list on
# the card": media/ is what goes in, cards/ is what comes out.
#
# Normally run inside the media image via `make media`. It builds videoconv64
# and audioconv64 from the libdragon submodule (so the encoder always matches
# the libdragon commit we're on), encodes, and writes cards/test.manifest.
#
# The Vines live only on the card: filesystem/ is the ROM's own assets (title
# screens and the like), and everything there is packed into the ROM. The
# manifest sits beside the card's image, not in its folder: everything in
# the folder goes on the card.

set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
LIBDRAGON="${LIBDRAGON:-$ROOT/libdragon}"
SRC_DIR="$ROOT/media/test/vines"
OUT_DIR="$ROOT/cards/test"
TOOLS_DIR="$ROOT/build/media-tools"
MANIFEST="$ROOT/cards/test.manifest"
SD_IMAGE="$ROOT/cards/test.img"

# Encoder settings: keep in one place, they are recorded in the manifest.
#
# The -threads pin is required for reproducibility. ffmpeg's mpeg1video
# encoder splits each picture into one slice per thread, and by default the
# thread count follows the CPU count (cores + 1). Without the pin, a 2-core
# machine and a 14-core machine produce different bitstreams from identical
# inputs and tools. The slice count is capped at the number of macroblock
# rows, so 16 means "one slice per macroblock row" for any height up to
# 256 px (14 slices at 224). See NOTES.md, 2026-10-14.
#
# --no-audio: videoconv64 makes the picture only. Each clip's sound is made
# by our own step, scripts/vine-sound.py, where every change to Alex's sound
# is written down (DESIGN, "What we do to Alex's Vines").
VIDEOCONV_FLAGS=(--codec mpeg1 -w 224 --quality 70 --quick --seek 5 --ffmpeg-opts "-threads 16"
                 --no-audio)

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
    m1v="$OUT_DIR/$(basename "$src" .mp4).m1v"
    python3 -I "$ROOT/scripts/vine-sound.py" "$src" "$m1v" "$OUT_DIR"
done

# --- Each clip's audio as long as its video --------------------------------

# Within a sample of frames x rate / fps: the video's frames counted, its
# frame rate from the MPEG-1 sequence header, the audio's length from the
# wav64 header.
python3 -I - "$OUT_DIR" <<'PY'
import glob, os, struct, subprocess, sys
RATES = {1: 24000/1001, 2: 24, 3: 25, 4: 30000/1001, 5: 30, 6: 50, 7: 60000/1001, 8: 60}
bad = 0
for m1v in sorted(glob.glob(os.path.join(sys.argv[1], "*.m1v"))):
    data = open(m1v, "rb").read(16)
    assert data[:4] == b"\x00\x00\x01\xb3", m1v
    fps = RATES[data[7] & 0x0F]
    frames = int(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_frames",
        "-show_entries", "stream=nb_read_frames", "-of", "default=noprint_wrappers=1:nokey=1", m1v],
        capture_output=True, text=True, check=True).stdout.split()[0])
    wav = m1v[:-4] + ".wav64"
    freq, length = struct.unpack(">ii", open(wav, "rb").read(16)[8:16])
    want = frames * freq / fps
    ok = abs(length - want) < 1
    bad += not ok
    print("[media] %s: %d frames at %.3f fps, audio %d samples (want %.2f)%s" % (
        os.path.basename(m1v)[:-4], frames, fps, length, want, "" if ok else ": WRONG"))
sys.exit(1 if bad else 0)
PY

# --- The feed: the card's list of its clips ---------------------------------

# One name per line, in name order (their dates), every clip encoded above:
# the cart reads it at boot (DESIGN, "The feed: a list on the card"). Each
# name has its .m1v, .wav64 and .seek beside it, checked here, so the cart
# needn't look.
for src in "${sources[@]}"; do
    basename "$src" .mp4
done | sort > "$OUT_DIR/feed.txt"
while IFS= read -r name; do
    for ext in m1v wav64 seek; do
        if [ ! -s "$OUT_DIR/$name.$ext" ]; then
            echo "[media] the feed names $name, but $name.$ext is missing" >&2
            exit 1
        fi
    done
done < "$OUT_DIR/feed.txt"
echo "[media] the feed: $(wc -l < "$OUT_DIR/feed.txt") clips"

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
    echo "sound:      scripts/vine-sound.py $(sha256sum "$ROOT/scripts/vine-sound.py" | cut -c1-16)"
    echo "mtools:     $(mcopy --version | head -1)"
    echo "dosfstools: $(mkfs.fat --help 2>&1 | grep -m1 '^mkfs.fat [0-9]')"
    echo
    echo "## sources"
    (cd "$SRC_DIR" && sha256sum -- *.mp4)
    echo
    echo "## outputs"
    (cd "$OUT_DIR" && sha256sum -- feed.txt *.m1v *.wav64 *.seek)
    echo
    echo "## fake SD image (scripts/make-sd-image.sh)"
    (cd "$ROOT" && sha256sum -- "${SD_IMAGE#$ROOT/}")
} > "$MANIFEST"

echo "[media] wrote $MANIFEST"
