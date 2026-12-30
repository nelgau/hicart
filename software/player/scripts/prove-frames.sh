#!/usr/bin/env bash
#
# prove-frames.sh: the title's frames, proven the same (docs/TITLE.md, rule 7;
# "Step 5"). By a hash of the framebuffer itself, taken in the ROM (FRAME_HASH),
# since ares's pictures of the same frame vary a little from run to run.
#
#   scripts/prove-frames.sh [--base REF] [--frame N] [--moving] SCENE...
#       Each scene alone, the clock frozen, built from REF (master by default)
#       and from this tree: frame N's hash from each, the same or not.
#       --moving runs the clock from the frame count instead, 250 ms a frame,
#       and hashes 8 frames, 40 apart, from N: 70 seconds of the scene, so
#       what moves is proven too, at many points of its cycles (REF's title
#       must know FRAME_CLOCK_MS, from 2026-12-27 on).
#
#   scripts/prove-frames.sh --still SCENE SCENE
#       The two scenes in a build of their own, the clock frozen, the dissolve
#       between them held at all still and the still shown alone: it must be
#       the scene the change makes the still (the log says which), drawn
#       whole. Both ways round, as the order and the scenes' marks have it.
#
# SCENE is as make takes it: gallery/006c. Exits 1 if any differs. Needs the
# N64 toolchain ($N64_INST) and ares ($ARES), as software/scripts/ares-shot.sh
# does; REF's title must know FRAME_HASH (from 2026-12-26 on).

set -u
ROOT=$(git rev-parse --show-toplevel)
SHOT="$ROOT/software/scripts/ares-shot.sh"
WORK="$ROOT/.prove"
FRAME=120
BASE=master
STILL=0
MOVING=0
COUNT=1
EVERY=1

usage() { sed -n '/^#   scripts/,/^# SCENE/p' "$0" | sed 's/^# \{0,1\}//' >&2; exit 2; }
while [ $# -gt 0 ]; do
    case "$1" in
        --base) BASE=$2; shift 2 ;;
        --frame) FRAME=$2; shift 2 ;;
        --still) STILL=1; shift ;;
        --moving) MOVING=1; COUNT=8; EVERY=40; shift ;;
        -h|--help) usage ;;
        -*) usage ;;
        *) break ;;
    esac
done
[ $# -ge 1 ] || usage
[ $STILL = 0 ] || [ $# = 2 ] || usage
mkdir -p "$WORK"

# hash_of TREE NAME N MAKE_ARGS...: the ROM built in TREE with frame N
# hashed (COUNT frames, EVERY apart), run in ares until the last hash is in
# its log (longer each try: ares runs at its own pace here), printed, all of
# them in order.
hash_of() {
    local tree=$1 name=$2 n=$3; shift 3
    local out="$WORK/$name"
    rm -rf "${out:?}"; mkdir -p "$out"
    # A tree from before 12-28's dismantling has the title program, in
    # software/title; one from after, the player's title alone. Either is
    # built by the top's `make title`, which takes the same SCENE, SCENES
    # and CFLAGS_EXTRA; they differ in how they're cleaned and where the ROM
    # goes.
    local roms
    if [ -f "$tree/software/title/Makefile" ]; then
        make -C "$tree/software/title" clean >/dev/null 2>&1
        roms="$tree/software/title/title-*.z64"
    else
        make -C "$tree/software/player" title-clean >/dev/null 2>&1
        roms="$tree/software/player/build/hicart-title-alone-*.z64"
    fi
    local last=$((n + (COUNT - 1) * EVERY))
    if ! make -C "$tree" title "$@" \
        CFLAGS_EXTRA="$FLAGS -DFRAME_HASH=$n -DFRAME_HASH_COUNT=$COUNT -DFRAME_HASH_EVERY=$EVERY" > "$out/build.log" 2>&1; then
        echo "BUILD FAILED (see $out/build.log)"; return
    fi
    local rom
    # shellcheck disable=SC2086 # the glob, on purpose
    rom=$(ls -t $roms | head -1)
    cp "$rom" "$out/rom.z64"
    for at in 12 30 60 120; do
        "$SHOT" "$out/rom.z64" "$out/run" --at "$at" >/dev/null 2>&1
        if grep -q "^frame $last's hash" "$out/run/log.txt" 2>/dev/null; then
            grep -o "^frame [0-9]*'s hash: [0-9a-f]*" "$out/run/log.txt" | awk '{print $4}' | paste -sd' '
            return
        fi
    done
    echo "NO HASH (see $out/run/log.txt)"
}

# The base, REF, as a worktree inside the repo (so the toolchain's container
# sees it), its tiny3d this tree's when it's the same commit.
base_tree() {
    local tree="$WORK/base"
    git -C "$ROOT" worktree remove --force "$tree" >/dev/null 2>&1
    git -C "$ROOT" worktree add --detach -q "$tree" "$BASE" || exit 2
    if [ "$(git -C "$ROOT" rev-parse "$BASE:software/tiny3d")" = "$(git -C "$ROOT/software/tiny3d" rev-parse HEAD)" ]; then
        rmdir "$tree/software/tiny3d" && ln -s "$ROOT/software/tiny3d" "$tree/software/tiny3d"
    else
        git -C "$tree" submodule update --init -q software/tiny3d
    fi
    echo "$tree"
}

failed=0
if [ $STILL = 1 ]; then
    a=$1 b=$2
    # Frame 300: past the change (a second in), the still drawn, the dissolve held.
    FLAGS="-DFREEZE_MS=1234 -DSCENE_STEP_MS=1000 -DDISSOLVE_HOLD=100 -DSHOW_STILL"
    got=$(hash_of "$ROOT" still 300 SCENES="$a $b")
    # The scene's name, without its volume (rom:/) or .scene.
    which=$(sed -n 's/^the still: \(.*\/\)\{0,1\}\([a-z0-9-]*\).*/\2/p' "$WORK/still/run/log.txt" 2>/dev/null | head -1)
    scene=$(echo "$which" | sed 's/-/\//')
    FLAGS="-DFREEZE_MS=1234"
    want=$(hash_of "$ROOT" whole "$FRAME" SCENE="$scene")
    if [ "$got" = "$want" ]; then verdict="the same"; else verdict="DIFFERENT"; failed=1; fi
    echo "$a then $b: the still is $scene: $got; $scene drawn whole: $want: $verdict"
else
    tree=$(base_tree)
    if [ $MOVING = 1 ]; then FLAGS="-DFRAME_CLOCK_MS=250"; else FLAGS="-DFREEZE_MS=1234"; fi
    for scene in "$@"; do
        name=$(echo "$scene" | tr / -)
        b=$(hash_of "$tree" "base-$name" "$FRAME" SCENE="$scene")
        h=$(hash_of "$ROOT" "this-$name" "$FRAME" SCENE="$scene")
        if [ "$b" = "$h" ]; then verdict="the same"; else verdict="DIFFERENT"; failed=1; fi
        echo "$scene: $BASE $b, this tree $h: $verdict"
    done
    git -C "$ROOT" worktree remove --force "$tree" >/dev/null 2>&1
fi
exit $failed
