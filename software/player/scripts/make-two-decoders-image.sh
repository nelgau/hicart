#!/usr/bin/env bash
#
# Build the SD image for the two-decoders ROM: build/test.img (the test card's) plus one test
# fixture, qmat.m1v: the hard clip (2016-05-01) with a different intra
# quantization matrix written into its sequence headers.
#
#   scripts/make-two-decoders-image.sh [sd.img] [out.img]
#
# Why: every clip on the test card carries the same intra matrix (videoconv64's
# "n64" one) and the default non-intra one, so two decoders taking turns
# would decode correctly even if each used the other's matrices. With the
# fixture, they can't: the RSP holds one pair of matrices for whoever sent
# them last. Its pictures are wrong by design (the coefficients were
# quantized for the other matrix) but deterministic, so a decoder that uses
# its own matrices reproduces them exactly. The media on the test card is not
# touched.
#
# The new matrix is the old one times 1.5 (the DC entry, which MPEG-1 doesn't
# use, is kept), in every sequence header of the clip.
#
# Needs mtools and python3. Deterministic (fixed contents and timestamps).

set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
IN="${1:-$ROOT/build/test.img}"
OUT="${2:-$ROOT/build/two-decoders.img}"
CLIP_NAME=vines/ntsc/2016-05-01.ixWOBgjwE76.m1v      # read from the image: only test.img comes from cards/

export TZ=UTC LC_ALL=C
export MTOOLS_SKIP_CHECK=1 MTOOLS_LOWER_CASE=0

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT

img="$work/td.img"
cp "$IN" "$img"
CLIP="$work/$(basename "$CLIP_NAME")"
mcopy -i "$IN" "::$CLIP_NAME" "$CLIP"

python3 -I - "$CLIP" "$work/qmat.m1v" <<'EOF'
import sys
data = bytearray(open(sys.argv[1], "rb").read())
# Sequence header, after its start code: 12+12+4+4+18+1+10+1 = 62 bits, then
# load_intra_quantizer_matrix (1 bit), then the matrix (64 bytes, zig-zag).
patched = 0
i = data.find(b"\x00\x00\x01\xb3")
while i >= 0:
    base = i + 4
    nbytes = 72                                   # 63 + 512 + 1 bits fit
    bits = list("".join(f"{b:08b}" for b in data[base:base + nbytes]))
    if bits[62] == "1":
        for k in range(1, 64):                    # entry 0 (DC) is unused
            p = 63 + 8 * k
            v = int("".join(bits[p:p + 8]), 2)
            nv = min(255, v * 3 // 2)
            bits[p:p + 8] = list(f"{nv:08b}")
        data[base:base + nbytes] = bytes(
            int("".join(bits[j:j + 8]), 2) for j in range(0, len(bits), 8))
        patched += 1
    i = data.find(b"\x00\x00\x01\xb3", i + 4)
assert patched > 0, "no sequence header with an intra matrix"
open(sys.argv[2], "wb").write(data)
print(f"[two-decoders-img] qmat.m1v: {patched} sequence headers patched")
EOF
touch -d @1371772800 "$work/qmat.m1v"
mcopy -i "$img" -m "$work/qmat.m1v" "::qmat.m1v"

mkdir -p "$(dirname "$OUT")"
mv "$img" "$OUT"
echo "[two-decoders-img] wrote $OUT"
