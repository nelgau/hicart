#!/usr/bin/env python3
"""Nintendo's IPL3, for the cart's boot (NOTES, "the boot with Nintendo's
IPL3, mapped").

The cart boots with the IPL3 the commercial games shipped with, taken
from a ROM of your own in roms/ (never from git): the RAM's setup is the
one thing we can't test across consoles, and Nintendo's was tested on
all of them (NOTES, "the RI's current is the difference").

    ipl3.py check ROM      the ROM's IPL3: which one it is, and whether
                           its header's checksum is what the IPL3 computes
    ipl3.py extract ROM OUT   the IPL3's 4032 bytes (0x40-0x1000), to OUT,
                           only if they're the 6102/7101 one
    ipl3.py assemble SOURCE ROM   ROM, built with libdragon's
                           boot/bin/ipl3_nintendo.z64 (its IPL3's place
                           empty), made bootable: SOURCE's IPL3 put in, the
                           ROM padded to cover what the IPL3 checks, and
                           the header's checksum written

The 6102 and 7101 (NTSC and PAL) share one IPL3 (decompals/N64-IPL builds
ipl3.6102_7101), so one ROM's serves both regions.

That IPL3 copies 1 MiB from ROM 0x1000 to the header's entry point and
checks it against the header's two words at 0x10 and 0x14 before it
jumps, with an algorithm the homebrew tools of the time computed too
(chksum64 and its kin): checksum() below, the 6102/7101 variant.
"""

import hashlib
import struct
import sys
import zlib

IPL3_START = 0x40
IPL3_END = 0x1000
CHECKED_START = 0x1000
CHECKED_LEN = 0x100000          # the 1 MiB the IPL3 loads and checks
SEED_6102 = 0xF8CA4DDC          # the 6102/7101's seed, as the IPL3 starts from

# The 6102/7101 IPL3, known by the CRC32 of its 4032 bytes (as the ROM
# tools of the time identified the CIC a ROM needs), and by the SHA-256
# found in a good ROM (Nelson's sm64.z64, 2026-12-31).
KNOWN_CRC32 = 0x90BB6CB5
KNOWN_SHA256 = "61e88238552c356c23d19409fe5570ee6910419586bc6fc740f638f761adc46e"

MASK = 0xFFFFFFFF


def read_z64(path):
    try:
        data = open(path, "rb").read()
    except FileNotFoundError:
        sys.exit(f"{path}: no such ROM. Nintendo's IPL3 comes from a ROM of your own "
                 "with the 6102/7101 one (most commercial games; this checks it): "
                 "put one there, or name another with IPL3_SOURCE=")
    first = struct.unpack(">I", data[:4])[0]
    if first != 0x80371240:
        sys.exit(f"{path}: not a big-endian .z64 (first word {first:08x}, "
                 "a .z64 starts 80371240)")
    return data


def rol(x, n):
    n &= 31
    return ((x << n) | (x >> (32 - n))) & MASK if n else x


def checksum(data):
    """The two header words the 6102/7101 IPL3 checks: 1 MiB from 0x1000."""
    body = data[CHECKED_START:CHECKED_START + CHECKED_LEN]
    if len(body) < CHECKED_LEN:
        body = body + bytes(CHECKED_LEN - len(body))
    t1 = t2 = t3 = t4 = t5 = t6 = SEED_6102
    for (d,) in struct.iter_unpack(">I", body):
        if (t6 + d) & MASK < t6:
            t4 = (t4 + 1) & MASK
        t6 = (t6 + d) & MASK
        t3 ^= d
        r = rol(d, d & 0x1F)
        t5 = (t5 + r) & MASK
        if t2 > d:
            t2 ^= r
        else:
            t2 ^= t6 ^ d
        t1 = (t1 + (t5 ^ d)) & MASK
    return (t6 ^ t4 ^ t3) & MASK, (t5 ^ t2 ^ t1) & MASK


def ipl3_of(data):
    ipl3 = data[IPL3_START:IPL3_END]
    return ipl3, zlib.crc32(ipl3) & MASK, hashlib.sha256(ipl3).hexdigest()


def check(path):
    data = read_z64(path)
    _, crc, sha = ipl3_of(data)
    known = crc == KNOWN_CRC32
    print(f"IPL3 crc32 {crc:08x} ({'the 6102/7101 one' if known else 'not the 6102/7101 one'})")
    print(f"IPL3 sha256 {sha}")
    if KNOWN_SHA256 and known and sha != KNOWN_SHA256:
        print("  but its sha256 isn't the one recorded: a damaged or altered copy?")
    head = struct.unpack(">II", data[0x10:0x18])
    calc = checksum(data)
    same = head == calc
    print(f"header checksum {head[0]:08x} {head[1]:08x}")
    print(f"computed        {calc[0]:08x} {calc[1]:08x} ({'the same' if same else 'DIFFERENT'})")
    return known and same


BOOT_ADDRESS = 0x80000400       # ipl3_nintendo.c's header


def assemble(source, path):
    ipl3, crc, sha = ipl3_of(read_z64(source))
    if crc != KNOWN_CRC32 or (KNOWN_SHA256 and sha != KNOWN_SHA256):
        sys.exit(f"{source}: its IPL3 isn't the 6102/7101 one (crc32 {crc:08x})")
    rom = bytearray(read_z64(path))
    boot = struct.unpack(">I", rom[8:12])[0]
    placed = rom[IPL3_START:IPL3_END]
    if boot != BOOT_ADDRESS or (any(placed) and placed != ipl3):
        sys.exit(f"{path}: not built for Nintendo's IPL3 (boot address {boot:08x}, "
                 "or its IPL3's place not empty): build it with "
                 "libdragon's boot/bin/ipl3_nintendo.z64 as its header")
    rom[IPL3_START:IPL3_END] = ipl3
    # The IPL3 checks 1 MiB from 0x1000, whatever the ROM's length: on the
    # cart, past a short ROM's end lies whatever the flash held before.
    # So a short ROM is padded to cover it all, with zeros.
    if len(rom) < CHECKED_START + CHECKED_LEN:
        rom += bytes(CHECKED_START + CHECKED_LEN - len(rom))
    rom[0x10:0x18] = struct.pack(">II", *checksum(rom))
    open(path, "wb").write(rom)
    c1, c2 = struct.unpack(">II", rom[0x10:0x18])
    print(f"{path}: Nintendo's 6102/7101 IPL3 in, checksum {c1:08x} {c2:08x}, {len(rom)} bytes")


def extract(path, out):
    data = read_z64(path)
    ipl3, crc, sha = ipl3_of(data)
    if crc != KNOWN_CRC32 or (KNOWN_SHA256 and sha != KNOWN_SHA256):
        sys.exit(f"{path}: its IPL3 isn't the 6102/7101 one (crc32 {crc:08x})")
    open(out, "wb").write(ipl3)
    print(f"{out}: the 6102/7101 IPL3, {len(ipl3)} bytes, sha256 {sha}")


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "check":
        sys.exit(0 if check(sys.argv[2]) else 1)
    if len(sys.argv) == 4 and sys.argv[1] == "assemble":
        assemble(sys.argv[2], sys.argv[3])
        sys.exit(0)
    if len(sys.argv) == 4 and sys.argv[1] == "extract":
        extract(sys.argv[2], sys.argv[3])
        sys.exit(0)
    sys.exit(__doc__)
