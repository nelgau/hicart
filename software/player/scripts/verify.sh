#!/usr/bin/env bash
#
# The project's checks, in tiers by what a change can break. Each tier prints
# one screen, a line per check and then PASS or FAIL, and exits 1 on a
# failure. Each tier starts with tier 0.
#
#   scripts/verify.sh build     tier 0 (make verify), seconds: every ROM
#                               builds and the host tests pass. With
#                               BASE=<ref>, also: every ROM's code is the same
#                               bytes as BASE's.
#   scripts/verify.sh smoke     tier 1 (make verify-smoke), about a minute: in
#                               ares, the playback test (2 passes of the hard
#                               clip, NTSC and PAL), the rewind test (NTSC)
#                               and the sync-test ROM.
#   scripts/verify.sh full      tier 2 (make verify-full), a few minutes:
#                               everything in ares (10 passes of the hard clip
#                               NTSC and PAL, 2013 PAL, 2014-05-11 NTSC, the
#                               frame hash, the rewind test NTSC and PAL, the
#                               stream test, two decoders, the reopen test,
#                               the flip test, the front door test, the sync
#                               test).
#   scripts/verify.sh baseline smoke|full
#                               run a tier and record what its runs printed
#                               as the new baselines (tests/baselines/). Only
#                               after a change of behavior Nelson approved:
#                               the baselines are what the code promises.
#
# Which tier: 0 for refactors, moves, renames and comments (with BASE, the
# same bytes end the argument); 1 for ordinary changes; 2 for anything that
# touches timing: the sync, the decoder, the loop.
#
# The ares runs are compared with tests/baselines/ by scripts/verify_facts.py,
# which says what must match exactly and what may move, and by how much. A
# run that fails only on timing facts, in a test that takes a layout padding,
# runs again at two other layouts; if it passes at either, it's LAYOUT:
# printed, not counted as a failure (VINES, "A failure that moves with
# layout"). Everything a tier made (ROMs, logs, facts) is in
# build/verify/<tier>/.
#
# Environment:
#   LIBDRAGON_MAKE  how to run Makefile.libdragon (the Makefile passes its
#                   own; default: make -f Makefile.libdragon, which needs
#                   N64_INST)
#   ARES            the ares binary (default: ares)
#   HOST_CC         the host's C compiler, for the host tests (default: cc)
#   BASE            a commit to compare bytes with (tier 0)
#   ASSERTS         "out" builds both sides of the bytes comparison with the
#                   asserts compiled out (NDEBUG): for a rename inside an
#                   assert's condition, which an assert carries as text. The
#                   other half of that proof is the diff: that every changed
#                   line is only the rename (NOTES, "the pass on io, its
#                   names")
#   OBJCOPY         for BASE (default: $N64_INST/bin/mips64-elf-objcopy)
#   VERIFY_JOBS     ares runs at once (default: the number of cores)

set -uo pipefail
shopt -s nullglob

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

LIBDRAGON_MAKE="${LIBDRAGON_MAKE:-make -f Makefile.libdragon}"
export ARES="${ARES:-ares}"
HOST_CC="${HOST_CC:-cc}"
BASE="${BASE:-}"
ASSERTS="${ASSERTS:-}"
OBJCOPY="${OBJCOPY:-${N64_INST:-}/bin/mips64-elf-objcopy}"
JOBS="${VERIFY_JOBS:-$(getconf _NPROCESSORS_ONLN 2>/dev/null || echo 2)}"
FACTS="python3 scripts/verify_facts.py"

# --- What each tier runs --------------------------------------------------------
#
# A build: a name, then the Makefile.libdragon target and its options. Its ROM
# is build/hicart-<target>.z64, kept as build/verify/<tier>/<name>.z64.
BUILDS=(
    "hard-2x    playback HI_PASSES=2"
    "hard       playback"
    "2013       playback HI_CLIP=2013-06-21.huXPjbKqlra"
    "2014       playback HI_CLIP=2014-05-11.MgpLzxVK7WH"
    "hash       playback HI_FRAME_HASH=1"
    "stream     stream-test"
    "two-dec    two-decoders"
    "rewind     rewind"
    "reopen     reopen"
    "flip       flip"
    "front-door front-door"
    "sync       sync-test"
    "title      title-in-player"
)

# A run: a name (its baseline is tests/baselines/<name>.txt), what kind of
# log it prints (verify_facts.py), its build, the console's region, and how
# many seconds it may take before it counts as hung. Longest first, so the
# slow ones don't start last.
#
# The smoke tier's playback runs are "playback-short": two passes are too
# few frames for an A/V p95 to mean anything (verify_facts.py). The limits
# are the host's real time and only catch a hung run: two decoders took 382 s
# alone and up to 600 s beside another ares (2026-10-20), so it gets 900
# (its pairs now take three passes, not ten: about 180 s alone, 2026-10-23).
SMOKE_RUNS=(
    "playback-hard-2x-ntsc  playback-short  hard-2x  NTSC  300"
    "playback-hard-2x-pal   playback-short  hard-2x  PAL   300"
    "rewind-ntsc            rewind          rewind   NTSC  300"
    "sync-test              sync            sync     NTSC  300"
)
FULL_RUNS=(
    "two-decoders           two-decoders    two-dec  NTSC  900"
    "playback-2013-pal      playback        2013     PAL   300"
    "playback-2014-ntsc     playback        2014     NTSC  300"
    "playback-hard-ntsc     playback        hard     NTSC  300"
    "playback-hard-pal      playback        hard     PAL   300"
    "playback-hash-ntsc     playback        hash     NTSC  300"
    "rewind-ntsc            rewind          rewind   NTSC  300"
    "rewind-pal             rewind          rewind   PAL   300"
    "stream-test            stream          stream   NTSC  300"
    "reopen-ntsc            reopen          reopen   NTSC  300"
    "flip-ntsc              flip            flip     NTSC  300"
    "front-door-ntsc        front-door      front-door NTSC 300"
    "title-in-player-ntsc   title-in-player title    NTSC  400"
    "sync-test              sync            sync     NTSC  300"
)

# Building with __LINE__ and __FILE__ neutralized, for comparing bytes: an
# assert names its file and line, so without this a comment above it, or a
# moved file, would change the code's bytes. (__func__ stands in for the
# file: it's a string wherever an assert can be.) And it names its function:
# a renamed function would change the bytes too, so __func__ is made the
# empty string (since 12-28, the title's render rename; macro-defining
# __func__ works, GCC's being an identifier, not a keyword).
# Given to make as arguments, not through the environment: the libdragon
# CLI's container doesn't see this shell's environment (n64.mk only adds to
# CFLAGS, so these stay). One word each, as LIBDRAGON_MAKE is split.
NEUTRAL_CFLAGS="--eval=CFLAGS+=-Wno-builtin-macro-redefined --eval=CFLAGS+=-D__LINE__=0 --eval=CFLAGS+=-D__FILE__=__func__ --eval=CFLAGS+=-D__func__=\\\"\\\""
# And an assert carries its condition as text (#expr), which neutralizing
# can't reach: with ASSERTS=out, both sides are built without asserts.
case "$ASSERTS" in
    "") ;;
    out) NEUTRAL_CFLAGS="--eval=CFLAGS+=-DNDEBUG $NEUTRAL_CFLAGS" ;;
    *) echo "verify: ASSERTS is out or unset, not $ASSERTS"; exit 2 ;;
esac

# --- Printing ----------------------------------------------------------------

FAILURES=0
LAYOUTS=0
START=$SECONDS

# One check's line: its name, PASS, FAIL or LAYOUT, and a note. Any detail
# lines follow it, indented, from the caller.
report() {      # name verdict [note]
    printf "  %-28s %s\n" "$1" "$2${3:+  $3}"
    case "$2" in
        FAIL)   FAILURES=$((FAILURES + 1)) ;;
        LAYOUT) LAYOUTS=$((LAYOUTS + 1)) ;;
    esac
}

finish() {      # tier
    local took=$((SECONDS - START)) layouts=
    [ "$LAYOUTS" -gt 0 ] && layouts=", $LAYOUTS layout"
    if [ "$FAILURES" -eq 0 ]; then
        echo "verify $1: PASS${layouts:+ (${layouts#, })} in ${took} s"
        exit 0
    fi
    echo "verify $1: FAIL ($FAILURES$layouts) in ${took} s; logs in build/verify/$1/"
    exit 1
}

# --- Tier 0 -------------------------------------------------------------------

build_roms() {
    local t=$SECONDS
    if $LIBDRAGON_MAKE roms > "$OUT/build.txt" 2>&1; then
        report "every ROM builds" PASS "$((SECONDS - t)) s"
    else
        report "every ROM builds" FAIL "see $OUT/build.txt"
        grep -E "error|Error" "$OUT/build.txt" | head -5 | sed 's/^/    /'
    fi
}

host_tests() {
    if make --no-print-directory -s sync-test-host HOST_CC="$HOST_CC" > "$OUT/host.txt" 2>&1; then
        report "host sync test" PASS
    else
        report "host sync test" FAIL "see $OUT/host.txt"
    fi
    if make --no-print-directory -s io-test-host HOST_CC="$HOST_CC" > "$OUT/host-io.txt" 2>&1; then
        report "host I/O test" PASS
    else
        report "host I/O test" FAIL "see $OUT/host-io.txt"
    fi
    if make --no-print-directory -s fat32-test-host HOST_CC="$HOST_CC" > "$OUT/host-fat32.txt" 2>&1; then
        report "host FAT32 test" PASS
    else
        report "host FAT32 test" FAIL "see $OUT/host-fat32.txt"
    fi
    if make --no-print-directory -s card-file-test-host HOST_CC="$HOST_CC" > "$OUT/host-card-file.txt" 2>&1; then
        report "host card file test" PASS
    else
        report "host card file test" FAIL "see $OUT/host-card-file.txt"
    fi
    if make --no-print-directory -s file-test-host HOST_CC="$HOST_CC" > "$OUT/host-file.txt" 2>&1; then
        report "host door test" PASS
    else
        report "host door test" FAIL "see $OUT/host-file.txt"
    fi
}

# The tree to build for one side of the bytes comparison: BASE, checked out,
# or the working tree as it is (uncommitted changes too), copied.
checkout_side() {   # side dir
    if [ "$1" = base ]; then
        git worktree add --detach -f "$2" "$BASE" > /dev/null 2>&1
        # Not its own libdragon project: without software/.libdragon the
        # libdragon CLI looks up from the side's folder and finds this
        # tree's, and builds in its container (with one, it would make a new
        # container, with no libdragon in it).
        rm -rf "${2:?}/software/.libdragon"
        # Tiny3D, a submodule, comes empty in a worktree: this tree's, copied,
        # when BASE has the same commit of it; else checked out.
        local repo; repo="$(git rev-parse --show-toplevel)"
        if [ -d "$2/software/tiny3d" ]; then
            if [ "$(git rev-parse "$BASE:software/tiny3d" 2>/dev/null)" = \
                 "$(git -C "$repo/software/tiny3d" rev-parse HEAD 2>/dev/null)" ]; then
                rmdir "$2/software/tiny3d" && cp -a "$repo/software/tiny3d" "$2/software/tiny3d"
            else
                git -C "$2" submodule update --init -q software/tiny3d
            fi
        fi
    else
        # The whole repo, as BASE's checkout is, since the player builds from
        # beyond its folder (software/tiny3d, and the title's inputs); all
        # but the submodules it doesn't read (libdragon is the toolchain's),
        # and software/.libdragon, as BASE's side above.
        local top; top="$(git rev-parse --show-toplevel)"
        mkdir -p "$2"
        git -C "$top" ls-files -z -co --exclude-standard \
            | grep -zvE '^(software/libdragon|hardware/lib/nelgau-kicad-lib|software/\.libdragon(/.*)?)$' \
            | tar -C "$top" --null -T - -cf - | tar -xf - -C "$2"
    fi
}

# What a side's ROMs are built from that isn't in git: the card images,
# this tree's (made before the checks: the Makefile's test-inputs), since
# only the ROMs' code is compared, not their cards; and, from 12-28 on,
# the title's scenes and lettering, made by the side's own Makefile, since
# the lettering is compiled in. Without them most ROMs don't build.
give_inputs() {     # side's player dir
    mkdir -p "$1/build"
    cp build/*.img "$1/build/" 2>/dev/null
    if make --no-print-directory -C "$1" -n title-inputs > /dev/null 2>&1; then
        make --no-print-directory -C "$1" title-inputs > "$1/build/title-inputs.txt" 2>&1
    fi
}

# Every ROM's code, as loaded (objcopy -O binary of its ELF), for one side.
# An older tree may not know `roms`; then its ROMs one by one.
build_side() {      # dir out
    # A tree from after the restructure (11-02) has the program in software/,
    # and one from after the move into hicart (12-06) in software/player/.
    local dir="$1"
    [ -d "$1/software/src" ] && dir="$1/software"
    [ -d "$1/software/player/src" ] && dir="$1/software/player"
    give_inputs "$dir"
    # The side's ROMs, all of them: if `roms` fails, the side is marked
    # (a .failed file), and same_bytes fails rather than compare fewer.
    rm -f "$2.failed"
    (cd "$dir" && { $LIBDRAGON_MAKE $NEUTRAL_CFLAGS roms \
        || { touch "$2.failed"; $LIBDRAGON_MAKE $NEUTRAL_CFLAGS -k all fake stream-test two-decoders sync-test; }; } \
        > "$2.build.txt" 2>&1)
    # Each ROM's code, from inside the side's folder, by relative paths (the
    # container's objcopy sees only the project), then brought out.
    mkdir -p "$2"
    (cd "$dir" && find build -name 'hicart*.elf' | while read -r elf; do
        $OBJCOPY -O binary "$elf" "${elf%.elf}.code" < /dev/null >> "$2.build.txt" 2>&1
    done)
    find "$dir/build" -name 'hicart*.code' | while read -r code; do
        mv "$code" "$2/$(basename "$code" .code).bin"
    done
}

same_bytes() {
    local dir="$ROOT/$OUT/same-bytes" t=$SECONDS
    rm -rf "$dir"
    git worktree prune
    mkdir -p "$dir"
    checkout_side base "$dir/base"
    checkout_side head "$dir/head"
    build_side "$dir/base" "$dir/base-code"
    build_side "$dir/head" "$dir/head-code"
    git worktree remove --force "$dir/base" > /dev/null 2>&1

    local same=0 differ=() only_head=() only_base=()
    for f in "$dir"/head-code/*.bin; do
        local rom; rom=$(basename "$f" .bin)
        if [ ! -f "$dir/base-code/$rom.bin" ]; then
            only_head+=("$rom")
        elif cmp -s "$f" "$dir/base-code/$rom.bin"; then
            same=$((same + 1))
        else
            differ+=("$rom ($(cmp -l "$f" "$dir/base-code/$rom.bin" 2>/dev/null | wc -l | tr -d ' ') bytes)")
        fi
    done
    for f in "$dir"/base-code/*.bin; do
        [ -f "$dir/head-code/$(basename "$f")" ] || only_base+=("$(basename "$f" .bin)")
    done

    # The same means every ROM on both sides, each built: a ROM on one side
    # only, or a side whose ROMs didn't all build, is a failure, as a ROM
    # that differs is (until 12-28 a side's failed ROMs were left out
    # quietly, and the check passed on 3 of 14).
    local note="$same the same"
    [ ${#only_head[@]} -gt 0 ] && note+="; only in this tree: ${only_head[*]}"
    [ ${#only_base[@]} -gt 0 ] && note+="; only in $BASE: ${only_base[*]}"
    local unbuilt=()
    [ -f "$dir/base-code.failed" ] && unbuilt+=("$BASE's (see $dir/base-code.build.txt)")
    [ -f "$dir/head-code.failed" ] && unbuilt+=("this tree's (see $dir/head-code.build.txt)")
    if [ ${#differ[@]} -eq 0 ] && [ "$same" -gt 0 ] && [ ${#only_head[@]} -eq 0 ] \
        && [ ${#only_base[@]} -eq 0 ] && [ ${#unbuilt[@]} -eq 0 ]; then
        report "same bytes as $BASE" PASS "$note, $((SECONDS - t)) s"
    else
        report "same bytes as $BASE" FAIL "$note"
        for d in "${differ[@]}"; do
            echo "    differs: $d"
        done
        for u in ${unbuilt[@]+"${unbuilt[@]}"}; do
            echo "    not every ROM built: $u"
        done
    fi
}

tier0() {
    build_roms
    host_tests
    if [ -n "$BASE" ]; then
        same_bytes
    fi
}

# --- The ares runs ------------------------------------------------------------

# A build's target and options, from BUILDS.
build_spec() {      # build-name
    local b name spec
    for b in "${BUILDS[@]}"; do
        read -r name spec <<< "$b"
        if [ "$name" = "$1" ]; then
            echo "$spec"
            return
        fi
    done
}

# Build each ROM the runs need, once, and keep a copy under its build's name.
# Then build the defaults again, so build/ is left as a plain build makes it.
build_run_roms() {  # runs...
    local built=" " r name kind build region timeout target options
    for r in "$@"; do
        read -r name kind build region timeout <<< "$r"
        case "$built" in *" $build "*) continue ;; esac
        read -r target options <<< "$(build_spec "$build")"
        if ! $LIBDRAGON_MAKE "$target" $options > "$OUT/build-$build.txt" 2>&1; then
            report "build $build" FAIL "see $OUT/build-$build.txt"
            continue
        fi
        cp "build/hicart-$target.z64" "$OUT/$build.z64"
        built+="$build "
    done
    $LIBDRAGON_MAKE roms > /dev/null 2>&1
}

# On Linux with no display, one private X server for every run (ares opens a
# window). A server that died without cleaning up leaves its lock behind;
# with no server running, the lock is stale.
XVFB_PID=
start_x() {
    if [ "$(uname -s)" != Linux ] || [ -n "${DISPLAY:-}" ]; then
        return
    fi
    local n=97
    if ! pgrep -f "Xvfb :$n" > /dev/null; then
        rm -f "/tmp/.X$n-lock" "/tmp/.X11-unix/X$n"
        Xvfb ":$n" -screen 0 1280x960x24 > /dev/null 2>&1 &
        XVFB_PID=$!
        sleep 1
    fi
    export DISPLAY=":$n"
}
stop_x() {
    if [ -n "$XVFB_PID" ]; then
        kill "$XVFB_PID" 2> /dev/null
        wait "$XVFB_PID" 2> /dev/null
    fi
}
trap stop_x EXIT

# One run in ares; what it printed is in <name>.log, how long it took in
# <name>.seconds.
# (ares boots NTSC unless told otherwise.)
run_one() {         # name build region timeout
    local t=$SECONDS region=$3
    [ "$region" = NTSC ] && region=
    ARES_REGION="$region" ARES_LOG="$OUT/$1.log" ARES_TIMEOUT="$4" \
        scripts/ares-test.sh "$OUT/$2.z64" > "$OUT/$1.ares-test.txt" 2>&1
    echo $((SECONDS - t)) > "$OUT/$1.seconds"
}

# Every run, JOBS at a time. (Waiting on the runs by pid: the X server is
# a background job too, and never ends.)
running() {         # pids...
    local pid n=0
    for pid in "$@"; do
        kill -0 "$pid" 2> /dev/null && n=$((n + 1))
    done
    echo $n
}
run_all() {         # runs...
    local r name kind build region timeout pids=()
    for r in "$@"; do
        read -r name kind build region timeout <<< "$r"
        [ -f "$OUT/$build.z64" ] || continue        # its build failed
        while [ "$(running "${pids[@]}")" -ge "$JOBS" ]; do
            sleep 1
        done
        run_one "$name" "$build" "$region" "$timeout" &
        pids+=($!)
    done
    wait "${pids[@]}"
}

# One run's facts against its baseline, into <name>.result: the verdict
# (PASS, FAIL, or TIMING: only timing facts failed) and a note on the first
# line, then a line per broken rule. A padded run is compared with the
# baseline of the run it repeats.
compare_one() {     # name kind baseline-name
    if [ ! -f "$OUT/$1.log" ]; then
        echo "FAIL didn't run" > "$OUT/$1.result"
        return
    fi
    $FACTS facts "$2" "$OUT/$1.log" > "$OUT/$1.facts"
    if [ ! -f "tests/baselines/$3.txt" ]; then
        echo "FAIL no baseline (tests/baselines/$3.txt)" > "$OUT/$1.result"
        return
    fi
    $FACTS compare "tests/baselines/$3.txt" "$OUT/$1.facts" > "$OUT/$1.result"
}

# The layouts a timing failure is tried at (VINES, "A failure that moves
# with layout"): a name, then the padding. Each is half the data cache's
# 8 KB period away from the plain build, once in the code (the code, the
# decoder's tables and the data move) and once in bss (bss and the heap).
LAYOUT_PADDINGS=(
    "text  HI_PAD_TEXT=4096"
    "bss   HI_PAD_BSS=4096"
)

# Each run that only timing facts failed, in a test that takes a padding
# (playback, rewind), again at each layout: <name>-<layout>.result. What
# that cost goes in LAYOUT_COST, if anything ran.
LAYOUT_COST=
layout_runs() {     # runs...
    local t=$SECONDS r name kind build region timeout target options l lname padding verdict padded=()
    for r in "$@"; do
        read -r name kind build region timeout <<< "$r"
        read -r verdict _ < "$OUT/$name.result"
        [ "$verdict" = TIMING ] || continue
        read -r target options <<< "$(build_spec "$build")"
        case "$target" in
            playback|rewind) ;;
            *) continue ;;
        esac
        for l in "${LAYOUT_PADDINGS[@]}"; do
            read -r lname padding <<< "$l"
            if [ ! -f "$OUT/$build-$lname.z64" ] \
                && $LIBDRAGON_MAKE "$target" $options "$padding" > "$OUT/build-$build-$lname.txt" 2>&1; then
                cp "build/hicart-$target.z64" "$OUT/$build-$lname.z64"
            fi
            padded+=("$name-$lname $kind $build-$lname $region $timeout")
        done
    done
    [ ${#padded[@]} -gt 0 ] || return
    $LIBDRAGON_MAKE roms > /dev/null 2>&1
    run_all "${padded[@]}"
    for r in "${padded[@]}"; do
        read -r name kind build region timeout <<< "$r"
        compare_one "$name" "$kind" "${name%-*}"
    done
    LAYOUT_COST="layout checks: ${#padded[@]} padded runs, $((SECONDS - t)) s"
}

# Each run's line. A TIMING run is LAYOUT if it passed at another layout,
# FAIL if it failed at every one (or couldn't be tried); a line for each
# layout it was tried at follows its own, in the same shape: the verdict
# (FAIL for TIMING: the word stays internal), the seconds, and why.
report_runs() {     # runs...
    local r name kind build region timeout verdict note l lname padding v why passed
    for r in "$@"; do
        read -r name kind build region timeout <<< "$r"
        read -r verdict note <<< "$(head -1 "$OUT/$name.result")"
        [ -f "$OUT/$name.seconds" ] && note="$(cat "$OUT/$name.seconds") s${note:+; $note}"
        if [ "$verdict" = TIMING ]; then
            passed=0
            for l in "${LAYOUT_PADDINGS[@]}"; do
                read -r lname padding <<< "$l"
                [ -f "$OUT/$name-$lname.result" ] || continue
                read -r v _ < "$OUT/$name-$lname.result"
                [ "$v" = PASS ] && passed=1
            done
            if [ "$passed" = 1 ]; then verdict=LAYOUT; else verdict=FAIL; fi
        fi
        report "$name" "$verdict" "$note"
        tail -n +2 "$OUT/$name.result"
        for l in "${LAYOUT_PADDINGS[@]}"; do
            read -r lname padding <<< "$l"
            [ -f "$OUT/$name-$lname.result" ] || continue
            read -r v why < "$OUT/$name-$lname.result"
            [ "$v" = TIMING ] && v=FAIL
            # A failure's reasons are its lines after the first.
            [ "$v" = FAIL ] && why="${why:+$why; }$(tail -n +2 "$OUT/$name-$lname.result" | sed 's/^ *//' | paste -sd ';' - | sed 's/;/; /g')"
            why="$(cat "$OUT/$name-$lname.seconds" 2> /dev/null || echo "?") s${why:+; $why}"
            printf "    %-26s %s\n" "with $padding" "$v  $why"
        done
    done
}

check_runs() {      # runs...
    local r name kind build region timeout
    for r in "$@"; do
        read -r name kind build region timeout <<< "$r"
        compare_one "$name" "$kind" "$name"
    done
    layout_runs "$@"
    report_runs "$@"
    [ -z "$LAYOUT_COST" ] || echo "  ($LAYOUT_COST)"
}

# Record each run's facts as its baseline, if it finished.
record_runs() {     # runs...
    local r name kind build region timeout
    for r in "$@"; do
        read -r name kind build region timeout <<< "$r"
        if ! grep -q '^DONE' "$OUT/$name.log" 2> /dev/null; then
            report "$name" FAIL "didn't finish; baseline not recorded"
            continue
        fi
        $FACTS facts "$kind" "$OUT/$name.log" > "$OUT/$name.facts"
        local baseline="tests/baselines/$name.txt" note=new
        if [ -f "$baseline" ]; then
            if cmp -s "$OUT/$name.facts" "$baseline"; then note=unchanged; else note=changed; fi
        fi
        cp "$OUT/$name.facts" "$baseline"
        report "$name" PASS "recorded ($note)"
    done
}

ares_tier() {       # check|record runs...
    local mode=$1; shift
    build_run_roms "$@"
    start_x
    run_all "$@"
    if [ "$mode" = record ]; then
        record_runs "$@"
    else
        check_runs "$@"
    fi
}

# --- The tiers ------------------------------------------------------------------

tier=${1:-build}
case "$tier" in
    build)
        OUT=build/verify/build; rm -rf "$OUT"; mkdir -p "$OUT"
        echo "verify build (tier 0)${BASE:+, against $BASE}${ASSERTS:+, asserts $ASSERTS}"
        tier0
        finish build
        ;;
    smoke|full)
        OUT=build/verify/$tier; rm -rf "$OUT"; mkdir -p "$OUT"
        if [ "$tier" = smoke ]; then runs=("${SMOKE_RUNS[@]}"); else runs=("${FULL_RUNS[@]}"); fi
        echo "verify $tier: ${#runs[@]} runs in ares, $JOBS at a time"
        tier0
        ares_tier check "${runs[@]}"
        finish "$tier"
        ;;
    baseline)
        what=${2:-}
        case "$what" in
            smoke) runs=("${SMOKE_RUNS[@]}") ;;
            full)  runs=("${FULL_RUNS[@]}") ;;
            *) echo "usage: scripts/verify.sh baseline smoke|full" >&2; exit 2 ;;
        esac
        OUT=build/verify/baseline-$what; rm -rf "$OUT"; mkdir -p "$OUT" tests/baselines
        echo "verify baseline $what: recording tests/baselines/ from ${#runs[@]} runs"
        tier0
        ares_tier record "${runs[@]}"
        finish "baseline-$what"
        ;;
    *)
        echo "usage: scripts/verify.sh build|smoke|full|baseline smoke|full" >&2
        exit 2
        ;;
esac
