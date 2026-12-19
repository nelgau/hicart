#!/usr/bin/env python3
"""KiCad's placement file, in the form JLC's assembly upload reads.

    jlc-cpl.py KICAD_POS.csv BOM.csv CORRECTIONS.csv OUT.csv

JLC wants its own column names (Designator, Mid X, Mid Y, Rotation,
Layer), and for some parts a different idea of 0 degrees and of the
part's centre than KiCad's: their model of the part comes from how it
sits on its reel. The corrections are kept per LCSC part number, since
that names the exact part JLC places (PLAN, "The fab outputs from one
command").

The corrections file is a padded CSV, '#' starting a comment:

    lcsc,     rot, x,   y,   note
    C163219,  180, 0,   0,   TLV62568 buck (SOT-23-5)

rot is added to KiCad's rotation. x and y (mm) move the part in its own
frame, so the shift turns with the part. Parts with no row go through
unchanged. Plain Python, no packages: it runs the same on the Mac and
in Claude's workspace.
"""

import csv
import math
import sys


def read_corrections(path):
    """{lcsc: (rot, x, y)}. The note is everything after y, commas and all."""
    corrections = {}
    with open(path, newline="") as f:
        # Each line keeps its number in the file, so an error names the line
        # as an editor shows it, comments and blank lines counted.
        lines = [(number, l) for number, l in enumerate(f, start=1)
                 if l.strip() and not l.lstrip().startswith("#")]
    for number, line in lines[1:]:  # lines[0] is the header
        row = next(csv.reader([line], skipinitialspace=True))
        fields = [field.strip() for field in row]
        if len(fields) < 4:
            sys.exit(f"jlc-cpl: {path}: line {number} needs lcsc, rot, x, y: {row}")
        lcsc, rot, x, y = fields[:4]
        try:
            corrections[lcsc] = (float(rot), float(x), float(y))
        except ValueError:
            sys.exit(f"jlc-cpl: {path}: line {number}: rot, x and y must be numbers: {row}")
    return corrections


def read_lcsc_by_reference(bom_path):
    """Each reference's LCSC number, from the BOM's grouped lines."""
    lcsc = {}
    with open(bom_path, newline="") as f:
        for row in csv.DictReader(f):
            for ref in row["Reference"].split(","):
                lcsc[ref.strip()] = row["LCSC"].strip()
    return lcsc


def fmt(value):
    """KiCad's own number format, so an uncorrected part is unchanged."""
    return f"{value:.6f}"


def quoted(text):
    """KiCad quotes the text columns (and only those): do the same."""
    return '"' + text.replace('"', '""') + '"'


def main(pos_path, bom_path, corrections_path, out_path):
    corrections = read_corrections(corrections_path)
    lcsc = read_lcsc_by_reference(bom_path)
    used = set()

    with open(pos_path, newline="") as f:
        parts = list(csv.DictReader(f))

    with open(out_path, "w", newline="") as f:
        f.write("Designator,Val,Package,Mid X,Mid Y,Rotation,Layer\n")
        for p in parts:
            x, y, rot = float(p["PosX"]), float(p["PosY"]), float(p["Rot"])
            part = lcsc.get(p["Ref"])
            if part in corrections:
                used.add(part)
                d_rot, dx, dy = corrections[part]
                # The shift is in the part's frame: turn it by the part's
                # rotation (and mirror it for the bottom, seen from the top).
                if p["Side"] == "bottom":
                    dx = -dx
                a = math.radians(rot)
                x += dx * math.cos(a) - dy * math.sin(a)
                y += dx * math.sin(a) + dy * math.cos(a)
                rot = rot + d_rot
                # Keep KiCad's range (-180, 180], so the numbers stay familiar.
                rot = (rot + 180) % 360 - 180
                if rot == -180:
                    rot = 180
            f.write(",".join([quoted(p["Ref"]), quoted(p["Val"]), quoted(p["Package"]),
                              fmt(x), fmt(y), fmt(rot), p["Side"]]) + "\n")

    # A correction that matched nothing is probably a typo or a part that
    # left the board: say so, rather than let it sit there unnoticed.
    for part in sorted(set(corrections) - used):
        print(f"jlc-cpl: correction for {part} matched no part on the board", file=sys.stderr)


if __name__ == "__main__":
    if len(sys.argv) != 5:
        sys.exit(__doc__.strip().splitlines()[2].strip())
    main(*sys.argv[1:])
