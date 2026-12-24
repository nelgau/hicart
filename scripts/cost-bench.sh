#!/bin/sh
# The cost bench: what the RDP spends on triangles, pixels, textures, glass
# and fog, measured on the cart, one test scene at a time
# (software/title/cost/scenes.py makes them; cost/fit.py reads the logs).
#
#     scripts/cost-bench.sh              all of them
#     scripts/cost-bench.sh fill_4 ...   only these
#
# Builds every scene's title first (each with the short bench, started by
# itself: BENCH_COST, BENCH_START_MS), so a build error shows before the
# cart is touched. Its build folders are its own (build/cost-*), always
# built with those flags: a flag changed doesn't rebuild what's built, so
# the bench's are never mixed with the title's. Then, for each: flashes it, runs it, and keeps the
# console's log in software/title/build/cost/logs/, until the bench says
# it's done. Through the top Makefile's own targets, as anything that
# touches the cart must be. At the end, the fit, kept in
# software/title/build/cost/fit.txt beside the logs.
set -u
cd "$(dirname "$0")/.."

OUT=software/title/build/cost
python3 software/title/cost/scenes.py "$OUT" || exit 1
NAMES="${*:-$(cat "$OUT/names.txt")}"
COUNT=$(echo $NAMES | wc -w | tr -d ' ')
FLAGS="-DBENCH_COST -DBENCH_START_MS=6000"

n=0
for name in $NAMES; do
    n=$((n + 1))
    echo "== building $n of $COUNT: $name"
    make title SCENES_DIR=build SCENE="cost/$name" CFLAGS_EXTRA="$FLAGS" >/dev/null || exit 1
done

mkdir -p "$OUT/logs"
n=0
for name in $NAMES; do
    n=$((n + 1))
    echo "== running $n of $COUNT: $name"
    rm -f "$OUT/logs/$name.log"
    make run-testrom TESTROM="software/title/title-cost-$name.z64" >/dev/null || exit 1
    make log LOG_ARGS="--until 'experiments: done' --seconds 60 --save $OUT/logs/$name.log" \
        || echo "   (no 'experiments: done' from $name: its log is kept as it is)"
done

# numpy and Pillow, for the fit only, through uv (as make log runs).
uv run --no-project --with numpy --with pillow python software/title/cost/fit.py "$OUT" | tee "$OUT/fit.txt"
