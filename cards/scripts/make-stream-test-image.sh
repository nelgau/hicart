#!/usr/bin/env bash
#
# Build the SD image for the stream-test ROM: cards/build/test.img plus frag.bin, a
# file deliberately split into several pieces on the card, so the stream's
# cluster map (src/stream/hi_stream.c) is tested on a fragmented file and not just
# on our (contiguous) media.
#
#   cards/scripts/make-stream-test-image.sh [sd.img] [out.img]
#
# Made with the test card, in the media container (it has mtools; the
# toolchain's doesn't), and kept in its fixture (cards/scripts/fixture.sh).
#
# How: write three 32 KiB files with a 32 KiB spacer after each, delete the
# three, then write frag.bin (5 clusters). FAT fills the holes first, so
# frag.bin lands in the three holes and then after the last spacer: 4 pieces.
# The script checks that, and fails otherwise.
#
# Needs mtools and python3. Deterministic (fixed contents and timestamps).

set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
IN="${1:-$ROOT/cards/build/test.img}"
OUT="${2:-$ROOT/cards/build/stream-test.img}"

export TZ=UTC LC_ALL=C
export MTOOLS_SKIP_CHECK=1 MTOOLS_LOWER_CASE=0

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT

img="$work/st.img"
cp "$IN" "$img"

python3 -I - "$work" <<'EOF'
import random, sys
w = sys.argv[1]
def write(name, size, seed):
    r = random.Random(seed)
    open(f"{w}/{name}", "wb").write(bytes(r.getrandbits(8) for _ in range(size)))
for i in range(3):
    write(f"hole{i}.bin", 32 * 1024, 100 + i)
    write(f"spacer{i}.bin", 32 * 1024, 200 + i)
write("frag.bin", 5 * 32 * 1024 - 1234, 1)    # 5 clusters, the last one partial
EOF
touch -d @1371772800 "$work"/*.bin

for i in 0 1 2; do
    mcopy -i "$img" -m "$work/hole$i.bin" "::hole$i.bin"
    mcopy -i "$img" -m "$work/spacer$i.bin" "::spacer$i.bin"
done
for i in 0 1 2; do
    mdel -i "$img" "::hole$i.bin"
done
# mtools allocates from FAT32's "next free cluster" hint (FSInfo), which
# points past the last file. Point it back at the start, so the search finds
# the holes, as a card's own allocator may after files are deleted.
python3 -I - "$img" <<'PY'
import struct, sys
f = open(sys.argv[1], "r+b")
f.seek(48); fsinfo = struct.unpack("<H", f.read(2))[0]    # FSInfo sector (BPB)
f.seek(fsinfo * 512 + 492); f.write(struct.pack("<I", 2))  # FSI_Nxt_Free
PY
mcopy -i "$img" -m "$work/frag.bin" "::frag.bin"

# frag.bin's cluster chain, as runs: must be 4 pieces.
chain=$(mshowfat -i "$img" ::frag.bin)
pieces=$(echo "$chain" | grep -o '<[^>]*>' | wc -l)
if [ "$pieces" -ne 4 ]; then
    echo "[stream-test-img] expected frag.bin in 4 pieces, got: $chain" >&2
    exit 1
fi

mkdir -p "$(dirname "$OUT")"
mv "$img" "$OUT"
echo "[stream-test-img] wrote $OUT (frag.bin: $chain)"
