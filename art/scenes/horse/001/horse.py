"""Alex's hobby horse, for the title screen: a child's painted rocking horse
in a rubber horse mask, plastic flowers in its mouth, in a red-brown room
with the sun coming in. Built as an N64 game would have it, rocking gently.

    cd art && uv run --group render scenes/horse/001/horse.py

writes scene.glb beside it (REQUIREMENTS.md), and its textures in
build/scenes/horse-001/ to look at.

The first scene with cut-out textures (the mane, the flowers) and with
something that moves: the horse is under an empty named rocker, at the
centre of its bows' curve, whose extras give its swing (software/player/src/title/scene.h).

Blender's axes: the horse faces +Y, its right is +X, Z up, its bows' lowest
point on the floor at the origin. The wall is to its left (-X), the camera
in front and to its right, looking back past its head, as in the photo."""

import math
import random
from pathlib import Path

import bpy
import numpy as np
from PIL import Image

ART = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent / "scene.glb"
BUILD = ART / "build" / "scenes" / "horse-001"
BUILD.mkdir(parents=True, exist_ok=True)

random.seed(2017_05_01)
np.random.seed(2017_05_01)

# ---------------------------------------------------------------------------
# Where things are, in metres

CAMERA = (1.3, 0.72, 0.6)
LOOK_AT = (0.0, 0.08, 0.36)
FOCUS = (0.0, 0.05, 0.4)

# The rocking: about the centre of the bows' curve, gently.
BOW_RADIUS = 1.1
BOW_HALF_ANGLE = math.radians(32)
SWING_DEGREES = 4.0
SWING_SECONDS = 2.8

# The room
WALL_X = -0.42
ROOM_Y = (-6.0, 6.0)
FLOOR_X1 = 2.2
BASEBOARD = (0.11, 0.015)       # height, how far it stands out
SILL = (0.74, 0.80, 0.07)       # its underside, its top, how far it stands out
WINDOW_FRAME_TOP = 0.86
WINDOW_TOP = 2.3
WALL_TOP = 2.7

# ---------------------------------------------------------------------------
# Colours (linear, as glTF and Cycles want them)


def srgb(hex_colour):
    out = []
    for i in (0, 2, 4):
        s = int(hex_colour[i:i + 2], 16) / 255
        out.append(s / 12.92 if s <= 0.04045 else ((s + 0.055) / 1.055) ** 2.4)
    return tuple(out)


WHITE = (1.0, 1.0, 1.0)
COLOURS = {
    "wall": srgb("7a3a2a"),
    "paint": srgb("e8e2d8"),        # the baseboard, the sill
    "window_wood": srgb("8a5a38"),
    "carpet": srgb("bdb4a2"),
    "bow": srgb("6e1e1c"),
    "leg": srgb("1e1e22"),
    "hoof": srgb("b03a30"),
    "seat": srgb("a83a30"),
    "body": srgb("3a2a22"),
    "stem": srgb("a8b080"),
    "green": srgb("b4dc4c"),
    "yellow": srgb("f0c040"),
    "white_flower": srgb("f6f6f0"),
}

# ---------------------------------------------------------------------------
# Textures


def save_texture(name, pixels, alpha=None):
    pixels = np.clip(np.round(pixels), 0, 255).astype(np.uint8)
    if alpha is not None:
        a = np.clip(np.round(alpha), 0, 255).astype(np.uint8)
        if pixels.ndim == 2:
            pixels = np.stack([pixels] * 3, axis=-1)
        pixels = np.concatenate([pixels, a[..., None]], axis=-1)
        mode = "RGBA"
    else:
        mode = "L" if pixels.ndim == 2 else "RGB"
    path = BUILD / f"{name}.png"
    Image.fromarray(pixels, mode).save(path)
    Image.fromarray(pixels, mode).resize((pixels.shape[1] * 8, pixels.shape[0] * 8), Image.NEAREST).save(
        BUILD / f"{name}-8x.png")
    return path


def smooth_noise(height, width, cells_y, cells_x=None):
    cells_x = cells_x or cells_y
    grid = np.random.rand(cells_y, cells_x)
    ys = np.arange(height) * cells_y / height
    xs = np.arange(width) * cells_x / width
    y0 = np.floor(ys).astype(int)
    x0 = np.floor(xs).astype(int)
    fy = (ys - y0)[:, None]
    fx = (xs - x0)[None, :]
    fy = fy * fy * (3 - 2 * fy)
    fx = fx * fx * (3 - 2 * fx)
    y1 = (y0 + 1) % cells_y
    x1 = (x0 + 1) % cells_x
    a = grid[y0][:, x0]
    b = grid[y0][:, x1]
    c = grid[y1][:, x0]
    d = grid[y1][:, x1]
    return a * (1 - fx) * (1 - fy) + b * fx * (1 - fy) + c * (1 - fx) * fy + d * fx * fy


def disc(shape, cx, cy, rx, ry):
    """Where an ellipse is, in an array of rows and columns (texel centres)."""
    ys, xs = np.mgrid[0:shape[0], 0:shape[1]] + 0.5
    return ((xs - cx) / rx) ** 2 + ((ys - cy) / ry) ** 2 <= 1.0


BOW_REPEAT = 0.12               # metres of bow to one scallop


def bow_texture():
    """The bows' paint, in colour, 32 by 16: dark red, and along the middle
    of the outside, a chain of yellow scallops (one to the repeat), drawn
    at least two texels thick so they hold at their size on the screen.
    Row 0 (the top) is plain red, for the bows' other faces."""
    red = np.array([110, 30, 28], dtype=float)
    yellow = np.array([216, 176, 72], dtype=float)
    t = np.zeros((16, 32, 3))
    t[:] = red
    for x in range(32):
        # a scallop: a half circle hanging from a line
        u = (x + 0.5) / 32
        depth = math.sqrt(max(0.0, 1 - (2 * u - 1) ** 2))
        y_low = 6 + 5 * depth
        for y in range(16):
            if y_low - 2.2 <= y + 0.5 <= y_low:
                t[y, x] = yellow
    t[5:7, :] = yellow
    t[0:2, :] = red
    return save_texture("bow", t * (1 + 0.06 * (np.random.rand(16, 32, 1) - 0.5)))


def backrest_texture():
    """The backrest's painting, in colour, 32 by 32: a red field edged in
    yellow, a flower in the middle (pink and white petals, a yellow eye),
    green leaves either side and a stem below."""
    red = np.array([168, 58, 48], dtype=float)
    yellow = np.array([230, 196, 112], dtype=float)
    pink = np.array([224, 112, 160], dtype=float)
    white = np.array([244, 236, 236], dtype=float)
    green = np.array([70, 140, 60], dtype=float)
    t = np.zeros((32, 32, 3))
    t[:] = red
    border = np.zeros((32, 32), bool)
    border[:3, :] = border[-3:, :] = border[:, :3] = border[:, -3:] = True
    t[border] = yellow
    for side in (-1, 1):
        t[disc((32, 32), 16 + side * 6.5, 18, 3.5, 2.0)] = green
    t[21:27, 15:17] = green
    t[disc((32, 32), 16, 13, 7.0, 7.0)] = white
    t[disc((32, 32), 16, 13, 5.0, 5.0)] = pink
    t[disc((32, 32), 16, 13, 2.2, 2.2)] = yellow
    return save_texture("backrest", t)


def head_texture():
    """The mask, in colour, 64 by 32. The left half is the eye, drawn on the
    patch of the head round each eye; the right half is the rest of the
    head, wrapped round it: tan, darker underneath, the muzzle black."""
    tan = np.array([150, 112, 76], dtype=float)
    dark = np.array([104, 74, 50], dtype=float)
    black = np.array([32, 30, 30], dtype=float)
    t = np.zeros((32, 64, 3))
    # The eye's patch (texels 0-31 across, the head's length; down, from the
    # top of the patch to its middle line).
    eye = t[:, :32]
    eye[:] = tan
    eye[disc((32, 32), 15, 13, 9.5, 8.0)] = np.array([236, 230, 220])
    eye[disc((32, 32), 15, 13, 7.0, 6.0)] = np.array([70, 48, 34])
    eye[disc((32, 32), 15, 13, 4.0, 4.0)] = np.array([12, 10, 10])
    eye[disc((32, 32), 12.5, 10.5, 1.5, 1.5)] = np.array([248, 248, 248])
    eye[24:, :] = eye[24:, :] * 0.92
    # The rest: columns round the head (from its right side, over the top,
    # down its left, under), rows along it, from the back (the top row) to
    # the nose (the bottom).
    rest = t[:, 32:]
    for x in range(32):
        around = (x + 0.5) / 32                 # 0 at the right side, a quarter at the top
        under = math.sin(2 * math.pi * around) < -0.3
        rest[:, x] = dark if under else tan
    rest[18:, :] = black                        # the muzzle, from ring 4 on
    rest[17, :] = rest[17, :] * 0.6
    rest *= 1 + 0.08 * (smooth_noise(32, 32, 4)[..., None] - 0.5)
    return save_texture("head", t)


def mane_texture():
    """Shaggy ginger fur, cut out: strands from the top row (where it's
    fixed) down, each its own length, so the lower edge is ragged."""
    ginger = np.array([184, 136, 92], dtype=float)
    t = np.zeros((32, 32, 3))
    alpha = np.zeros((32, 32))
    for x in range(32):
        length = random.randint(16, 32)
        shade = 0.8 + 0.4 * random.random()
        t[:, x] = ginger * shade
        alpha[:length, x] = 255
    t *= 1 + 0.2 * (np.random.rand(32, 32, 1) - 0.5)
    # fill the cut-out texels with their neighbour's colour, so filtering
    # at the edges doesn't bring in black
    return save_texture("mane", t, alpha)


def flower_texture():
    """A chrysanthemum seen face on, cut out, grey (its colour is its
    vertices'): many thin petals from the middle, a darker eye."""
    t = np.zeros((32, 32))
    alpha = np.zeros((32, 32))
    ys, xs = np.mgrid[0:32, 0:32] + 0.5
    dx, dy = xs - 16, ys - 16
    r = np.hypot(dx, dy)
    a = np.arctan2(dy, dx)
    petals = 0.5 + 0.5 * np.cos(a * 14)
    reach = 11 + 4 * petals
    inside = r < reach
    alpha[inside] = 255
    t[:] = 235 - 60 * (r < 4) - 25 * (1 - petals)
    return save_texture("flower", t, alpha)


def carpet_detail():
    """The carpet's pile, for the floor's baked texture."""
    return 1.0 + 0.06 * (smooth_noise(64, 64, 16) - 0.5) + 0.05 * (np.random.rand(64, 64) - 0.5)


def trees_texture():
    """The window: trees in sun beyond, a wooden bar at its edge (one pane
    to the repeat, the bar three texels, so it's a couple of pixels)."""
    light = np.array([170, 214, 128], dtype=float)
    deep = np.array([72, 112, 56], dtype=float)
    sky = np.array([220, 236, 230], dtype=float)
    wood = np.array([138, 90, 56], dtype=float)
    leaves = smooth_noise(32, 64, 6, 12)
    t = deep * (1 - leaves[..., None]) + light * leaves[..., None]
    t[:6] = sky * 0.6 + t[:6] * 0.4
    t[:, :3] = wood
    t[-3:, :] = wood
    return save_texture("trees", t)


# ---------------------------------------------------------------------------
# Surfaces: triangles in groups, each vertex with its UV and its colour.


class Surface:
    def __init__(self, name, colour=WHITE, texture=None, on_horse=True):
        self.name = name
        self.texture = texture
        self.on_horse = on_horse
        self.vertices = []
        self.uvs = []
        self.colours = []           # the surface's own colour at each vertex
        self.faces = []

    def add(self, vertices, uvs, triangles, facing=None, colour=WHITE):
        first = len(self.vertices)
        self.vertices += [tuple(map(float, v)) for v in vertices]
        self.uvs += [tuple(uv) for uv in uvs]
        self.colours += [tuple(colour)] * len(vertices)
        for t in triangles:
            face = [first + k for k in t]
            if facing is not None:
                p0, p1, p2 = (np.array(self.vertices[k]) for k in face)
                normal = np.cross(p1 - p0, p2 - p0)
                f = facing(np.mean([p0, p1, p2], axis=0)) if callable(facing) else np.array(facing)
                if np.dot(normal, f) < 0:
                    face.reverse()
            self.faces.append(face)

    def quad(self, a, b, c, d, uv=((0, 0), (1, 0), (1, 1), (0, 1)), facing=None, colour=WHITE):
        self.add([a, b, c, d], uv, [[0, 1, 2], [0, 2, 3]], facing, colour)

    def triangle_count(self):
        return len(self.faces)


def box(surface, corners, colour, facing_out=True, skip=()):
    """A box from its eight corners (bottom four, then top four, the same
    way round); its faces facing out; `skip` names faces left off."""
    b0, b1, b2, b3, t0, t1, t2, t3 = [np.array(c) for c in corners]
    centre = np.mean([b0, b1, b2, b3, t0, t1, t2, t3], axis=0)
    out = (lambda p: p - centre)
    faces = {"bottom": (b0, b1, b2, b3), "top": (t0, t1, t2, t3), "side0": (b0, b1, t1, t0),
             "side1": (b1, b2, t2, t1), "side2": (b2, b3, t3, t2), "side3": (b3, b0, t0, t3)}
    for name, (a, b, c, d) in faces.items():
        if name not in skip:
            surface.quad(a, b, c, d, facing=out, colour=colour)


def rod(surface, start, end, size, colour, skip_ends=False):
    """A square rod from start to end."""
    start, end = np.array(start, float), np.array(end, float)
    axis = end - start
    axis /= np.linalg.norm(axis)
    side = np.cross(axis, (0, 0, 1))
    if np.linalg.norm(side) < 1e-6:
        side = np.cross(axis, (1, 0, 0))
    side /= np.linalg.norm(side)
    up = np.cross(side, axis)
    h = size / 2
    ring = [side * h + up * h, -side * h + up * h, -side * h - up * h, side * h - up * h]
    corners = [start + r for r in ring] + [end + r for r in ring]
    box(surface, corners, colour, skip=("bottom", "top") if skip_ends else ())


# ---------------------------------------------------------------------------
# The horse


def bow_point(angle, radius, x):
    """A point on a bow: at `angle` round from its lowest point, `radius`
    from the curve's centre (BOW_RADIUS is its underside, on the floor)."""
    return (x, radius * math.sin(angle), BOW_RADIUS - radius * math.cos(angle))


BOW_X = 0.16
BOW_THICK = 0.025
BOW_DEEP = 0.06
BOW_SEGMENTS = 10


def build_bows(s):
    """The two bows: curved rails, their outsides painted with scallops."""
    for side in (-1, 1):
        x_in, x_out = side * (BOW_X - BOW_THICK / 2), side * (BOW_X + BOW_THICK / 2)
        angles = np.linspace(-BOW_HALF_ANGLE, BOW_HALF_ANGLE, BOW_SEGMENTS + 1)
        lengths = BOW_RADIUS * (angles - angles[0])
        for i in range(BOW_SEGMENTS):
            a0, a1 = angles[i], angles[i + 1]
            u0, u1 = lengths[i] / BOW_REPEAT, lengths[i + 1] / BOW_REPEAT
            r_low, r_high = BOW_RADIUS, BOW_RADIUS - BOW_DEEP
            plain = ((u0, 0.97), (u1, 0.97), (u1, 0.97), (u0, 0.97))      # the red top row
            # outside: the painted face, the scallops across its depth
            s.quad(bow_point(a0, r_low, x_out), bow_point(a1, r_low, x_out),
                   bow_point(a1, r_high, x_out), bow_point(a0, r_high, x_out),
                   ((u0, 0.0), (u1, 0.0), (u1, 1.0), (u0, 1.0)), facing=(side, 0, 0))
            s.quad(bow_point(a0, r_low, x_in), bow_point(a1, r_low, x_in),
                   bow_point(a1, r_high, x_in), bow_point(a0, r_high, x_in), plain, facing=(-side, 0, 0))
            centre = np.array((0, 0, BOW_RADIUS))
            s.quad(bow_point(a0, r_low, x_in), bow_point(a1, r_low, x_in),
                   bow_point(a1, r_low, x_out), bow_point(a0, r_low, x_out), plain,
                   facing=lambda p: p - centre)
            s.quad(bow_point(a0, r_high, x_in), bow_point(a1, r_high, x_in),
                   bow_point(a1, r_high, x_out), bow_point(a0, r_high, x_out), plain,
                   facing=lambda p: centre - p)
        for a, sign in ((angles[0], -1), (angles[-1], 1)):
            s.quad(bow_point(a, BOW_RADIUS, x_in), bow_point(a, BOW_RADIUS, x_out),
                   bow_point(a, BOW_RADIUS - BOW_DEEP, x_out), bow_point(a, BOW_RADIUS - BOW_DEEP, x_in),
                   ((0, 0.97),) * 4, facing=(0, sign, 0))


def bow_top(y):
    """The height of the bows' top at y along them."""
    a = math.asin(y / (BOW_RADIUS - BOW_DEEP))
    return BOW_RADIUS - (BOW_RADIUS - BOW_DEEP) * math.cos(a)


def build_frame(s):
    """The bars between the bows, the legs (black, red hooves), the body
    under the mask, the seat; all plain, coloured by their vertices."""
    for y in (-0.36, 0.34):
        z = bow_top(y) + 0.011
        rod(s, (-BOW_X + BOW_THICK / 2, y, z), (BOW_X - BOW_THICK / 2, y, z), 0.022, COLOURS["seat"],
            skip_ends=True)
    for side in (-1, 1):
        for foot_y, top in ((0.30, (side * 0.07, 0.15, 0.37)), (-0.30, (side * 0.08, -0.19, 0.41))):
            foot = np.array((side * BOW_X, foot_y, bow_top(foot_y)))
            top = np.array(top)
            hoof_top = foot + (top - foot) * (0.05 / np.linalg.norm(top - foot))
            rod(s, foot, hoof_top, 0.055, COLOURS["hoof"], skip_ends=True)
            rod(s, hoof_top, top, 0.055, COLOURS["leg"], skip_ends=True)
    # The body under the mask, and the seat behind it.
    box(s, [(-0.045, -0.24, 0.36), (0.045, -0.24, 0.36), (0.045, 0.16, 0.34), (-0.045, 0.16, 0.34),
            (-0.045, -0.24, 0.42), (0.045, -0.24, 0.42), (0.045, 0.16, 0.42), (-0.045, 0.16, 0.42)],
        COLOURS["body"], skip=("side0",))
    box(s, [(-0.12, -0.36, 0.42), (0.12, -0.36, 0.42), (0.12, -0.10, 0.42), (-0.12, -0.10, 0.42),
            (-0.12, -0.36, 0.44), (0.12, -0.36, 0.44), (0.12, -0.10, 0.44), (-0.12, -0.10, 0.44)],
        COLOURS["seat"])


def build_backrest(painted, plain):
    """The backrest, leaning back a little: its front, where the rider
    leans, painted (the camera's in front); its edges and back plain red."""
    y0, y1 = -0.355, -0.335     # inside the seat's top, not on its back edge
    lean = 0.04
    bottom, top = 0.44, 0.69
    w = 0.11        # inside the seat's edges (and off its top's diagonal), so no corner is on them
    corners = [(-w, y0, bottom), (w, y0, bottom), (w, y1, bottom), (-w, y1, bottom),
               (-w, y0 - lean, top), (w, y0 - lean, top), (w, y1 - lean, top), (-w, y1 - lean, top)]
    c = [np.array(p) for p in corners]
    painted.quad(c[3], c[2], c[6], c[7], ((1, 0), (0, 0), (0, 1), (1, 1)), facing=(0, 1, 0.2))
    box(plain, corners, COLOURS["seat"], skip=("side2", "bottom"))


# The mask: rings along it, from the back of the head to the nose: (y,
# the middle's height, half its width, half its height). As in the photo,
# it's big for the horse under it: a person's mask on a child's rocker.
HEAD_SCALE = 1.3
HEAD_CENTRE = (0.12, 0.47)      # (y, z) it's made bigger about (back over the seat's front)
HEAD_LIFT = 0.05
HEAD_RINGS = [(HEAD_CENTRE[0] + (y - HEAD_CENTRE[0]) * HEAD_SCALE,
               HEAD_CENTRE[1] + (z - HEAD_CENTRE[1]) * HEAD_SCALE + HEAD_LIFT,
               hw * HEAD_SCALE, hh * HEAD_SCALE) for y, z, hw, hh in [
    (-0.10, 0.47, 0.085, 0.14),
    (-0.02, 0.49, 0.11, 0.17),
    (0.07, 0.50, 0.12, 0.17),
    (0.17, 0.49, 0.11, 0.15),
    (0.27, 0.465, 0.09, 0.12),
    (0.35, 0.44, 0.075, 0.10),
    (0.42, 0.42, 0.06, 0.08),
    (0.46, 0.41, 0.04, 0.055),
]]
AROUND = 12                     # points round each ring, from the head's right side, over the top
EYE_RING = 1                    # the eyes: between this ring and the next,
EYE_SEGMENTS = {0: 1, 1: 1, 4: -1, 5: -1}       # on these segments round it (1: right, -1: left)
EAR_SEGMENTS = (2, 4)           # the ears: between rings 0 and 1, on these
MANE_SEGMENTS = range(1, 6)     # the mane hangs from ring 0's top half


def ring_point(i, k):
    y, z, hw, hh = HEAD_RINGS[i]
    a = 2 * math.pi * k / AROUND
    return np.array((hw * math.cos(a), y, z + hh * math.sin(a)))


HEAD_TURN = math.radians(-12)   # the mask turned a little toward the wall, its side to the camera, as in the photo
HEAD_PIVOT_Y = 0.1


def turn_head(surface, first):
    """Turns a surface's vertices from `first` on about the upright through
    the mask's pivot, its nose toward +X."""
    c, s = math.cos(HEAD_TURN), math.sin(HEAD_TURN)
    for i in range(first, len(surface.vertices)):
        x, y, z = surface.vertices[i]
        dy = y - HEAD_PIVOT_Y
        surface.vertices[i] = (x * c + dy * s, HEAD_PIVOT_Y - x * s + dy * c, z)


def build_head(head, mane):
    """The mask, as rings joined round; the eyes painted on a patch of it;
    the ears as points over two of its quads; the mane, cut-out cards
    hanging from the back of its top, and standing along its ridge."""
    rings = len(HEAD_RINGS)
    centre = lambda p: p - np.array((0.0, p[1], HEAD_RINGS[2][1]))

    def body_uv(i, k):
        return (0.5 + 0.5 * k / AROUND, 1.0 - i / (rings - 1))

    for i in range(rings - 1):
        for k in range(AROUND):
            corners = [ring_point(i, k), ring_point(i, k + 1), ring_point(i + 1, k + 1), ring_point(i + 1, k)]
            if i == 0 and k in EAR_SEGMENTS:
                # an ear: a point over this quad, back and out
                mid = np.mean(corners, axis=0)
                normal = mid - np.array((0.0, mid[1], HEAD_RINGS[2][1]))
                normal /= np.linalg.norm(normal)
                tip = mid + normal * 0.07 + np.array((0, -0.06, 0))
                uvs = [body_uv(i, k), body_uv(i, k + 1), body_uv(i + 1, k + 1), body_uv(i + 1, k)]
                tip_uv = tuple(np.mean(uvs, axis=0))
                for j in range(4):
                    head.add([corners[j], corners[(j + 1) % 4], tip], [uvs[j], uvs[(j + 1) % 4], tip_uv], [[0, 1, 2]],
                             facing=lambda p, m=mid: p - m + normal * 0.01)
                continue
            if i == EYE_RING and k in EYE_SEGMENTS:
                y0, y1 = HEAD_RINGS[i][0], HEAD_RINGS[i + 1][0]

                def eye_uv(p, kk):
                    u = (p[1] - y0) / (y1 - y0)
                    v = math.sin(2 * math.pi * kk / AROUND) / math.sin(math.radians(60))
                    return (0.5 * u, v)
                uvs = [eye_uv(corners[0], k), eye_uv(corners[1], k + 1), eye_uv(corners[2], k + 1),
                       eye_uv(corners[3], k)]
            else:
                uvs = [body_uv(i, k), body_uv(i, k + 1), body_uv(i + 1, k + 1), body_uv(i + 1, k)]
            head.quad(*corners, uv=uvs, facing=centre)
    # The back of the head, and the nose: closed.
    for i, toward in ((0, -1), (rings - 1, 1)):
        y, z, _, _ = HEAD_RINGS[i]
        middle = np.array((0.0, y + toward * 0.02, z))
        for k in range(AROUND):
            head.add([ring_point(i, k), ring_point(i, k + 1), middle],
                     [body_uv(i, k), body_uv(i, k + 1), body_uv(i, k + 0.5)], [[0, 1, 2]], facing=(0, toward, 0))

    # The mane: cards hanging back and down from the back of the head's top
    # half, on its own vertices; and three standing along the ridge.
    for k in MANE_SEGMENTS:
        a, b = ring_point(0, k), ring_point(0, k + 1)
        hang = np.array((0.0, -0.11, -0.08))
        out_a = (a - np.array((0, a[1], HEAD_RINGS[0][1]))) * 0.4
        out_b = (b - np.array((0, b[1], HEAD_RINGS[0][1]))) * 0.4
        mane.add([a, b, b + hang + out_b, a + hang + out_a], [(0, 1), (1, 1), (1, 0), (0, 0)], [[0, 1, 2], [0, 2, 3]])
    top = AROUND // 4
    for i in range(1, 3):
        a, b = ring_point(i, top), ring_point(i + 1, top)
        rise = np.array((0.0, -0.06, 0.11))
        mane.add([b, a, a + rise, b + rise], [(0, 1), (1, 1), (1, 0), (0, 0)], [[0, 1, 2], [0, 2, 3]])


FLOWERS = [
    # centre, colour, size: round the muzzle, in its mouth
    ((0.15, 0.40, 0.47), "green", 0.2),
    ((0.11, 0.52, 0.33), "yellow", 0.19),
    ((-0.08, 0.60, 0.55), "white_flower", 0.2),
]


def build_flowers(flowers, stems):
    """Each flower: three cards through its middle, square to each other,
    so it's round from anywhere; the stems, thin rods through the mouth."""
    for centre, colour, size in FLOWERS:
        c = np.array(centre)
        h = size / 2
        uv = ((0, 0), (1, 0), (1, 1), (0, 1))
        for u, v in (((h, 0, 0), (0, 0, h)), ((0, h, 0), (0, 0, h)), ((h, 0, 0), (0, h, 0))):
            u, v = np.array(u), np.array(v)
            flowers.quad(c - u - v, c + u - v, c + u + v, c - u + v, uv, colour=COLOURS[colour])
    rod(stems, (0.38, 0.16, 0.3), (-0.14, 0.55, 0.45), 0.008, COLOURS["stem"])
    rod(stems, (0.06, 0.48, 0.44), (-0.2, 0.74, 0.56), 0.008, COLOURS["stem"])


# ---------------------------------------------------------------------------
# The room: a wall with a baseboard, a sill, a window; the carpet.

FLOOR_RECT = ((WALL_X + BASEBOARD[1], FLOOR_X1), ROOM_Y)


def build_room(floor, paint, wall, wood, window, upper_wall):
    y0, y1 = ROOM_Y
    xb = WALL_X + BASEBOARD[1]
    hb = BASEBOARD[0]
    # the carpet: one quad; its light is its texture's
    floor.quad((xb, y0, 0), (FLOOR_X1, y0, 0), (FLOOR_X1, y1, 0), (xb, y1, 0), facing=(0, 0, 1))
    # the baseboard: its face, its top
    paint.quad((xb, y0, 0), (xb, y1, 0), (xb, y1, hb), (xb, y0, hb), facing=(1, 0, 0))
    paint.quad((WALL_X, y0, hb), (xb, y0, hb), (xb, y1, hb), (WALL_X, y1, hb), facing=(0, 0, 1))
    # the wall, up to the sill's underside
    s_under, s_top, s_out = SILL
    wall.quad((WALL_X, y0, hb), (WALL_X, y1, hb), (WALL_X, y1, s_under), (WALL_X, y0, s_under), facing=(1, 0, 0))
    # the sill: underside, face, top
    xs = WALL_X + s_out
    paint.quad((WALL_X, y0, s_under), (xs, y0, s_under), (xs, y1, s_under), (WALL_X, y1, s_under), facing=(0, 0, -1))
    paint.quad((xs, y0, s_under), (xs, y1, s_under), (xs, y1, s_top), (xs, y0, s_top), facing=(1, 0, 0))
    paint.quad((WALL_X, y0, s_top), (xs, y0, s_top), (xs, y1, s_top), (WALL_X, y1, s_top), facing=(0, 0, 1))
    # the window's frame, its glass (the trees), the wall above
    wood.quad((WALL_X, y0, s_top), (WALL_X, y1, s_top), (WALL_X, y1, WINDOW_FRAME_TOP),
              (WALL_X, y0, WINDOW_FRAME_TOP), facing=(1, 0, 0))
    pane = 1.0
    window.quad((WALL_X, y0, WINDOW_FRAME_TOP), (WALL_X, y1, WINDOW_FRAME_TOP), (WALL_X, y1, WINDOW_TOP),
                (WALL_X, y0, WINDOW_TOP), ((y0 / pane, 0), (y1 / pane, 0), (y1 / pane, 1), (y0 / pane, 1)),
                facing=(1, 0, 0))
    upper_wall.quad((WALL_X, y0, WINDOW_TOP), (WALL_X, y1, WINDOW_TOP), (WALL_X, y1, WALL_TOP),
                    (WALL_X, y0, WALL_TOP), facing=(1, 0, 0))


# ---------------------------------------------------------------------------
# Blender


def make_object(surface):
    mesh = bpy.data.meshes.new(surface.name)
    mesh.from_pydata(surface.vertices, [], surface.faces)
    mesh.update()
    uv = mesh.uv_layers.new(name="UVMap")
    for loop in mesh.loops:
        uv.data[loop.index].uv = surface.uvs[loop.vertex_index]
    colours = mesh.color_attributes.new(name="Col", type="FLOAT_COLOR", domain="CORNER")
    mesh.color_attributes.active_color = colours
    obj = bpy.data.objects.new(surface.name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def bake_material(name, albedo):
    material = bpy.data.materials.new(name + "_bake")
    material.use_nodes = True
    bsdf = material.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (*albedo, 1.0)
    bsdf.inputs["Roughness"].default_value = 1.0
    return material


IMAGES = {}


def export_material(name, image_path, repeat=True):
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    nodes = material.node_tree.nodes
    bsdf = nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (1.0, 1.0, 1.0, 1.0)
    if image_path is not None:
        if image_path not in IMAGES:
            IMAGES[image_path] = bpy.data.images.load(str(image_path))
            IMAGES[image_path].colorspace_settings.name = "sRGB"
        node = nodes.new("ShaderNodeTexImage")
        node.image = IMAGES[image_path]
        node.interpolation = "Linear"
        node.extension = "REPEAT" if repeat else "EXTEND"
        material.node_tree.links.new(node.outputs["Color"], bsdf.inputs["Base Color"])
        material.node_tree.links.new(node.outputs["Alpha"], bsdf.inputs["Alpha"])
    return material


def setup_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 256
    from mathutils import Vector

    world = bpy.data.worlds.new("world")
    world.use_nodes = True
    background = world.node_tree.nodes["Background"]
    background.inputs["Color"].default_value = (0.75, 0.85, 1.0, 1.0)
    background.inputs["Strength"].default_value = 1.2
    scene.world = world

    # The sun, low, through the window behind the horse, onto the carpet.
    sun_data = bpy.data.lights.new("sun", type="SUN")
    sun_data.energy = 5.0
    sun_data.angle = math.radians(2)
    sun_data.color = (1.0, 0.95, 0.85)
    sun = bpy.data.objects.new("sun", sun_data)
    toward = np.array((-0.62, 0.3, 0.6))
    sun.rotation_euler = Vector(-toward).to_track_quat("-Z", "Y").to_euler()
    scene.collection.objects.link(sun)

    # The room's own light, from the camera's side.
    fill_data = bpy.data.lights.new("fill", type="AREA")
    fill_data.size = 2.0
    fill_data.energy = 60.0
    fill = bpy.data.objects.new("fill", fill_data)
    fill.location = (2.4, -1.6, 2.2)
    fill.rotation_euler = Vector((-1.0, 0.7, -0.8)).to_track_quat("-Z", "Y").to_euler()
    scene.collection.objects.link(fill)

    camera_data = bpy.data.cameras.new("camera")
    camera_data.sensor_fit = "VERTICAL"
    camera_data.angle_y = math.radians(50)
    camera_data.clip_start = 0.1
    camera_data.clip_end = 20.0
    camera = bpy.data.objects.new("camera", camera_data)
    camera.location = CAMERA
    camera.rotation_euler = Vector(np.array(LOOK_AT) - np.array(CAMERA)).to_track_quat("-Z", "Y").to_euler()
    scene.collection.objects.link(camera)
    scene.camera = camera

    focus = bpy.data.objects.new("focus", None)
    focus.location = FOCUS
    scene.collection.objects.link(focus)

    rocker = bpy.data.objects.new("rocker", None)
    rocker.location = (0.0, 0.0, BOW_RADIUS)
    rocker["swing_degrees"] = SWING_DEGREES
    rocker["swing_seconds"] = SWING_SECONDS
    rocker["roll_radius"] = BOW_RADIUS
    scene.collection.objects.link(rocker)
    return scene, rocker


def loop_colours(obj):
    attribute = obj.data.color_attributes["Col"]
    values = np.zeros(len(attribute.data) * 4)
    attribute.data.foreach_get("color", values)
    return values.reshape(-1, 4)


def set_loop_colours(obj, colours):
    obj.data.color_attributes["Col"].data.foreach_set("color", colours.reshape(-1))


def luminance(light):
    return light[..., :3] @ np.array([0.2126, 0.7152, 0.0722])


def to_srgb(v):
    v = np.clip(v, 0.0, 1.0)
    return np.where(v <= 0.0031308, v * 12.92, 1.055 * np.power(v, 1 / 2.4) - 0.055)


BAKED_SIZE = 64
BAKE_FINER = 4


def bake_floor(scene, floor, objects):
    """The carpet's light into an image (the sun's patch has a sharp edge,
    which vertices can't carry), averaged down to 64 by 64 and multiplied by
    the pile; the carpet's colour on its vertices."""
    size = BAKED_SIZE * BAKE_FINER
    image = bpy.data.images.new("floor_bake", size, size, float_buffer=True)
    node = floor.data.materials[0].node_tree.nodes.new("ShaderNodeTexImage")
    node.image = image
    floor.data.materials[0].node_tree.nodes.active = node
    (u0, u1), (v0, v1) = FLOOR_RECT
    uv = floor.data.uv_layers["UVMap"]
    for loop in floor.data.loops:
        x, y, _ = floor.data.vertices[loop.vertex_index].co
        uv.data[loop.index].uv = ((x - u0) / (u1 - u0), (y - v0) / (v1 - v0))
    bpy.ops.object.select_all(action="DESELECT")
    floor.select_set(True)
    bpy.context.view_layer.objects.active = floor
    scene.cycles.samples = 64
    bpy.ops.object.bake(type="DIFFUSE", pass_filter={"DIRECT", "INDIRECT"}, target="IMAGE_TEXTURES", margin=16)
    pixels = np.zeros(size * size * 4, dtype=np.float32)
    image.pixels.foreach_get(pixels)
    light = luminance(pixels.reshape(size, size, 4))
    light = light.reshape(BAKED_SIZE, BAKE_FINER, BAKED_SIZE, BAKE_FINER).mean(axis=(1, 3))[::-1]
    relative = light / float(np.median(light)) * carpet_detail()
    brightest = float(np.percentile(relative, 99.5))
    target = np.array(COLOURS["carpet"])
    y = float(luminance(target))
    grey = to_srgb(y * relative) / to_srgb(y * brightest)
    path = save_texture("floor", 255 * np.clip(grey, 0.0, 1.0))
    return path, np.clip(target * brightest, 0, 1)


def parent_to(obj, parent):
    obj.parent = parent
    obj.matrix_parent_inverse = parent.matrix_world.inverted()


def main():
    scene, rocker = setup_scene()
    textures = {"bow": bow_texture(), "backrest": backrest_texture(), "head": head_texture(),
                "mane": mane_texture(), "flower": flower_texture(), "trees": trees_texture()}

    s = {
        "bows": Surface("bows", texture="bow"),
        "frame": Surface("frame"),
        "backrest": Surface("backrest", texture="backrest"),
        "head": Surface("head", texture="head"),
        "mane": Surface("mane", texture="mane"),
        "flowers": Surface("flowers", texture="flower"),
        "stems": Surface("stems"),
        "floor": Surface("floor", texture="floor", on_horse=False),
        "paint": Surface("paint", on_horse=False),
        "wall": Surface("wall", on_horse=False),
        "wood": Surface("wood", on_horse=False),
        "window": Surface("window", texture="trees", on_horse=False),
        "upper_wall": Surface("upper_wall", on_horse=False),
    }
    build_bows(s["bows"])
    build_frame(s["frame"])
    build_backrest(s["backrest"], s["frame"])
    build_head(s["head"], s["mane"])
    build_flowers(s["flowers"], s["stems"])
    for name in ("head", "mane", "flowers", "stems"):
        turn_head(s[name], 0)
    build_room(s["floor"], s["paint"], s["wall"], s["wood"], s["window"], s["upper_wall"])
    print("triangles:", {n: x.triangle_count() for n, x in s.items()},
          "total", sum(x.triangle_count() for x in s.values()))

    # What Cycles sees: each surface's colour as its albedo (a textured one,
    # its texture's typical colour).
    albedo = {"bows": COLOURS["bow"], "frame": COLOURS["leg"], "backrest": COLOURS["seat"],
              "head": srgb("96704c"), "mane": srgb("b8885c"), "flowers": srgb("e0e0b0"),
              "stems": COLOURS["stem"], "floor": COLOURS["carpet"], "paint": COLOURS["paint"],
              "wall": COLOURS["wall"], "wood": COLOURS["window_wood"], "window": WHITE,
              "upper_wall": COLOURS["wall"]}
    objects = {}
    for name, surface in s.items():
        obj = make_object(surface)
        obj.data.materials.append(bake_material(name, albedo[name]))
        objects[name] = obj
    # The window is the trees, outside: it lights nothing and blocks no
    # light. A ceiling, for the bake only, makes the room a room.
    window = objects["window"]
    for attr in ("visible_shadow", "visible_diffuse", "visible_glossy", "visible_transmission"):
        setattr(window, attr, False)
    ceiling = Surface("ceiling", on_horse=False)
    ceiling.quad((WALL_X, ROOM_Y[0], WALL_TOP), (FLOOR_X1 + 1, ROOM_Y[0], WALL_TOP),
                 (FLOOR_X1 + 1, ROOM_Y[1], WALL_TOP), (WALL_X, ROOM_Y[1], WALL_TOP), facing=(0, 0, -1))
    ceiling_obj = make_object(ceiling)
    ceiling_obj.data.materials.append(bake_material("ceiling", srgb("e8e4dc")))

    lit = [objects[n] for n in s if n not in ("window", "floor")]
    bpy.ops.object.select_all(action="DESELECT")
    for obj in lit:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = lit[0]
    scene.cycles.samples = 256
    bpy.ops.object.bake(type="DIFFUSE", pass_filter={"DIRECT", "INDIRECT"}, target="VERTEX_COLORS")
    light = {n: loop_colours(objects[n]) for n in s if n not in ("window", "floor")}
    floor_texture, floor_colour = bake_floor(scene, objects["floor"], objects)
    textures["floor"] = floor_texture
    bpy.data.objects.remove(ceiling_obj)

    # Each corner's colour: its surface's colour (its own, per vertex, for
    # the frame's black, red and the flowers'), lighter or darker as its
    # light is more or less than typical: the head's middle light for the
    # horse, the wall's for the room.
    horse_typical = float(np.median(luminance(light["head"])))
    room_typical = float(np.median(luminance(light["wall"])))
    for name, surface in s.items():
        obj = objects[name]
        n = len(obj.data.loops)
        colours = np.ones((n, 4))
        own = np.array([surface.colours[loop.vertex_index] for loop in obj.data.loops])
        if name == "window":
            pass
        elif name == "floor":
            colours[:, :3] = floor_colour
        else:
            typical = horse_typical if surface.on_horse else room_typical
            if name in ("paint", "wall", "wood", "upper_wall"):
                own = np.tile(albedo[name], (n, 1))
            relative = light[name][:, :3] / typical
            colours[:, :3] = np.clip(relative * own * 0.9, 0.0, 1.0)
        set_loop_colours(obj, colours)
        obj.data.materials.clear()
        path = textures.get(surface.texture) if surface.texture else None
        obj.data.materials.append(export_material(name, path, repeat=name not in ("backrest", "floor")))

    # The horse rocks: its parts under the rocker, joined by material.
    for name, surface in s.items():
        if surface.on_horse:
            parent_to(objects[name], rocker)
    joins = {"horse_plain": ["frame", "stems"], "room_plain": ["paint", "wall", "wood", "upper_wall"]}
    for into, names in joins.items():
        bpy.ops.object.select_all(action="DESELECT")
        for name in names:
            objects[name].select_set(True)
        bpy.context.view_layer.objects.active = objects[names[0]]
        bpy.ops.object.join()
        objects[names[0]].name = into

    bpy.ops.object.select_all(action="DESELECT")
    bpy.ops.export_scene.gltf(
        filepath=str(OUT),
        export_format="GLB",
        export_cameras=True,
        export_lights=False,
        export_yup=True,
        export_normals=False,
        export_vertex_color="ACTIVE",
        export_image_format="AUTO",
        export_extras=True,
    )
    print("wrote", OUT)


main()
