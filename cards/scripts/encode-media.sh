#!/usr/bin/env bash
#
# Make a card: cards/scripts/encode-media.sh test|dev|full. Its Vines'
# masters are encoded into cards/build/<card>/ (the files that go on the
# card): vines/feed.txt, vines/pal/ and vines/ntsc/ (each Vine's .m1v,
# .wav64 and .seek, the same names in each; the cart picks the folder at
# boot), and for dev and full the egg's egg/. Its image for the emulator is
# built (cards/build/<card>.img), and how it was done recorded
# (cards/build/<card>.manifest). Each card is made from its named sources,
# nothing else (11-02: the masters, not the sources: every master is 25 or
# 30 fps, which MPEG-1 has, and its sound is made already):
#
#   test   mastering/build/masters/test                     its fixture: the checks use it
#   dev    mastering/build/masters/test, media/full/egg     ignored
#   full   mastering/build/masters/full, media/full/egg     ignored: what goes on the SD card
#
# A card whose sources aren't there isn't made: the script says what to put
# where.
#
# Normally run inside the media image via `make card-<name>`. It builds videoconv64
# and audioconv64 from the libdragon submodule (so the encoder always matches
# the libdragon commit we're on), encodes, and writes cards/test.manifest.
#
# The Vines live only on the card: software/filesystem/ is the ROM's own assets (title
# screens and the like), and everything there is packed into the ROM. The
# manifest sits beside the card's image, not in its folder: everything in
# the folder goes on the card.

set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
LIBDRAGON="${LIBDRAGON:-$ROOT/software/libdragon}"
TOOLS_DIR="$ROOT/cards/build/media-tools"

CARD="${1:-}"
# Each card from the masters (mastering/build/masters/<card>/pal and ntsc;
# NOTES, "The restructure": the cards read mastering's build/), and the egg.
MASTERS="$ROOT/mastering/build/masters"
case "$CARD" in
    test) SRC_DIR="$MASTERS/test"; EGG_DIR="" ;;
    dev)  SRC_DIR="$MASTERS/test"; EGG_DIR="$ROOT/media/full/egg" ;;
    full) SRC_DIR="$MASTERS/full"; EGG_DIR="$ROOT/media/full/egg" ;;
    *)    echo "usage: cards/scripts/encode-media.sh test|dev|full" >&2; exit 2 ;;
esac
REGIONS=(pal ntsc)
OUT_DIR="$ROOT/cards/build/$CARD"
VINES_DIR="$OUT_DIR/vines"      # card:/vines/feed.txt, card:/vines/pal/, card:/vines/ntsc/ (Nelson, 11-02)
SD_IMAGE="$ROOT/cards/build/$CARD.img"
MANIFEST="$ROOT/cards/build/$CARD.manifest"

# The card's sources must all be there.
if [ -n "$EGG_DIR" ] && { [ ! -f "$EGG_DIR/egg.gif" ] || [ ! -f "$EGG_DIR/egg.mp3" ]; }; then
    echo "[media] the $CARD card has the egg: put egg.gif and egg.mp3 in media/full/egg/" >&2
    exit 1
fi
for region in "${REGIONS[@]}"; do
    if ! compgen -G "$SRC_DIR/$region/*.mov" > /dev/null; then
        echo "[media] the $CARD card's Vines are its masters: make them first (cd mastering && uv run master build --card ${CARD/dev/test}); none in ${SRC_DIR#$ROOT/}/$region/" >&2
        exit 1
    fi
done
# The same clips in each region, or the one feed can't serve both.
if ! diff <(cd "$SRC_DIR/pal" && ls *.mov) <(cd "$SRC_DIR/ntsc" && ls *.mov) > /dev/null; then
    echo "[media] the $CARD card's masters differ between pal/ and ntsc/:" >&2
    diff <(cd "$SRC_DIR/pal" && ls *.mov) <(cd "$SRC_DIR/ntsc" && ls *.mov) >&2 || true
    exit 1
fi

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

echo "[media] building videoconv64, audioconv64 and mksprite from $LIBDRAGON"
make -C "$LIBDRAGON/tools" -j"$(nproc)" audioconv64 videoconv64 mksprite >/dev/null

# videoconv64 finds audioconv64 at $N64_INST/bin, so give it a private prefix.
mkdir -p "$TOOLS_DIR/bin"
cp "$LIBDRAGON/tools/audioconv64/audioconv64" "$TOOLS_DIR/bin/"
cp "$LIBDRAGON/tools/videoconv64/videoconv64" "$TOOLS_DIR/bin/"
cp "$LIBDRAGON/tools/mksprite/mksprite" "$TOOLS_DIR/bin/"
export N64_INST="$TOOLS_DIR"
VIDEOCONV="$TOOLS_DIR/bin/videoconv64"

# --- Encode ---------------------------------------------------------------

# The card's folder emptied first, so nothing from an earlier make stays on it.
mkdir -p "$OUT_DIR"
find "$OUT_DIR" -mindepth 1 -delete
shopt -s nullglob
names=()
for mov in "$SRC_DIR/pal"/*.mov; do names+=("$(basename "$mov" .mov)"); done

for region in "${REGIONS[@]}"; do
    mkdir -p "$VINES_DIR/$region"
    for name in "${names[@]}"; do
        mov="$SRC_DIR/$region/$name.mov"
        echo "[media] encoding $region $name"
        "$VIDEOCONV" -o "$VINES_DIR/$region" "${VIDEOCONV_FLAGS[@]}" "$mov"
        python3 -I "$ROOT/cards/scripts/vine-sound.py" --master "$mov" "$VINES_DIR/$region/$name.m1v" "$VINES_DIR/$region"
    done
done

# --- Each clip's audio as long as its video --------------------------------

# Within a sample of frames x rate / fps: the video's frames counted, its
# frame rate from the MPEG-1 sequence header, the audio's length from the
# wav64 header.
python3 -I - "$VINES_DIR" <<'PY'
import glob, os, struct, subprocess, sys
RATES = {1: 24000/1001, 2: 24, 3: 25, 4: 30000/1001, 5: 30, 6: 50, 7: 60000/1001, 8: 60}
bad = 0
for m1v in sorted(glob.glob(os.path.join(sys.argv[1], "*", "*.m1v"))):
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
    print("[media] %s %s: %d frames at %.3f fps, audio %d samples (want %.2f)%s" % (
        os.path.basename(os.path.dirname(m1v)), os.path.basename(m1v)[:-4], frames, fps, length, want,
        "" if ok else ": WRONG"))
sys.exit(1 if bad else 0)
PY

# --- The feed: the card's list of its clips ---------------------------------

# One name per line, in name order (their dates), every clip encoded above:
# the cart reads it at boot (DESIGN, "The feed: a list on the card"), and
# finds each name's files in its region's folder. Each name has its .m1v,
# .wav64 and .seek in both, checked here, so the cart needn't look.
printf '%s\n' "${names[@]}" | sort > "$VINES_DIR/feed.txt"
while IFS= read -r name; do
    for region in "${REGIONS[@]}"; do
        for ext in m1v wav64 seek; do
            if [ ! -s "$VINES_DIR/$region/$name.$ext" ]; then
                echo "[media] the feed names $name, but $region/$name.$ext is missing" >&2
                exit 1
            fi
        done
    done
done < "$VINES_DIR/feed.txt"
echo "[media] the feed: $(wc -l < "$VINES_DIR/feed.txt") clips, in ${REGIONS[*]}"

# --- The egg (the dev and full cards) ----------------------------------------

if [ -n "$EGG_DIR" ]; then
    python3 -I "$ROOT/cards/scripts/egg-media.py" "$EGG_DIR" "$OUT_DIR/egg"
fi

# --- Fake SD card image (emulator builds only) ----------------------------

"$ROOT/cards/scripts/make-sd-image.sh" "$OUT_DIR" "$SD_IMAGE"

# --- Manifest -------------------------------------------------------------

{
    echo "# Media manifest: written by cards/scripts/encode-media.sh, do not edit."
    echo "# The $CARD card. To reproduce: make card-$CARD (outputs should match these hashes)."
    echo
    echo "ffmpeg:     $(ffmpeg -version | head -1)"
    echo "libdragon:  $(git -C "$LIBDRAGON" rev-parse HEAD 2>/dev/null || echo unknown)"
    echo "platform:   $(uname -m), $(. /etc/os-release && echo "$NAME $VERSION_ID")"
    echo "flags:      ${VIDEOCONV_FLAGS[*]}"
    echo "sound:      cards/scripts/vine-sound.py $(sha256sum "$ROOT/cards/scripts/vine-sound.py" | cut -c1-16)"
    echo "mtools:     $(mcopy --version | head -1)"
    echo "dosfstools: $(mkfs.fat --help 2>&1 | grep -m1 '^mkfs.fat [0-9]')"
    echo
    echo "## sources: the masters (${SRC_DIR#$ROOT/})"
    (cd "$SRC_DIR" && sha256sum -- pal/*.mov ntsc/*.mov)
    echo
    echo "## outputs"
    (cd "$OUT_DIR" && sha256sum -- vines/feed.txt vines/*/*.m1v vines/*/*.wav64 vines/*/*.seek)
    if [ -n "$EGG_DIR" ]; then
        echo
        echo "## the egg"
        (cd "$EGG_DIR" && sha256sum -- egg.gif egg.mp3)
        (cd "$OUT_DIR" && sha256sum -- egg/*)
    fi
    echo
    echo "## fake SD image (cards/scripts/make-sd-image.sh)"
    (cd "$ROOT" && sha256sum -- "${SD_IMAGE#$ROOT/}")
} > "$MANIFEST"

echo "[media] wrote $MANIFEST"
