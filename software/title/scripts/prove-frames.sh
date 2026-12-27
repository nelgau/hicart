#!/usr/bin/env bash
#
# prove-frames.sh: the title's frames, proven the same (docs/TITLE.md, rule 7;
# "Step 5"). By a hash of the framebuffer itself, taken in the ROM (FRAME_HASH),
# since ares's pictures of the same frame vary a little from run to run.
#
#   scripts/prove-frames.sh [--base REF] [--frame N] SCENE...
#       Each scene alone, the clock frozen, built from REF (master by default)
#       and from this tree: frame N's hash from each, the same or not.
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

usage() { sed -n '/^#   scripts/,/^# SCENE/p' "$0" | sed 's/^# \{0,1\}//' >&2; exit 2; }
while [ $# -gt 0 ]; do
    case "$1" in
        --base) BASE=$2; shift 2 ;;
        --frame) FRAME=$2; shift 2 ;;
        --still) STILL=1; shift ;;
        -h|--help) usage ;;
        -*) usage ;;
        *) break ;;
    esac
done
[ $# -ge 1 ] || usage
[ $STILL = 0 ] || [ $# = 2 ] || usage
mkdir -p "$WORK"

# hash_of TREE NAME N MAKE_ARGS...: the ROM built in TREE with frame N
# hashed, run in ares until the hash is in its log (longer each try: ares
# runs at its own pace here), printed.
hash_of() {
    local tree=$1 name=$2 n=$3; shift 3
    local out="$WORK/$name"
    rm -rf "$out"; mkdir -p "$out"
    make -C "$tree/software/title" clean >/dev/null 2>&1
    if ! make -C "$tree" title "$@" CFLAGS_EXTRA="$FLAGS -DFRAME_HASH=$n" > "$out/build.log" 2>&1; then
        echo "BUILD FAILED (see $out/build.log)"; return
    fi
    local rom
    rom=$(ls -t "$tree"/software/title/title-*.z64 | head -1)
    cp "$rom" "$out/rom.z64"
    for at in 12 30 60; do
        "$SHOT" "$out/rom.z64" "$out/run" --at "$at" >/dev/null 2>&1
        if grep -q "^frame $n's hash" "$out/run/log.txt" 2>/dev/null; then
            grep -o "^frame $n's hash: [0-9a-f]*" "$out/run/log.txt" | awk '{print $4}'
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
    which=$(grep -o "^the still: [a-z0-9-]*" "$WORK/still/run/log.txt" 2>/dev/null | head -1 | awk '{print $3}')
    scene=$(echo "$which" | sed 's/-/\//')
    FLAGS="-DFREEZE_MS=1234"
    want=$(hash_of "$ROOT" whole "$FRAME" SCENE="$scene")
    if [ "$got" = "$want" ]; then verdict="the same"; else verdict="DIFFERENT"; failed=1; fi
    echo "$a then $b: the still is $scene: $got; $scene drawn whole: $want: $verdict"
else
    tree=$(base_tree)
    FLAGS="-DFREEZE_MS=1234"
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
