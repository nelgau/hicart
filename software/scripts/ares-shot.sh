#!/usr/bin/env bash
#
# Pictures of a ROM running in ares, for Claude's workspace, where there's
# no screen (and no GPU: ares's RDP runs on Mesa's software Vulkan, which
# workspace-setup.sh installs). The ROM runs on a private Xvfb; at each
# time asked for, the N64's picture is saved as the VI puts it out, as a TV
# gets it, unsmoothed by ares: in ares that's 640x480 on NTSC whatever the
# framebuffer's size (a 320x240 frame comes out drawn twice as wide and as
# tall, through the VI's own filter). The console's log is kept beside the
# pictures.
#
#   software/scripts/ares-shot.sh ROM OUT_DIR --at 5,10,20 [--size 320x240]
#                                 [--region PAL] [--pak]
#
# Times are seconds after ares starts, by the clock, not exact frames: ares
# runs unpaced here, faster than a console. The pictures are OUT_DIR/at-5s.png
# and so on; the log is OUT_DIR/log.txt. --size says the picture's size;
# without it, it's guessed (ares-shot-crop.py), and a black screen is said
# to be black.
#
# What the cart shows is still checked on the bench, by Nelson's eyes; this
# is for seeing what's being made, while it's being made.

set -euo pipefail

usage() {
    echo "usage: $0 ROM OUT_DIR --at SECONDS[,SECONDS...] [--size WxH] [--region NTSC|PAL] [--pak]" >&2
    exit 2
}

[ $# -ge 2 ] || usage
ROM="$1"
OUT="$2"
shift 2

AT=""
SIZE=""
REGION=NTSC
PAK=false
while [ $# -gt 0 ]; do
    case "$1" in
        --at)       AT="$2"; shift 2 ;;
        --size)     SIZE="$2"; shift 2 ;;
        --region)   REGION="$2"; shift 2 ;;
        --pak)      PAK=true; shift ;;
        *)          usage ;;
    esac
done
[ -n "$AT" ] || usage
[ -f "$ROM" ] || { echo "no ROM at $ROM" >&2; exit 1; }

ARES="${ARES:-$HOME/ares148/build/ares}"
mkdir -p "$OUT"

# ares's window, around the N64's picture: its menu bar above, its status
# bar below (ares v148, GTK).
MENU_BAR=22
STATUS_BAR=24

# Our own display, the first free one from :90; everything we start is
# stopped by its PID when we're done, never by name.
display=90
while [ -e "/tmp/.X${display}-lock" ]; do display=$((display + 1)); done
DISPLAY=":$display"
export DISPLAY

XVFB_PID=""
ARES_PID=""
cleanup() {
    [ -n "$ARES_PID" ] && kill "$ARES_PID" 2>/dev/null || true
    [ -n "$XVFB_PID" ] && kill "$XVFB_PID" 2>/dev/null || true
}
trap cleanup EXIT

Xvfb "$DISPLAY" -screen 0 1280x960x24 >/dev/null 2>&1 &
XVFB_PID=$!
sleep 1

# No sound device here: without these, ares hangs at startup.
export SDL_AUDIODRIVER=dummy

"$ARES" --system "Nintendo 64" --no-file-prompt \
    --setting Audio/Driver=None \
    --setting Input/Defocus=Allow \
    --setting Nintendo64/ExpansionPak="$PAK" \
    --setting Boot/Prefer="$REGION" \
    --setting Video/Output=IntegerFixed --setting Video/FixedScale=1 \
    --setting Video/AspectCorrectionMode=None --setting Video/Shader=None \
    --setting Video/Quality=SD \
    "$ROM" > "$OUT/log.txt" 2>&1 &
ARES_PID=$!

# The window ares shows the game in: the largest of ares's windows (it's
# named after the game once one's loaded, and a 10x10 one shares its class).
# Nothing, if it isn't up yet.
window_geometry() {
    xwininfo -root -tree | grep '("ares" "Ares")' \
        | grep -oE '[0-9]+x[0-9]+\+[0-9]+\+[0-9]+' \
        | awk -Fx '{ split($2, r, "+"); print $1 * r[1], $0 }' \
        | sort -n | tail -1 | cut -d' ' -f2 || true
}

elapsed=0
for t in $(echo "$AT" | tr ',' ' '); do
    sleep $(( t - elapsed ))
    elapsed=$t

    geometry="$(window_geometry)"
    if [ -z "$geometry" ]; then
        echo "at ${t}s: no ares window (see $OUT/log.txt)" >&2
        continue
    fi

    # WxH+X+Y: the area between the bars, where ares centers the picture
    # at 1x, with black around it.
    read -r w h x y <<< "$(echo "$geometry" | tr 'x+' '  ')"
    view_h=$(( h - MENU_BAR - STATUS_BAR ))
    view_y=$(( y + MENU_BAR ))

    import -window root -crop "${w}x${view_h}+${x}+${view_y}" +repage "$OUT/view.png"
    if size="$(python3 "$(dirname "$0")/ares-shot-crop.py" "$OUT/view.png" "$OUT/at-${t}s.png" $SIZE)"; then
        echo "at ${t}s: $OUT/at-${t}s.png ($size)"
        rm "$OUT/view.png"
    else
        echo "at ${t}s: no picture found (see $OUT/view.png)" >&2
    fi
done
