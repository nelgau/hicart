#!/usr/bin/env bash
#
# Run a ROM in ares until it prints DONE, then print its frame-log summary.
#
#   scripts/ares-test.sh [rom.z64]        (default: build/hicart-playback.z64)
#
# Environment:
#   ARES          ares binary (default: ares)
#   ARES_TIMEOUT  seconds to wait for DONE (default: 300; 10 loops take ~90 s)
#   ARES_LOG      where to keep ares's output (default: build/ares-<rom>.log)
#   ARES_EXPANSION_PAK  1 to emulate the 8 MB Expansion Pak (default: 0, a
#                 stock 4 MB console, which is what the player must fit in)
#   ARES_REGION   PAL to boot the ROM as a PAL console (50 Hz), like Alex's
#                 (default: NTSC). Our ROMs are region free, so ares's boot
#                 preference picks the console.
#   ARES_HOMEBREW 1 to run ares in homebrew mode, which turns on the
#                 emulator extensions (libdragon's emux.h: the profiler the
#                 layout sweep reads; default: 0)
#
# Every run passes every setting it depends on, defaults included: ares saves
# a --setting into its settings file, so one left out would be whatever the
# last run used (a PAL run left later "NTSC" runs booting as PAL).
#   ARES_REALTIME 1 to keep ares paced to real time by its audio output
#                 (default: 0, run as fast as the host allows; results are
#                 identical, since the ROM only sees emulated time)
#
# The ROM's debug output (debug_init_emulog) shows up on ares's stdout, which
# is what we watch. On Linux with no DISPLAY, a private Xvfb is started so
# this runs headless; elsewhere the ares window opens normally.
#
# Exit status: 0 if DONE was seen, 1 on timeout, assertion or crash.

set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
ROM="${1:-$ROOT/build/hicart-playback.z64}"
ARES="${ARES:-ares}"
TIMEOUT="${ARES_TIMEOUT:-300}"
LOG="${ARES_LOG:-$ROOT/build/ares-$(basename "$ROM" .z64).log}"

if [ ! -f "$ROM" ]; then
    echo "[ares-test] no such ROM: $ROM" >&2
    exit 1
fi
mkdir -p "$(dirname "$LOG")"

XVFB_PID=
ARES_PID=
cleanup() {
    for pid in $ARES_PID $XVFB_PID; do
        kill "$pid" 2>/dev/null || true
        wait "$pid" 2>/dev/null || true
    done
}
trap cleanup EXIT

# Headless Linux: bring our own X server, and keep audio off the host.
if [ "$(uname -s)" = Linux ] && [ -z "${DISPLAY:-}" ]; then
    display=:99
    if ! pgrep -f "Xvfb $display" >/dev/null; then
        Xvfb "$display" -screen 0 1280x960x24 >/dev/null 2>&1 &
        XVFB_PID=$!
        sleep 1
    fi
    export DISPLAY=$display
fi

# Keep audio off the host on Linux, even with a display already set: on a
# machine without a sound device ares otherwise hangs at startup in ALSA.
if [ "$(uname -s)" = Linux ]; then
    export SDL_AUDIODRIVER="${SDL_AUDIODRIVER:-dummy}"
fi

echo "[ares-test] $(basename "$ROM"), log: $LOG"
if [ "${ARES_EXPANSION_PAK:-0}" = 1 ]; then pak=true; else pak=false; fi
# ares paces itself to its audio output by default. Emulated time doesn't
# depend on it, so the test runs unpaced (2026-10-16: 80 s -> 59 s for 10
# loops, same frame log).
blocking=false
if [ "${ARES_REALTIME:-0}" = 1 ]; then
    blocking=true
fi
if [ "${ARES_HOMEBREW:-0}" = 1 ]; then homebrew=true; else homebrew=false; fi
region="${ARES_REGION:-NTSC}"

# On Linux, a run that isn't paced to real time has no sound at all: ares's
# default there is PulseAudio, and with no sound server (Claude's workspace,
# headless) the emulation never starts (11-02: the ROM printed nothing, every
# run timed out). Only on Linux: ares keeps a --setting in its settings
# file, and on the Mac that would silence `make emulate` afterwards.
audio=()
if [ "$(uname -s)" = Linux ] && [ "$blocking" = false ]; then
    audio=(--setting Audio/Driver=None)
fi

# Empty the log before ares starts: the shell opens it for ares only once the
# background job runs, and until then the loop below would find the last
# run's DONE in it.
: > "$LOG"
"$ARES" --system "Nintendo 64" --no-file-prompt --setting Input/Defocus=Allow \
    --setting Nintendo64/ExpansionPak=$pak --setting Audio/Blocking=$blocking \
    --setting "Boot/Prefer=$region" --setting General/HomebrewMode=$homebrew "${audio[@]}" \
    "$ROM" > "$LOG" 2>&1 &
ARES_PID=$!

status=1
start=$SECONDS
while :; do
    if grep -q '^DONE' "$LOG"; then
        status=0
        break
    fi
    if grep -q 'ASSERTION FAILED\|^Backtrace:' "$LOG"; then
        echo "[ares-test] ROM crashed or asserted:" >&2
        grep -A20 'ASSERTION FAILED\|^Backtrace:' "$LOG" | head -40 >&2
        break
    fi
    if ! kill -0 "$ARES_PID" 2>/dev/null; then
        echo "[ares-test] ares exited before DONE" >&2
        tail -20 "$LOG" >&2
        break
    fi
    if [ $((SECONDS - start)) -ge "$TIMEOUT" ]; then
        echo "[ares-test] timed out after ${TIMEOUT}s waiting for DONE" >&2
        break
    fi
    sleep 1
done

echo "[ares-test] $((SECONDS - start)) s"
# The summary: long holds (L<loop> f<frame> held <vblanks>), totals, histogram,
# and in fake-SD builds what the simulated card saw.
grep -E '^(L[0-9]+ f[0-9]+ +held |n=[0-9]+ loops=|held 0:|fake SD: )' "$LOG" || true
exit $status
