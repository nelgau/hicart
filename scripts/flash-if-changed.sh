#!/usr/bin/env bash
# Write a file to the cart's flash only if the flash doesn't already hold it.
#
#   scripts/flash-if-changed.sh FILE ECPPROG...
#
# ECPPROG is the ecpprog command that writes FILE, without the file: the
# device, and the offset if there is one (`ecpprog -d ... -I B -o 8M`).
# First it checks the flash against FILE (`-c`: reads, writes nothing);
# only if they differ does it write. The flash itself is what's compared,
# so nothing is remembered that could go stale. A check is fast: about
# 0.6 s for the bring-up's 384 KB, so about 10 s for a full 8 MB ROM,
# against 6 minutes to write one; a difference is found at the first
# block that differs. Either way the FPGA's running design is wiped, as a
# write wipes it, so send the bitstream after (NOTES, "skipping a flash").
set -eufo pipefail

if [[ $# -lt 2 ]] ; then
    echo "usage: $0 FILE ECPPROG..." >&2
    exit 2
fi
file="$1"
shift

# ecpprog -c exits 0 when the flash matches and 3 when it differs (seen on
# the bench, 12-07); anything else is a failure to check (no adapter, no
# cart), shown as it is.
status=0
output=$("$@" -c "$file" 2>&1) || status=$?
case $status in
    0)
        echo "The flash already holds $file (checked); not writing it."
        ;;
    3)
        echo "The flash doesn't hold $file; writing it."
        "$@" "$file"
        ;;
    *)
        echo "$output" >&2
        echo "Couldn't check the flash against $file (ecpprog exited $status)." >&2
        exit "$status"
        ;;
esac
