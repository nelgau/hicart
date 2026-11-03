#!/usr/bin/env bash
#
# How code and data placement move decode time: build the playback test with
# a range of layout paddings (tests/layout_pad.c) and run each in ares.
#
#   scripts/layout-sweep.sh KIND FIRST LAST STEP [PASSES]
#
#   KIND    text      pad the start of the program's code (code, rodata
#                     and data move)
#           text_end  pad the end of all code (code stays; rodata and data
#                     move)
#           data      pad the start of our data (only our data moves)
#           bss       pad the start of bss (bss and the heap move)
#                     Under text, text_end and data, the small data, bss
#                     and the heap keep their cache slots: n64.ld starts the
#                     small data at a fixed point (tests/layout_pad.c).
#   FIRST LAST STEP   the paddings, in bytes (e.g. 0 512 16)
#   PASSES  passes of the clip per run (default 2; the playback test only)
#
# LAYOUT_TARGET=rewind sweeps the rewind test instead of the playback test.
# LAYOUT_EXTRA adds options to every build, e.g. LAYOUT_EXTRA=HI_PAD_TEXT=16000
# to sweep the data padding with the code held at one place.
#
# One line per padding: the padding, decode time per frame (the frame
# budget's "ahead"), pre-roll ready time, frames held 3 or more, and, from
# ares's profiler (ares in homebrew mode; tests/layout_pad.c wraps the play),
# the CPU's instruction-cache misses, data-cache misses and data-cache
# writebacks over the whole play, in thousands. Logs, ROMs and ELFs (to
# look up where a symbol landed) are in build/layout/<kind>/.
#
# Environment: as scripts/verify.sh (N64_INST, ARES); LAYOUT_JOBS ares runs at
# once (default: the number of cores).

set -uo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

KIND=${1:?kind: text, text_end, data or bss}
FIRST=${2:?first padding}
LAST=${3:?last padding}
STEP=${4:?step}
PASSES=${5:-2}
JOBS="${LAYOUT_JOBS:-$(getconf _NPROCESSORS_ONLN 2>/dev/null || echo 2)}"
TARGET="${LAYOUT_TARGET:-playback}"
case "$TARGET" in
    playback) TARGET_OPTS="HI_PASSES=$PASSES" ;;
    rewind)   TARGET_OPTS= ;;
    *)        echo "unknown target: $TARGET" >&2; exit 2 ;;
esac
LIBDRAGON_MAKE="${LIBDRAGON_MAKE:-make -f Makefile.libdragon}"

case "$KIND" in
    text)     VAR=HI_PAD_TEXT ;;
    text_end) VAR=HI_PAD_TEXT_END ;;
    data)     VAR=HI_PAD_DATA ;;
    bss)      VAR=HI_PAD_BSS ;;
    *)        echo "unknown kind: $KIND" >&2; exit 2 ;;
esac

OUT="build/layout/$KIND"
[ "$TARGET" = playback ] || OUT="build/layout/$TARGET-$KIND"
[ -z "${LAYOUT_EXTRA:-}" ] || OUT="$OUT-$(echo "$LAYOUT_EXTRA" | tr ' =' '_-')"
mkdir -p "$OUT"

# Build every padding first (one at a time: they share build/).
PADS=$(seq "$FIRST" "$STEP" "$LAST")
for pad in $PADS; do
    if ! $LIBDRAGON_MAKE "$TARGET" $TARGET_OPTS ${LAYOUT_EXTRA:-} "$VAR=$pad" > "$OUT/build-$pad.txt" 2>&1; then
        echo "build $KIND $pad failed: $OUT/build-$pad.txt" >&2
        exit 1
    fi
    cp "build/hicart-$TARGET.z64" "$OUT/pad-$pad.z64"
    cp "build/build/hicart-$TARGET.elf" "$OUT/pad-$pad.elf"
done
$LIBDRAGON_MAKE "$TARGET" > /dev/null 2>&1     # leave build/ as a plain build makes it

# One private X server for every run (ares opens a window).
XVFB_PID=
if [ "$(uname -s)" = Linux ] && [ -z "${DISPLAY:-}" ]; then
    n=96
    pgrep -f "Xvfb :$n" > /dev/null || { rm -f "/tmp/.X$n-lock" "/tmp/.X11-unix/X$n";
        Xvfb ":$n" -screen 0 1280x960x24 > /dev/null 2>&1 & XVFB_PID=$!; sleep 1; }
    export DISPLAY=":$n"
fi
trap '[ -n "$XVFB_PID" ] && kill "$XVFB_PID" 2> /dev/null' EXIT

# Run them, JOBS at a time.
pids=()
for pad in $PADS; do
    while [ "$(jobs -rp | grep -vx "${XVFB_PID:-none}" | wc -l)" -ge "$JOBS" ]; do
        sleep 1
    done
    ARES_HOMEBREW=1 ARES_LOG="$OUT/pad-$pad.log" scripts/ares-test.sh "$OUT/pad-$pad.z64" > "$OUT/pad-$pad.txt" 2>&1 &
    pids+=($!)
done
wait "${pids[@]}"

# The table.
printf "%-9s %8s %8s %6s %8s %8s %8s\n" "$KIND" "ahead ms" "ready ms" "held3+" "I-miss k" "D-miss k" "D-wb k"
for pad in $PADS; do
    log="$OUT/pad-$pad.log"
    ahead=$(grep -m1 '^budget: [0-9]* frames' "$log" | sed -n 's/.* ahead \([0-9.]*\).*/\1/p')
    ready=$(grep -m1 '^pre-roll: ready' "$log" | sed -n 's/pre-roll: ready \([0-9.]*\) ms.*/\1/p')
    held=$(grep -m1 '^held ' "$OUT/pad-$pad.txt" | sed -n 's/.* 3:\([0-9]*\) 4+:\([0-9]*\).*/\1+\2/p')
    emux=$(grep -m1 '^emux:' "$log")
    imiss=$(sed -n 's/.*icache hits [0-9]* misses \([0-9]*\).*/\1/p' <<< "$emux")
    dmiss=$(sed -n 's/.*dcache hits [0-9]* misses \([0-9]*\).*/\1/p' <<< "$emux")
    dwb=$(sed -n 's/.*writebacks \([0-9]*\).*/\1/p' <<< "$emux")
    printf "%-9s %8s %8s %6s %8s %8s %8s\n" "$pad" "${ahead:-?}" "${ready:-?}" "${held:-?}" \
        "${imiss:+$((imiss / 1000))}" "${dmiss:+$((dmiss / 1000))}" "${dwb:+$((dwb / 1000))}"
done

# The opening, by window (tests/layout_pad.c): the Vine's open, and the play
# from its start to the first "ready". Cycles in thousands, cache counts too.
window() {          # log label -> "cycles imiss dmiss dwb", in thousands
    local l
    l=$(grep -m1 "^emux $2:" "$1")
    [ -n "$l" ] || { echo "? ? ? ?"; return; }
    sed -n 's/.*cycles \([0-9]*\) icache hits [0-9]* misses \([0-9]*\) dcache hits [0-9]* misses \([0-9]*\) writebacks \([0-9]*\).*/\1 \2 \3 \4/p' <<< "$l" \
        | awk '{ printf "%d %d %d %d", $1 / 1000, $2 / 1000, $3 / 1000, $4 / 1000 }'
}
echo
printf "%-9s %9s %8s %8s %8s | %9s %8s %8s %8s\n" "$KIND" "open kcyc" "I-miss" "D-miss" "D-wb" \
    "pre kcyc" "I-miss" "D-miss" "D-wb"
for pad in $PADS; do
    log="$OUT/pad-$pad.log"
    read -r oc oi od ow <<< "$(window "$log" open)"
    read -r pc pi pd pw <<< "$(window "$log" pre-roll)"
    printf "%-9s %9s %8s %8s %8s | %9s %8s %8s %8s\n" "$pad" "$oc" "$oi" "$od" "$ow" "$pc" "$pi" "$pd" "$pw"
done
