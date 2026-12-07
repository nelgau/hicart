#!/usr/bin/env bash
#
# Build the fake SD card for emulator builds: a FAT32 image holding every
# file in cards/build/test/, written to cards/build/test.img. Byte-identical on every
# machine (fixed volume ID, fixed timestamps, fixed file order).
#
# Called by cards/scripts/encode-media.sh (`make card-<name>`), which records its
# hash in the card's manifest. Needs mtools and dosfstools. Can also be run
# alone.
#
# Only the ares ROMs (Makefile.libdragon) append the image; on the cart, the
# same files are on the real card.
#
# Layout. FatFs reads at most one cluster per disk_read() call, so cluster
# size sets how many sectors each SD read asks for, which dominates SD
# timing. We use what a typical SDHC card ships with: FAT32, 32 KiB clusters
# (64 sectors, which is also the size of the cart's SD buffer). FAT32 needs at
# least 65525 clusters, so the volume is nominally 4 GiB; everything past the
# last used cluster is zeros and is trimmed off, leaving ~2 MB. The simulated
# card (src/sd/sd_fake.c) asserts if anything reads past the end.

set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
SRC_DIR="${1:-$ROOT/cards/build/test}"
OUT="${2:-$ROOT/cards/build/test.img}"

# Fixed inputs: recorded here so they never depend on the machine or clock.
VOLUME_ID=48494341                  # "HICA"
LABEL=HICART
VOLUME_KIB=$((4 * 1024 * 1024))     # nominal size, 4 GiB
SECTORS_PER_CLUSTER=64              # 32 KiB clusters
EPOCH="${SOURCE_DATE_EPOCH:-1371772800}"   # 2013-06-21 00:00:00 UTC

export TZ=UTC LC_ALL=C
# mtools stamps a folder it makes with this time, not the clock's.
export SOURCE_DATE_EPOCH="$EPOCH"
export MTOOLS_SKIP_CHECK=1 MTOOLS_LOWER_CASE=0

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT

# Stage the files with fixed timestamps (FAT stores local time; TZ is UTC):
# every file under the card's folder, folders too (egg/, and later ntsc/
# and pal/), by its path within it, in sorted order. Hidden files and
# folders are left out.
mkdir "$work/files"
files=()
while IFS= read -r f; do
    mkdir -p "$work/files/$(dirname "$f")"
    cp "$SRC_DIR/$f" "$work/files/$f"
    touch -d "@$EPOCH" "$work/files/$f"
    files+=("$f")
done < <(cd "$SRC_DIR" && find . -type f ! -path '*/.*' -printf '%P\n' | sort)

if [ ${#files[@]} -eq 0 ]; then
    echo "[card image] no files in $SRC_DIR" >&2
    exit 1
fi

# Format. The full-size image is sparse, so this costs ~1 MB of real disk.
img="$work/sd.img"
mkfs.fat --invariant -F 32 -s "$SECTORS_PER_CLUSTER" -S 512 -i "$VOLUME_ID" -n "$LABEL" \
    -C "$img" "$VOLUME_KIB" >/dev/null

# Copy in sorted order, so allocation (and therefore every byte) is fixed.
# A folder is made on the card just before its first file.
made_dirs=()
for f in "${files[@]}"; do
    dir="$(dirname "$f")"
    if [ "$dir" != "." ] && [[ ! " ${made_dirs[*]} " == *" $dir "* ]]; then
        mmd -i "$img" -D s "::$dir"
        made_dirs+=("$dir")
    fi
    mcopy -i "$img" -m "$work/files/$f" "::$f"
done

fsck.fat -n "$img" >/dev/null

# Trim after the highest allocated cluster. BPB fields (little-endian):
# reserved sectors @14 (u16), number of FATs @16 (u8), FAT size @36 (u32).
u() { od -An -t"u$2" -j "$1" -N "$2" "$img" | tr -d ' '; }
reserved=$(u 14 2)
nfats=$(u 16 1)
fat_sectors=$(u 36 4)
last_cluster=$(od -An -tu4 -v -w4 -j $((reserved * 512)) -N $((fat_sectors * 512)) "$img" \
    | awk '$1 != 0 { last = NR - 1 } END { print last }')
data_start=$((reserved + nfats * fat_sectors))
end_sector=$((data_start + (last_cluster - 1) * SECTORS_PER_CLUSTER))
truncate -s $((end_sector * 512)) "$img"

mkdir -p "$(dirname "$OUT")"
mv "$img" "$OUT"
echo "[card image] wrote $OUT ($((end_sector * 512)) bytes, ${#files[@]} files, clusters 2..$last_cluster)"
