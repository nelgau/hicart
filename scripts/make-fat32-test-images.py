#!/usr/bin/env python3
"""FAT32 card images for the walker's host test (tests/fat32_test_host.c).

    scripts/make-fat32-test-images.py OUTDIR

Each image is made the way our card images are (mkfs.fat, then mtools), and
varied where a walker could go wrong: cluster sizes from 512 bytes to 64 KB
(FAT entries spilling across FAT sectors at the small end); fragmented files
(copy, delete every other one, copy bigger ones into the holes); long names,
short ones, mixed case, spaces and dots, names that collide in 8.3; a root
folder longer than a cluster; folders inside folders; empty and one-byte
files, files of exactly a cluster; long names gone stale (orphaned by a
rename that didn't know long names, or with a part from another); a file in as many pieces as the walker
takes (FAT32_MAX_RUNS), and one in more; volumes at sector 0 and in an MBR's
first partition. The files' bytes don't matter (only where they are), so
each is filled with its own number.

Fragmenting takes a hint: mtools looks for free clusters from where it last
allocated (FSInfo's "next free"), so the holes deleted files leave behind it
stay empty. Pointing the hint back at the volume's start before a copy makes
the copy fill the holes, in pieces (as cards/scripts/make-stream-test-image.sh
does).

And the cards the walker must refuse, saying why (named bad-*; the test
knows what each should say): blank, exFAT, FAT16 (alone and in an MBR),
4096-byte sectors, GPT. The exFAT and GPT ones are only their first
sectors, which is all the walker reads of them (mkfs.exfat isn't
everywhere).

Images are sparse: FAT32 needs at least 65525 clusters, so a volume with 64
KB clusters is nominally 4 GB, of which only what's written takes space.
"""

import os
import struct
import subprocess
import sys

MIN_CLUSTERS = 65525

# mtools as the other image scripts run it: no ~/.mtoolsrc's say on names.
os.environ.update(TZ="UTC", LC_ALL="C", MTOOLS_SKIP_CHECK="1", MTOOLS_LOWER_CASE="0")


def run(*cmd):
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


class Image:
    def __init__(self, path, sectors_per_cluster, mbr):
        self.path = path
        self.offset = 2048 if mbr else 0          # the volume's first sector
        volume = (MIN_CLUSTERS + 2000) * sectors_per_cluster + 16384
        with open(path, "wb") as f:
            f.truncate((self.offset + volume) * 512)
        if mbr:
            entry = bytes([0, 0, 0, 0, 0x0C, 0, 0, 0]) + struct.pack("<II", self.offset, volume)
            with open(path, "r+b") as f:
                f.seek(446)
                f.write(entry)
                f.seek(510)
                f.write(b"\x55\xaa")
        run("mkfs.fat", "--invariant", "-F", "32", "-s", str(sectors_per_cluster), "-S", "512",
            "-i", "48495631", "-n", "HICART", "--offset=%d" % self.offset, path, str(volume // 2))
        self.drive = "%s@@%d" % (path, self.offset * 512)
        self.count = 0

    def mkdir(self, folder):
        run("mmd", "-i", self.drive, "::/" + folder)

    def put(self, name, size):
        self.count += 1
        tmp = self.path + ".tmp"
        with open(tmp, "wb") as f:
            f.write(bytes([self.count & 0xFF]) * size)
        run("mcopy", "-i", self.drive, "-o", tmp, "::/" + name)
        os.remove(tmp)

    def put_many(self, names, size):
        """Into the root, in order, in one mcopy."""
        tmp = self.path + ".tmp"
        os.makedirs(tmp)
        for name in names:
            self.count += 1
            with open(os.path.join(tmp, name), "wb") as f:
                f.write(bytes([self.count & 0xFF]) * size)
        run("mcopy", "-i", self.drive, "-o", *[os.path.join(tmp, n) for n in names], "::/")
        for name in names:
            os.remove(os.path.join(tmp, name))
        os.rmdir(tmp)

    def delete(self, *names):
        run("mdel", "-i", self.drive, *["::/" + n for n in names])

    def edit_root_entry(self, find, edit):
        """The root folder's entry holding the bytes find (once), changed
        in place by edit(entry) -> entry, as a writer that doesn't know long
        names might."""
        with open(self.path, "r+b") as f:
            f.seek(self.offset * 512)
            start = f.read(8 << 20)                 # the root folder is in here
            at = start.find(find)
            assert at >= 0 and start.find(find, at + 1) < 0, find
            at -= at % 32
            f.seek(self.offset * 512 + at)
            f.write(edit(start[at:at + 32]))

    def fill_holes_next(self):
        """Point FSInfo's next-free hint at the volume's start."""
        with open(self.path, "r+b") as f:
            f.seek(self.offset * 512 + 48)
            fsinfo = struct.unpack("<H", f.read(2))[0]
            f.seek((self.offset + fsinfo) * 512 + 492)
            f.write(struct.pack("<I", 2))


def ours(out):
    """Like our card: 32 KB clusters, the media's kind of names and sizes."""
    im = Image(os.path.join(out, "c32k-ours.img"), 64, mbr=False)
    for clip, video, audio in (("2016-05-01.ixWOBgjwE76", 783 * 4096, 140 * 4096),
                               ("2013-06-21.huXPjbKqlra", 1446 * 4096, 280 * 4096),
                               ("2014-05-11.MgpLzxVK7WH", 1232 * 4096, 250 * 4096),
                               ("2015-11-23.izrBBVvWQb5", 637 * 4096, 120 * 4096)):
        im.put(clip + ".m1v", video + 1234)
        im.put(clip + ".wav64", audio + 77)
        im.put(clip + ".seek", 4321)


def fragmented(out):
    """4 KB clusters: files cut in pieces, and a root folder of several clusters."""
    im = Image(os.path.join(out, "c4k-fragmented.img"), 8, mbr=False)
    for i in range(60):
        im.put("a-rather-long-file-name-number-%02d.dat" % i, 3000 + 997 * (i % 17))
    im.delete(*["a-rather-long-file-name-number-%02d.dat" % i for i in range(1, 60, 2)])
    im.fill_holes_next()
    for i in range(15):
        im.put("bigger-%02d-filling-the-holes.bin" % i, 30000 + 4111 * i)


def folders(out):
    """8 KB clusters, in an MBR's first partition: folders inside folders, and
    a file in pieces among them (the card_file test's image)."""
    im = Image(os.path.join(out, "c8k-mbr-folders.img"), 16, mbr=True)
    for folder in ("vines", "vines/2016", "vines/2016/may", "Long Folder Name", "Long Folder Name/inner"):
        im.mkdir(folder)
    im.put("top.txt", 100)
    im.put("vines/2016/may/2016-05-01.ixWOBgjwE76.m1v", 200000)
    im.put("vines/2016/may/2016-05-01.ixWOBgjwE76.wav64", 50000)
    im.put("vines/readme", 10)
    im.put("Long Folder Name/inner/deep file.bin", 70000)
    im.put("Long Folder Name/beside.bin", 9000)
    pads = ["vines/2016/may/pad-%02d" % i for i in range(10)]
    for pad in pads:
        im.put(pad, 9000)                       # 2 clusters each
    im.delete(*pads[0::2])
    im.fill_holes_next()
    im.put("vines/2016/may/in-pieces.bin", 60000)   # 8 clusters, in the holes


def names(out):
    """16 KB clusters: every kind of name."""
    im = Image(os.path.join(out, "c16k-names.img"), 32, mbr=False)
    for name in ("README.TXT", "lower.txt", "MiXeD.M1V", "with space.dat", "many.dots.in.a.name.bin",
                 "NOEXT", "a", "longfilename1.txt", "longfilename2.txt", "longfilename3.txt",
                 "abcdefghijklm", "abcdefghijklmnopqrstuvwxyz", "x" * 100, "UPPER-AND-lower.Wav64"):
        im.put(name, 1000 + len(name) * 37)
    # A long name orphaned: its short entry renamed by something that
    # doesn't know long names, so their checksum no longer matches.
    im.put("orphan-long-name.txt", 500)
    im.edit_root_entry(b"ORPHAN~1TXT", lambda e: b"RENAMED TXT" + e[11:])
    # A long name with a stale entry: one of its parts carries another
    # name's checksum (its first part, the 26-letter name's second entry).
    im.edit_root_entry(b"\x01a\x00b\x00c\x00d\x00e\x00", lambda e: e[:13] + bytes([e[13] ^ 0xFF]) + e[14:])


def sizes(out):
    """64 KB clusters: empty, one byte, a cluster exactly, a cluster and a byte."""
    im = Image(os.path.join(out, "c64k-sizes.img"), 128, mbr=False)
    for name, size in (("empty", 0), ("one", 1), ("cluster", 65536), ("cluster-and-one", 65537),
                       ("megabyte", 1 << 20), ("odd", 333333)):
        im.put(name, size)


def tiny_clusters(out):
    """512-byte clusters: a file's chain crosses FAT sectors (128 clusters each)."""
    im = Image(os.path.join(out, "c512-fat-sectors.img"), 1, mbr=True)
    for i in range(20):
        im.put("small%02d" % i, 2000)
    im.delete(*["small%02d" % i for i in range(0, 20, 2)])
    im.fill_holes_next()
    im.put("crosses-fat-sectors.bin", 100000)
    im.put("after.bin", 3000)


def pieces(out):
    """2 KB clusters: one-cluster holes, filled by a file in exactly
    FAT32_MAX_RUNS pieces (32) and by one in a piece more."""
    im = Image(os.path.join(out, "c2k-pieces.img"), 4, mbr=False)
    names = ["P%03d" % i for i in range(140)]
    im.put_many(names, 1)
    im.delete(*names[1::2])                     # 70 holes, a cluster each
    im.fill_holes_next()
    im.put("pieces-32.bin", 32 * 2048)
    im.fill_holes_next()
    im.put("pieces-33.bin", 33 * 2048)


def bad(out):
    """Cards the walker refuses."""
    def blank(name, sectors):
        path = os.path.join(out, name)
        with open(path, "wb") as f:
            f.truncate(sectors * 512)
        return path

    blank("bad-blank.img", 2048)

    with open(blank("bad-exfat.img", 2048), "r+b") as f:
        f.write(b"\xeb\x76\x90" + b"EXFAT   ")
        f.seek(510)
        f.write(b"\x55\xaa")

    with open(blank("bad-gpt.img", 2048), "r+b") as f:
        f.seek(446)
        f.write(bytes([0, 0, 0, 0, 0xEE, 0, 0, 0]) + struct.pack("<II", 1, 2047))
        f.seek(510)
        f.write(b"\x55\xaa")

    path = blank("bad-fat16.img", 131072)
    run("mkfs.fat", "--invariant", "-F", "16", "-S", "512", path, "65536")

    path = blank("bad-mbr-fat16.img", 2048 + 131072)
    with open(path, "r+b") as f:
        f.seek(446)
        f.write(bytes([0, 0, 0, 0, 0x06, 0, 0, 0]) + struct.pack("<II", 2048, 131072))
        f.seek(510)
        f.write(b"\x55\xaa")
    run("mkfs.fat", "--invariant", "-F", "16", "-S", "512", "--offset=2048", path, "65536")

    sectors = (MIN_CLUSTERS + 2000) * 8 + 16384  # in 512-byte units: 4 KB clusters of one sector
    path = blank("bad-4k-sectors.img", sectors)
    run("mkfs.fat", "--invariant", "-F", "32", "-S", "4096", "-s", "1", path, str(sectors // 2))


def main(argv):
    if len(argv) != 2:
        print(__doc__.split("\n\n")[1], file=sys.stderr)
        return 2
    out = argv[1]
    os.makedirs(out, exist_ok=True)
    for make in (ours, fragmented, folders, names, sizes, tiny_clusters, pieces, bad):
        make(out)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
