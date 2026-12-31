"""The console's log, as the cart sends it: ISViewer's bytes, out of the
board's FT2232H (NOTES, "ISViewer"), printed as they arrive.

    make log                              until Ctrl-C
    make log LOG_ARGS="--save run.log"    and keep a copy
    make log LOG_ARGS="--until PASSED --seconds 120"

or without make, from the top of the repo:

    uv run --project gateware python scripts/log.py [options]

For an experiment run by hand or by a Claude: --until stops at the first
line containing a text (exit 0), --seconds stops after that long (exit 1
if --until's text never came). The board's serial and baud rate come from
bench-09.env (the default bench: the dev board's), unless given.
"""

import argparse
import sys
import time
from pathlib import Path


def bench_env():
    values = {}
    path = Path(__file__).resolve().parent.parent / "bench-09.env"
    for line in path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            values[key] = value
    return values


def main():
    bench = bench_env()

    parser = argparse.ArgumentParser(description="The console's log, from the cart.")
    parser.add_argument("--serial", default=bench["BOARD_SERIAL"],
                        help="the board's FT2232H (the bench's BOARD_SERIAL)")
    parser.add_argument("--baud", type=int, default=int(bench["BOARD_BAUD"]),
                        help="the bench's BOARD_BAUD")
    parser.add_argument("--save", metavar="FILE",
                        help="also append everything to FILE")
    parser.add_argument("--until", metavar="TEXT",
                        help="stop at the first line containing TEXT")
    parser.add_argument("--seconds", type=float,
                        help="stop after this long")
    args = parser.parse_args()

    import pyftdi.serialext
    port = pyftdi.serialext.serial_for_url(f"ftdi://ftdi:2232h:{args.serial}/1",
                                           baudrate=args.baud, timeout=0.1)

    save = open(args.save, "ab") if args.save else None
    out = sys.stdout.buffer
    line = b""
    start = time.monotonic()

    try:
        while args.seconds is None or time.monotonic() - start < args.seconds:
            data = port.read(4096)
            if not data:
                continue

            # A reset or reconfiguration of the FPGA leaves one 0x00 behind
            # (its WR pin dips while undriven); the log has no nulls of its own.
            data = data.replace(b"\x00", b"")

            # With --until, stop at the end of the first whole line holding
            # its text: print up to there, and nothing after.
            found = False
            if args.until:
                text = line + data
                end = 0
                for piece in text.split(b"\n")[:-1]:
                    end += len(piece) + 1
                    if args.until.encode() in piece:
                        data = data[:end - len(line)]
                        found = True
                        break
                line = text.rsplit(b"\n", 1)[-1]

            out.write(data)
            out.flush()
            if save:
                save.write(data)
                save.flush()

            if found:
                return 0
    except KeyboardInterrupt:
        return 0
    finally:
        if save:
            save.close()

    return 1 if args.until else 0


if __name__ == "__main__":
    sys.exit(main())
