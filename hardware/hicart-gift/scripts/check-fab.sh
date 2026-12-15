#!/usr/bin/env bash
# Compare freshly made fab outputs with the ones sent for a revision.
#
#   scripts/check-fab.sh build/fab production/rev-a
#
# Lines that only record when or by which KiCad a file was written are
# ignored; everything else must match. The zip is compared by what it
# holds, not by its bytes (zip stores file times). Exits non-zero if
# anything differs or is missing.

set -u
new=$1
sent=$2

# When and by what a file was made: not part of what it describes.
stamp='CreationDate|GenerationSoftware|Created by|DRILL file|^; FORMAT'

status=0
for f in "$sent"/*; do
	name=$(basename "$f")
	case $name in
	*.zip)
		if [ -f "$new/$name" ] &&
		   [ "$(unzip -Z1 "$f" | sort)" = "$(unzip -Z1 "$new/$name" | sort)" ]; then
			echo "same     $name (contents list)"
		else
			echo "DIFFERS  $name"; status=1
		fi
		continue ;;
	esac
	if [ ! -f "$new/$name" ]; then
		echo "MISSING  $name"; status=1; continue
	fi
	if diff -q <(grep -Ev "$stamp" "$f") <(grep -Ev "$stamp" "$new/$name") >/dev/null 2>&1; then
		echo "same     $name"
	else
		echo "DIFFERS  $name"; status=1
	fi
done
for f in "$new"/*; do
	name=$(basename "$f")
	[ -e "$sent/$name" ] || { echo "NEW      $name"; status=1; }
done
exit $status
