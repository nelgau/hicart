"""The review copy: the master's own frames with a strip of labels under
each, and the master's sound.

The strip's layout is fixed, only its digits change, like timecode on a
monitor (Nelson: not "boiling" in the corner):

    061  072 > 073  .40     made 40% of the way from source frame 72 to 73
    062  073 > ---  ---     source frame 73, as it is

and a mark before it, filled for a frame made, an outline for one shown as
it is. The glyphs are drawn here, 5x7, so the copy is the same anywhere.
"""

import subprocess

import numpy as np

from .picture import SIZE, encode

GLYPHS = {
    "0": [" ### ", "#   #", "#  ##", "# # #", "##  #", "#   #", " ### "],
    "1": ["  #  ", " ##  ", "  #  ", "  #  ", "  #  ", "  #  ", " ### "],
    "2": [" ### ", "#   #", "    #", "   # ", "  #  ", " #   ", "#####"],
    "3": ["#####", "   # ", "  #  ", "   # ", "    #", "#   #", " ### "],
    "4": ["   # ", "  ## ", " # # ", "#  # ", "#####", "   # ", "   # "],
    "5": ["#####", "#    ", "#### ", "    #", "    #", "#   #", " ### "],
    "6": ["  ## ", " #   ", "#    ", "#### ", "#   #", "#   #", " ### "],
    "7": ["#####", "    #", "   # ", "  #  ", " #   ", " #   ", " #   "],
    "8": [" ### ", "#   #", "#   #", " ### ", "#   #", "#   #", " ### "],
    "9": [" ### ", "#   #", "#   #", " ####", "    #", "   # ", " ##  "],
    ".": ["     ", "     ", "     ", "     ", "     ", " ##  ", " ##  "],
    "-": ["     ", "     ", "     ", "#####", "     ", "     ", "     "],
    ">": ["     ", " #   ", " ##  ", " ### ", " ##  ", " #   ", "     "],
    " ": ["     "] * 7,
}
STRIP = 12                  # the strip's height
PITCH = 6                   # a glyph and a column of space
TEXT_X, TEXT_Y = 14, 3
BLACK, TEXT, MARK = 16, 200, 235    # luma, video range


def label(row):
    if not row.made:
        return f"{row.tick:03d}  {row.a:03d} > ---  ---"
    return f"{row.tick:03d}  {row.a:03d} > {row.b:03d}  .{min(99, round(row.fraction * 100)):02d}"


def strip(row):
    """(3, STRIP, SIZE) uint16: Y'CbCr at 16 bits, the chroma neutral."""
    s = np.zeros((3, STRIP, SIZE), np.uint16)
    s[0] = BLACK << 8
    s[1:] = 128 << 8
    y = s[0]
    for i, ch in enumerate(label(row)):
        for r, line in enumerate(GLYPHS[ch]):
            for c, px in enumerate(line):
                if px == "#":
                    y[TEXT_Y + r, TEXT_X + i * PITCH + c] = TEXT << 8
    y[TEXT_Y:TEXT_Y + 7, 3:10] = MARK << 8
    if not row.made:
        y[TEXT_Y + 1:TEXT_Y + 6, 4:9] = BLACK << 8
    return s


def copy(master, rows, rate, colour, out):
    """The master read back, a strip under each frame, its sound beside."""
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", master, "-f", "rawvideo", "-pix_fmt", "yuv444p16le", "-"],
                         check=True, capture_output=True).stdout
    frames = np.frombuffer(raw, "<u2").reshape(-1, 3, SIZE, SIZE)
    if len(frames) != len(rows):
        raise SystemExit(f"{master}: {len(frames)} frames read back; the schedule has {len(rows)}")
    tall = (np.concatenate([frame, strip(row)], axis=1) for frame, row in zip(frames, rows))
    encode(tall, SIZE, SIZE + STRIP, "yuv444p16le", rate, colour, out, scale=False, sound=master)
