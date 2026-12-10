#!/usr/bin/env bash
set -eufo pipefail

# Waits for a USB device to appear, by its serial: after the board's power
# comes back (make board-power-on), its FT2232H showing up again is the
# sign the board is alive. On a Mac, through system_profiler's
# SPUSBHostDataType: on Nelson's, the older SPUSBDataType lists nothing.
#
#   scripts/wait_for_usb.sh SERIAL [SECONDS]
#
# Exits 0 once the device is there, 1 if it isn't after SECONDS (15 by
# default).

serial="${1:-}"
seconds="${2:-15}"

if [[ -z $serial ]] ; then
    echo "No serial given. Usage: $0 SERIAL [SECONDS]"
    exit 1
fi

deadline=$((SECONDS + seconds))
while (( SECONDS < deadline )) ; do
    if system_profiler SPUSBHostDataType 2>/dev/null | grep -q "Serial Number: ${serial}\$" ; then
        exit 0
    fi
    sleep 1
done

echo "USB device ${serial} didn't appear within ${seconds} s."
exit 1
