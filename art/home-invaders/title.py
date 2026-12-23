"""Home Invaders, the title screen: the living room, invaded, as pixel art
at the N64's 320x240, drawn pixel by pixel (the canvas's board 8, 11-03).

    cd art && uv run home-invaders/title.py

writes build/title.png (the screen, 1x) and build/title-3x.png (to look at).
Every colour is one of the palette below; the lamp's light is ordered
dithering (BAYER), the period's way of making more colours than it had."""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ART = Path(__file__).resolve().parents[1]
FONT = ART / "fonts" / "Bungee-Regular.ttf"
BUILD = ART / "build"
W, H = 320, 240

P = {
    "night": (16, 18, 52), "night2": (28, 32, 80), "star": (255, 233, 168), "moon": (255, 244, 214),
    "wall": (199, 122, 74), "wall2": (186, 110, 64), "wall_lit": (226, 156, 96), "wall_lit2": (240, 182, 116),
    "trim": (110, 58, 38), "trim2": (84, 42, 28),
    "floor": (102, 58, 38), "floor2": (88, 49, 32), "floor_line": (70, 38, 25),
    "rug": (52, 92, 120), "rug2": (70, 118, 150), "rug_edge": (232, 214, 170),
    "sofa": (142, 61, 74), "sofa_dark": (110, 47, 58), "sofa_lit": (168, 80, 92), "cushion": (214, 160, 86),
    "wood": (120, 72, 44), "wood_dark": (84, 48, 30),
    "tv": (58, 58, 68), "tv_dark": (36, 36, 43), "screen": (27, 61, 122), "screen_lit": (90, 169, 255),
    "lamp_shade": (255, 201, 77), "lamp_shade2": (230, 170, 60), "lamp_pole": (60, 36, 24),
    "pad": (154, 154, 166), "pad_dark": (100, 100, 112), "cord": (50, 50, 58),
    "pink": (232, 51, 138), "green": (86, 227, 159), "blue": (90, 169, 255), "yellow": (255, 201, 77),
    "frame": (214, 170, 80), "frame_in": (236, 222, 196), "plant": (60, 140, 80), "plant2": (40, 104, 60),
    "pot": (176, 96, 60), "soil": (60, 36, 24),
    "logo": (255, 201, 77), "logo_hi": (255, 238, 160), "logo_ex": (196, 48, 26), "logo_ex2": (122, 27, 12),
    "logo_line": (42, 8, 3), "purple": (176, 108, 255), "white": (255, 250, 236), "shadow": (40, 16, 10),
}

INVADER = [".....X.....", "....XXX....", "..XXXXXXX..", ".XXXXXXXXX.",
           "XX.XX.XX.XX", "XXXXXXXXXXX", ".XXXXXXXXX.", ".X.X...X.X."]

BAYER = [[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]]

# A CRT shows less than the whole picture (its overscan): the broadcast
# conventions are the action-safe area, 5% in from each edge, for anything
# that matters, and the title-safe area, 10% in, for words. Here: the logo
# and PRESS START inside the title-safe area, the creatures inside the
# action-safe, and only the room's edges past it (11-03, Nelson: "a little
# close to the edge").
ACTION_SAFE = (16, 12, 303, 227)        # x0, y0, x1, y1, inclusive
TITLE_SAFE = (32, 24, 287, 215)

img = Image.new("RGB", (W, H), P["wall"])
px = img.load()
d = ImageDraw.Draw(img)


def rect(x0, y0, x1, y1, c):
    d.rectangle([x0, y0, x1, y1], fill=P[c] if isinstance(c, str) else c)


def dither(x, y, amount):
    """True where a pixel at (x, y) takes the lit colour, amount 0..1 (ordered 4x4)."""
    return amount * 16 > BAYER[y % 4][x % 4] + 0.5


def sprite(x, y, colour, scale=1, flip=False, eyes=None):
    for j, row in enumerate(INVADER):
        for i, c in enumerate(row):
            if c == "X":
                ii = 10 - i if flip else i
                rect(x + ii * scale, y + j * scale, x + ii * scale + scale - 1, y + j * scale + scale - 1, colour)
            elif eyes and j == 4:
                ii = 10 - i if flip else i
                rect(x + ii * scale, y + j * scale, x + ii * scale + scale - 1, y + j * scale + scale - 1, eyes)


# --- The wall: wallpaper stripes, the lamp's glow, the trim -----------------

for x in range(W):
    for y in range(0, 168):
        px[x, y] = P["wall2"] if (x // 6) % 2 else P["wall"]
lamp_x, lamp_y = 252, 92
for x in range(150, 320):
    for y in range(0, 168):
        r = ((x - lamp_x) ** 2 + ((y - lamp_y) * 1.3) ** 2) ** 0.5
        a = max(0.0, 1 - r / 78)
        if dither(x, y, a * 1.4):
            px[x, y] = P["wall_lit2"] if dither(x + 1, y + 2, a) else P["wall_lit"]
rect(0, 160, W - 1, 167, "trim")
rect(0, 166, W - 1, 167, "trim2")

# --- The floor: boards, the TV's blue on them, the rug ----------------------

rect(0, 168, W - 1, H - 1, "floor")
for y in range(168, H, 9):
    rect(0, y, W - 1, y, "floor_line")
for i, y in enumerate(range(168, H, 9)):
    for x in range((i * 37) % 53, W, 53):
        rect(x, y, x, min(y + 8, H - 1), "floor_line")
for x in range(160, 320):
    for y in range(168, H):
        r = ((x - 272) ** 2 + ((y - 170) * 2) ** 2) ** 0.5
        a = max(0.0, 1 - r / 70) * 0.55
        if dither(x, y, a):
            px[x, y] = (70, 70, 110)
d.ellipse([70, 192, 250, 232], fill=P["rug_edge"])
d.ellipse([73, 194, 247, 230], fill=P["rug"])
d.ellipse([100, 201, 220, 223], fill=P["rug2"])
d.ellipse([122, 206, 198, 218], fill=P["rug"])

# --- The window, and the one climbing in -------------------------------------

rect(14, 64, 82, 140, "trim2")
rect(17, 67, 79, 137, "night")
for y in range(67, 138):
    for x in range(17, 80):
        if dither(x, y, (y - 67) / 71 * 0.6):
            px[x, y] = P["night2"]
for (sx, sy) in [(22, 72), (40, 78), (64, 70), (73, 86), (30, 98), (55, 94), (70, 110)]:
    px[sx, sy] = P["star"]
d.ellipse([58, 74, 70, 86], fill=P["moon"])
d.ellipse([62, 72, 74, 84], fill=P["night"])
rect(47, 67, 49, 137, "trim2")
rect(17, 101, 79, 103, "trim2")
rect(10, 138, 86, 143, "trim")
sprite(30, 124, "green", 2, eyes=P["night"])          # one leg over the sill, coming in

# --- A picture on the wall: a portrait of one of them -------------------------

rect(104, 84, 134, 116, "frame")
rect(107, 87, 131, 113, "frame_in")
sprite(113, 93, "blue", 1)
rect(112, 105, 126, 106, "trim")                          # a little shelf of shoulders
rect(118, 80, 119, 83, "trim2")

# --- The sofa, and the one playing --------------------------------------------

rect(96, 120, 214, 146, "sofa_dark")
rect(100, 124, 210, 146, "sofa")
rect(90, 132, 104, 176, "sofa_dark")
rect(206, 132, 220, 176, "sofa_dark")
rect(92, 132, 102, 136, "sofa_lit")
rect(208, 132, 218, 136, "sofa_lit")
rect(102, 146, 206, 168, "sofa")
rect(102, 146, 206, 149, "sofa_lit")
rect(102, 168, 218, 176, "sofa_dark")
rect(104, 176, 108, 182, "wood_dark")
rect(202, 176, 206, 182, "wood_dark")
rect(110, 128, 132, 146, "cushion")
rect(110, 128, 132, 129, "logo_hi")
sprite(148, 128, "pink", 2, eyes=P["sofa_dark"])
rect(150, 146, 176, 151, "pad")                           # the controller in its feet
rect(150, 151, 156, 154, "pad")
rect(170, 151, 176, 154, "pad")
rect(153, 147, 155, 149, "pad_dark")
rect(171, 147, 173, 148, "pink")
d.line([(176, 150), (190, 158), (205, 170), (226, 176), (240, 172)], fill=P["cord"])

# --- The lamp -------------------------------------------------------------------

rect(251, 94, 253, 166, "lamp_pole")
rect(244, 164, 260, 167, "lamp_pole")
d.polygon([(238, 94), (266, 94), (260, 76), (244, 76)], fill=P["lamp_shade"])
d.polygon([(256, 94), (266, 94), (260, 76), (257, 76)], fill=P["lamp_shade2"])

# --- The TV on its cabinet, the console, the one behind ---------------------------

rect(232, 150, 314, 176, "wood")
rect(232, 150, 314, 152, "wood_dark")
rect(238, 158, 262, 166, "tv_dark")                       # the console, grey, its cord
rect(240, 159, 260, 161, "pad_dark")
sprite(274, 88, "purple", 2, eyes=P["tv_dark"])                # peeking over the top
rect(262, 104, 312, 148, "tv")
rect(266, 108, 304, 142, "screen")
for y in range(108, 143):
    for x in range(266, 305):
        if dither(x, y, 0.18):
            px[x, y] = P["night2"]
for row, colour in ((0, "green"), (1, "blue")):
    for i in range(3):
        for j, line in enumerate(INVADER):
            for k, c in enumerate(line[1:10:2]):
                if c == "X":
                    px[270 + i * 11 + k, 113 + row * 7 + j // 2] = P[colour]
rect(272, 138, 278, 139, "pink")                          # the player's ship on the TV
rect(274, 137, 276, 137, "pink")
rect(306, 110, 309, 113, "tv_dark")
rect(306, 116, 309, 119, "tv_dark")
rect(276, 148, 300, 150, "tv_dark")

# --- A plant, knocked over, and the one responsible --------------------------------

rect(26, 158, 38, 172, "pot")
rect(24, 172, 40, 175, "pot")
d.polygon([(40, 174), (58, 178), (56, 182), (40, 179)], fill=P["soil"])
for (lx, ly) in [(30, 152), (22, 149), (36, 148), (28, 145)]:
    d.ellipse([lx, ly, lx + 7, ly + 11], fill=P["plant"])
    rect(lx + 3, ly + 3, lx + 3, ly + 10, "plant2")
sprite(44, 168, "blue", 1)

# --- The logo -----------------------------------------------------------------------

font = ImageFont.truetype(str(FONT), 30)
d.fontmode = "1"


def logo(text, cy):
    w = d.textlength(text, font=font)
    x = int((W - w) / 2)
    for k in range(5, 0, -1):
        d.text((x + k, cy + k), text, font=font, fill=P["logo_ex2" if k > 2 else "logo_ex"],
               stroke_width=1, stroke_fill=P["logo_line"])
    d.text((x, cy), text, font=font, fill=P["logo"], stroke_width=1, stroke_fill=P["logo_line"])


logo("HOME", 18)        # its top at y 26: inside the title-safe area (TITLE_SAFE), with room
logo("INVADERS", 46)

# --- PRESS START, in a 5x7 font of our own --------------------------------------------

GLYPHS = {
    "P": ["XXXX.", "X...X", "X...X", "XXXX.", "X....", "X....", "X...."],
    "R": ["XXXX.", "X...X", "X...X", "XXXX.", "X.X..", "X..X.", "X...X"],
    "E": ["XXXXX", "X....", "X....", "XXXX.", "X....", "X....", "XXXXX"],
    "S": [".XXXX", "X....", "X....", ".XXX.", "....X", "....X", "XXXX."],
    "T": ["XXXXX", "..X..", "..X..", "..X..", "..X..", "..X..", "..X.."],
    "A": [".XXX.", "X...X", "X...X", "XXXXX", "X...X", "X...X", "X...X"],
    " ": ["....."] * 7,
}


def pixel_text(text, cy, colour, shadow):
    w = len(text) * 6 - 1
    x0 = (W - w) // 2
    for n, ch in enumerate(text):
        for j, row in enumerate(GLYPHS[ch]):
            for i, c in enumerate(row):
                if c == "X":
                    px[x0 + n * 6 + i + 1, cy + j + 1] = P[shadow]
                    px[x0 + n * 6 + i, cy + j] = P[colour]


# The cart draws PRESS START itself, over the rest (it blinks), so the
# room and logo are one picture and PRESS START another: what's under it
# kept now, before it's drawn.
PRESS_START_Y = 202                     # rows 202 to 209, and its shadow 210
background = img.copy()
pixel_text("PRESS START", PRESS_START_Y, "white", "shadow")


def five_bits(v):
    """A channel at the N64's 5 bits (its palettes are RGBA16), as 8 again."""
    return (v >> 3) * 255 // 31


def indexed(picture):
    """The picture as the cart holds it, CI8: 8 bits a pixel, indexes into a
    palette of up to 256 RGBA16 colours, so each colour at 5 bits a channel
    first (the logo's soft edges are most of the colours: 319 at 8 bits,
    131 at 5)."""
    picture = Image.eval(picture, five_bits)
    colours = sorted(set(picture.get_flattened_data()))
    assert len(colours) <= 256, f"{len(colours)} colours: a CI8 picture holds 256"
    out = Image.new("P", picture.size)
    out.putpalette([c for rgb in colours for c in rgb])
    index = {c: n for n, c in enumerate(colours)}
    out.putdata([index[c] for c in picture.get_flattened_data()])
    return out


def cut_out(full, under, box):
    """What drawing changed inside box, on transparency."""
    x0, y0, x1, y1 = box
    out = Image.new("RGBA", (x1 - x0, y1 - y0), (0, 0, 0, 0))
    for y in range(y0, y1):
        for x in range(x0, x1):
            if full.getpixel((x, y)) != under.getpixel((x, y)):
                out.putpixel((x - x0, y - y0), (*full.getpixel((x, y)), 255))
    return out


BUILD.mkdir(exist_ok=True)
img.save(BUILD / "title.png")                                   # the whole screen, to look at
img.resize((W * 3, H * 3), Image.NEAREST).save(BUILD / "title-3x.png")
indexed(background).save(BUILD / "title-room.png")              # for the cart: the room and logo
w = len("PRESS START") * 6                                      # its 65 columns and the shadow's one
x0 = (W - (w - 1)) // 2
cut_out(img, background, (x0, PRESS_START_Y, x0 + w, PRESS_START_Y + 8)).save(BUILD / "title-press-start.png")
print("wrote build/title.png, title-3x.png, title-room.png and title-press-start.png")
