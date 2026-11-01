"""The review copy: the master's own frames with a strip of labels under
each, and the master's sound.

The strip's layout is fixed, only its digits change, like timecode on a
monitor (Nelson: not "boiling" in the corner):

    061  072 > 073  .40     made 40% of the way from source frame 72 to 73
    062  073 > ---  ---     source frame 73, as it is

and a mark before it, filled for a frame made, an outline for one shown as
it is; in the comparison copy, the tile's name at its right. The glyphs are
drawn here, 5x7, so a copy is the same anywhere.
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
    "A": [" ### ", "#   #", "#   #", "#####", "#   #", "#   #", "#   #"],
    "B": ["#### ", "#   #", "#   #", "#### ", "#   #", "#   #", "#### "],
    "D": ["#### ", "#   #", "#   #", "#   #", "#   #", "#   #", "#### "],
    "E": ["#####", "#    ", "#    ", "#### ", "#    ", "#    ", "#####"],
    "F": ["#####", "#    ", "#    ", "#### ", "#    ", "#    ", "#    "],
    "I": [" ### ", "  #  ", "  #  ", "  #  ", "  #  ", "  #  ", " ### "],
    "L": ["#    ", "#    ", "#    ", "#    ", "#    ", "#    ", "#####"],
    "M": ["#   #", "## ##", "# # #", "#   #", "#   #", "#   #", "#   #"],
    "N": ["#   #", "##  #", "# # #", "#  ##", "#   #", "#   #", "#   #"],
    "O": [" ### ", "#   #", "#   #", "#   #", "#   #", "#   #", " ### "],
    "P": ["#### ", "#   #", "#   #", "#### ", "#    ", "#    ", "#    "],
    "R": ["#### ", "#   #", "#   #", "#### ", "# #  ", "#  # ", "#   #"],
    "S": [" ####", "#    ", "#    ", " ### ", "    #", "    #", "#### "],
    "T": ["#####", "  #  ", "  #  ", "  #  ", "  #  ", "  #  ", "  #  "],
    "V": ["#   #", "#   #", "#   #", "#   #", "#   #", " # # ", "  #  "],
    "Y": ["#   #", "#   #", " # # ", "  #  ", "  #  ", "  #  ", "  #  "],
}
STRIP = 12                  # the strip's height
PITCH = 6                   # a glyph and a column of space
TEXT_X, TEXT_Y = 14, 3
BLACK, TEXT, MARK = 16, 200, 235    # luma, video range


def label(row):
    if not row.made:
        return f"{row.tick:03d}  {row.a:03d} > ---  ---"
    return f"{row.tick:03d}  {row.a:03d} > {row.b:03d}  .{min(99, round(row.fraction * 100)):02d}"


def text(y, x, string):
    for i, ch in enumerate(string):
        for r, line in enumerate(GLYPHS[ch]):
            for c, px in enumerate(line):
                if px == "#":
                    y[TEXT_Y + r, x + i * PITCH + c] = TEXT << 8


def strip(row, name=None):
    """(3, STRIP, SIZE) uint16: Y'CbCr at 16 bits, the chroma neutral."""
    s = np.zeros((3, STRIP, SIZE), np.uint16)
    s[0] = BLACK << 8
    s[1:] = 128 << 8
    y = s[0]
    text(y, TEXT_X, label(row))
    if name:
        text(y, SIZE - 3 - len(name) * PITCH, name.upper())
    y[TEXT_Y:TEXT_Y + 7, 3:10] = MARK << 8
    if not row.made:
        y[TEXT_Y + 1:TEXT_Y + 6, 4:9] = BLACK << 8
    return s


def read_back(master, rows):
    """A master's frames, Y'CbCr 4:4:4 at 16 bits."""
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", master, "-f", "rawvideo", "-pix_fmt", "yuv444p16le", "-"],
                         check=True, capture_output=True).stdout
    frames = np.frombuffer(raw, "<u2").reshape(-1, 3, SIZE, SIZE)
    if len(frames) != len(rows):
        raise SystemExit(f"{master}: {len(frames)} frames read back; the schedule has {len(rows)}")
    return frames


def copy(master, rows, rate, colour, out):
    """The master read back, a strip under each frame, its sound beside."""
    frames = read_back(master, rows)
    tall = (np.concatenate([frame, strip(row)], axis=1) for frame, row in zip(frames, rows))
    encode(tall, SIZE, SIZE + STRIP, "yuv444p16le", rate, colour, out, scale=False, sound=master)


COLUMNS = 3     # the comparison copy's tiles a row: the entry and the methods, three across, two down


def grid(tiles, rate, colour, sound_from, out):
    """The comparison copy: tiles [(name, master, rows)], COLUMNS across, in
    rows, each with its strip and name (an empty place left black); the sound
    of sound_from."""
    tall = [[np.concatenate([frame, strip(row, name)], axis=1)
             for frame, row in zip(read_back(master, rows), rows)] for name, master, rows in tiles]
    rows_of = -(-len(tiles) // COLUMNS)
    blank = np.zeros((3, SIZE + STRIP, SIZE), np.uint16)
    blank[0] = 16 << 8
    blank[1:] = 128 << 8

    def frame(tile_frames):
        cells = list(tile_frames) + [blank] * (rows_of * COLUMNS - len(tile_frames))
        return np.concatenate([np.concatenate(cells[r * COLUMNS:(r + 1) * COLUMNS], axis=2)
                               for r in range(rows_of)], axis=1)
    frames = (frame(t) for t in zip(*tall))
    encode(frames, COLUMNS * SIZE, rows_of * (SIZE + STRIP), "yuv444p16le", rate, colour, out, scale=False,
           sound=sound_from)
