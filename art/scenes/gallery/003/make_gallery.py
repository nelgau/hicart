#!/usr/bin/env python3
"""
make_gallery.py - builds gallery.glb, the room behind the spinning umbrella on
the title screen, and renders preview.png from the camera stored in the file.

    python3 make_gallery.py            # writes gallery.glb and preview.png
    python3 make_gallery.py --guides   # also preview_guides.png (4x, with bands)

Needs only Python 3 and numpy.

What the file holds (see BRIEF.md for the contract):
  * glTF 2.0 binary, metres, +Y up, floor at y = 0
  * node "camera"   - perspective, yfov 0.8727, aspect 1.3333
  * node "umbrella" - empty; scale 1.1 (the stand-in disc is preview only)
  * unlit materials, indexed TRIANGLES, COLOR_0 (linear RGB float) everywhere,
    TEXCOORD_0 where a texture is used, no normals
  * three greyscale 8-bit PNG textures, each texel on one of the 16 levels of
    4-bit grey, so storing them as I4 or I8 gives the same picture

To change the scene, edit the LAYOUT section and run again. Everything
(geometry, culling to the camera, the bake, the preview) follows from it.
"""
import json
import math
import struct
import sys
import zlib

import numpy as np

# --------------------------------------------------------------------------
# LAYOUT
# --------------------------------------------------------------------------
W, H = 320, 240                       # the screen
LOGO_ROWS = (16, 60)                  # the logo's band
START_ROWS = (210, 224)               # "PRESS START"

# Camera. The plinth stands behind the umbrella, so the whole umbrella shows.
# Height and distance are chosen so the umbrella's top clears the logo and the
# plinth's foot ends above the PRESS START band, leaving that band all floor.
# It looks dead level, which keeps every vertical edge on one pixel column.
CAM_POS = np.array([0.0, 0.96, 2.80])
CAM_TARGET = np.array([0.0, 0.96, 0.0])
YFOV = 0.8727
ASPECT = 1.3333
ZNEAR, ZFAR = 0.5, 12.0

UMB_POS = np.array([0.0, 1.0, 0.0])   # umbrella centre
UMB_SCALE = 1.1                       # 1.1 m across, like the real one
UMB_SHADOW = False                    # bake the umbrella's own soft shadow into the room?

WALL_H = 3.0                          # walls run out of the top of the frame
WALL_Y = [0.0, 0.12, 0.40, 1.00, 1.80, WALL_H]

BACK_Z = -0.80                        # back wall plane
SEAM_X = (-0.235, -0.205)             # 3 cm seam between the two back panels
BACK_X0 = -1.30                       # left end (hidden behind the panel)
STRIP_X = (1.40, 1.445)               # bright strip in the right-hand corner
SIDE_X = STRIP_X[1]                   # right-hand wall plane (faces -X)
SIDE_Z1 = 0.90

# Freestanding panel on the left: the front face runs from its right-hand end
# (PANEL_R) off the left of the screen, turned a few degrees.
PANEL_R = np.array([-0.95, -0.12])    # x, z of the front right-hand corner
PANEL_YAW = math.radians(2.0)         # left end nearer the camera
PANEL_LEN = 1.60
PANEL_THICK = 0.22

PLINTH_X = (-0.21, 0.29)
PLINTH_Z = (-0.55, -0.25)           # behind the umbrella, clear of its handle side
PLINTH_H = 0.62

# Floor grid lines. The plinth's footprint and the tape's cell sit on lines.
# The floor runs FLOOR_TUCK behind the back and side walls, so the join is one
# surface cutting another, not two edges that have to meet pixel for pixel.
FLOOR_TUCK = 0.05
FLOOR_X = [-2.3, -2.0, -1.7, -1.45, -1.2, -1.0, -0.82, -0.64, -0.44, -0.31,
           -0.21, 0.04, 0.29, 0.39, 0.58, 0.80, 1.02, 1.20, 1.33, SIDE_X + FLOOR_TUCK]
FLOOR_Z = [BACK_Z - FLOOR_TUCK, -0.68, -0.55, -0.40, -0.25, -0.15, -0.02, 0.10, 0.22, 0.33,
           0.43, 0.51, 0.63, 0.74, 0.90, 1.05]
TAPE_CELL = ((-0.64, -0.44), (0.51, 0.63))   # the floor cell the tape lies in
TAPE_SIZE = (0.115, 0.045)
TAPE_YAW = math.radians(16.0)

SEED = 1998

# One step of grey in the textures. 17 keeps every texel on a level that
# 4-bit grey can hold (255, 238, 221, ...), so I4 and I8 store them alike.
# For finer grain, at the cost of needing 8-bit storage, lower it (8, say).
TEX_STEP = 17

# Texture scale: metres covered by one repeat.
WALL_TILE = 0.5        # 32 texels -> about 1.5 cm a texel, one pixel on the back wall
SHEET_TILE = 0.6       # 32 texels -> about 2 cm a texel
BOARD_TILE = (0.40, 1.60)   # 32 x 64 texels: four 10 cm boards, 1.6 m long


def sheet_edge_x(z):
    """x of the drop sheet's left edge at depth z: boards to the left of it."""
    return (-0.61 - (0.74 - z) * 1.4
            + 0.030 * np.sin(7.3 * z + 1.0) + 0.018 * np.sin(17.0 * z + 0.4))


# --------------------------------------------------------------------------
# Colour
# --------------------------------------------------------------------------
def srgb_to_linear(c):
    c = np.asarray(c, dtype=np.float64)
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def linear_to_srgb(c):
    c = np.clip(np.asarray(c, dtype=np.float64), 0.0, 1.0)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - 0.055)


def hx(s):
    s = s.lstrip('#')
    return np.array([int(s[i:i + 2], 16) for i in (0, 2, 4)]) / 255.0


# Shade -> sRGB colour. Shade 1 is an open, fully lit surface; lower values
# are occluded. The ramps cool the colour as it darkens, as in the frame.
RAMPS = {
    'wall':   [(0.45, '#8d9299'), (0.62, '#a4a9b0'), (0.82, '#c4c7cc'),
               (1.00, '#d8dadb'), (1.10, '#e2e4e5')],
    'plinth': [(0.45, '#90959c'), (0.62, '#a8adb4'), (0.82, '#cacdd1'),
               (1.00, '#e2e4e5'), (1.10, '#ecedee')],
    'sheet':  [(0.45, '#989da5'), (0.62, '#b0b5bb'), (0.82, '#d2d5d9'),
               (1.00, '#eceef0'), (1.10, '#f6f7f8')],
    'boards': [(0.45, '#75695a'), (0.62, '#8c7f6b'), (0.82, '#a6987f'),
               (1.00, '#bfb096'), (1.10, '#c9baa0')],
    'seam':   [(0.45, '#7d8289'), (0.82, '#9ea2a9'), (1.00, '#adb1b7'),
               (1.10, '#b5b9bf')],
    'strip':  [(0.45, '#e6ecf2'), (1.00, '#fbfdff'), (1.10, '#ffffff')],
    'tape':   [(0.45, '#9c3f6c'), (0.82, '#cf5591'), (1.00, '#e667a4'),
               (1.10, '#ee74ae')],
}


def ramp(name, s):
    stops = RAMPS[name]
    xs = np.array([a for a, _ in stops])
    cols = np.array([hx(c) for _, c in stops])
    return np.stack([np.interp(s, xs, cols[:, k]) for k in range(3)], axis=-1)


def smooth(t):
    t = np.clip(t, 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def hash01(p, k=0.0):
    """Repeatable 0..1 noise from positions (n,3)."""
    p = np.asarray(p, dtype=np.float64)
    d = p @ np.array([12.9898, 78.233, 37.719]) + k * 1.61803
    return np.mod(np.sin(d) * 43758.5453, 1.0)


# --------------------------------------------------------------------------
# PNG (8-bit grey or RGB), enough for the textures and the preview
# --------------------------------------------------------------------------
PNG_SIG = b'\x89PNG\r\n\x1a\n'


def png_encode(img):
    img = np.ascontiguousarray(img, dtype=np.uint8)
    h, w = img.shape[:2]
    ctype = 0 if img.ndim == 2 else 2
    raw = b''.join(b'\x00' + img[y].tobytes() for y in range(h))

    def chunk(tag, data):
        return (struct.pack('>I', len(data)) + tag + data
                + struct.pack('>I', zlib.crc32(tag + data) & 0xffffffff))

    return (PNG_SIG + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, ctype, 0, 0, 0))
            + chunk(b'IDAT', zlib.compress(raw, 9)) + chunk(b'IEND', b''))


def png_decode(data):
    assert data[:8] == PNG_SIG, 'not a PNG'
    pos, idat, hdr = 8, b'', None
    while pos < len(data):
        n, tag = struct.unpack('>I4s', data[pos:pos + 8])
        body = data[pos + 8:pos + 8 + n]
        pos += 12 + n
        if tag == b'IHDR':
            hdr = struct.unpack('>IIBBBBB', body)
        elif tag == b'IDAT':
            idat += body
    w, h, depth, ctype, _, _, interlace = hdr
    assert depth == 8 and interlace == 0 and ctype in (0, 2), 'unsupported PNG'
    ch = 1 if ctype == 0 else 3
    raw = np.frombuffer(zlib.decompress(idat), np.uint8).reshape(h, 1 + w * ch)
    out = np.zeros((h, w * ch), np.int32)
    for y in range(h):
        ft, line = int(raw[y, 0]), raw[y, 1:].astype(np.int32)
        up = out[y - 1] if y else np.zeros(w * ch, np.int32)
        if ft == 0:
            out[y] = line
        elif ft == 2:
            out[y] = (line + up) & 255
        else:
            for i in range(w * ch):
                a = out[y, i - ch] if i >= ch else 0
                b = up[i]
                c = up[i - ch] if i >= ch else 0
                if ft == 1:
                    pr = a
                elif ft == 3:
                    pr = (a + b) >> 1
                else:
                    p = a + b - c
                    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                    pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                out[y, i] = (line[i] + pr) & 255
    out = out.astype(np.uint8)
    return out.reshape(h, w) if ch == 1 else out.reshape(h, w, 3)


# --------------------------------------------------------------------------
# Textures: greyscale, multiplied by the vertex colours, so "white" is no
# change and grain can only darken. Every texel is a multiple of 17, which is
# exactly what 4-bit grey can hold.
# --------------------------------------------------------------------------
def tile_noise(h, w, rng, cutoff):
    """Smooth noise that wraps, 0..1."""
    f = np.fft.fft2(rng.standard_normal((h, w)))
    fy = np.fft.fftfreq(h)[:, None] * h
    fx = np.fft.fftfreq(w)[None, :] * w
    f *= np.exp(-(fx ** 2 + fy ** 2) / (2.0 * cutoff ** 2))
    n = np.real(np.fft.ifft2(f))
    n -= n.min()
    return n / n.max()


def make_textures():
    rng = np.random.default_rng(SEED)
    WHITE, STEP = 255, TEX_STEP

    # wall paint: roller mottling, dithered between the top two levels
    n = tile_noise(32, 32, rng, 3.0)
    r = rng.random((32, 32))
    wall = np.where(r < 0.08 + 0.32 * n, WHITE - STEP, WHITE)

    # plastic sheet: mostly clear, with thin crease lines
    plastic = np.full((32, 32), WHITE)
    for _ in range(8):
        x, y = rng.random(2) * 32
        ang = rng.random() * math.pi
        length = rng.uniform(7, 20)
        level = WHITE - STEP
        bend = rng.uniform(-0.03, 0.03)
        for s in np.arange(0, length, 0.5):
            a = ang + bend * s
            plastic[int(y + math.sin(a) * s) % 32, int(x + math.cos(a) * s) % 32] = level
    haze = tile_noise(32, 32, rng, 2.0)
    plastic = np.where((plastic == WHITE) & (rng.random((32, 32)) < 0.16 * haze), WHITE - STEP, plastic)

    # floorboards: 32 across (four boards), 64 along. Gaps and end joints are
    # dark lines; each length of board has its own tone and a streaky grain.
    boards = np.zeros((64, 32), int)
    for b in range(4):
        joint = int(rng.integers(0, 64))
        tones = rng.choice([WHITE, WHITE - STEP, WHITE - STEP, WHITE - 2 * STEP], size=2)
        streak = tile_noise(64, 8, rng, 6.0)                      # slow along the board
        streak = 0.6 * streak + 0.4 * rng.random((1, 8))          # each line its own
        for v in range(64):
            tone = tones[0] if (v - joint) % 64 < 37 else tones[1]
            row = np.full(8, tone)
            row = np.where(rng.random(8) < 0.55 * streak[v], row - STEP, row)
            if (v - joint) % 64 in (0, 37):
                row[:] = WHITE - 5 * STEP                         # end joint
            boards[v, b * 8:(b + 1) * 8] = row
        boards[:, b * 8] = WHITE - 6 * STEP                       # gap between boards
    tex = {'wall': wall, 'plastic': plastic, 'boards': boards}
    for k in tex:
        tex[k] = np.clip(tex[k], 0, 255).astype(np.uint8)
    return tex


# --------------------------------------------------------------------------
# Camera
# --------------------------------------------------------------------------
def camera_matrix(pos, target):
    """World matrix of a glTF camera (looks down its own -Z, +Y up)."""
    fwd = target - pos
    fwd = fwd / np.linalg.norm(fwd)
    right = np.cross(fwd, [0.0, 1.0, 0.0])
    right /= np.linalg.norm(right)
    up = np.cross(right, fwd)
    m = np.eye(4)
    m[:3, 0], m[:3, 1], m[:3, 2], m[:3, 3] = right, up, -fwd, pos
    return m


def quat_from_matrix(m):
    t = m[0, 0] + m[1, 1] + m[2, 2]
    if t > 0:
        s = math.sqrt(t + 1.0) * 2
        q = [(m[2, 1] - m[1, 2]) / s, (m[0, 2] - m[2, 0]) / s, (m[1, 0] - m[0, 1]) / s, 0.25 * s]
    elif m[0, 0] > m[1, 1] and m[0, 0] > m[2, 2]:
        s = math.sqrt(1.0 + m[0, 0] - m[1, 1] - m[2, 2]) * 2
        q = [0.25 * s, (m[0, 1] + m[1, 0]) / s, (m[0, 2] + m[2, 0]) / s, (m[2, 1] - m[1, 2]) / s]
    elif m[1, 1] > m[2, 2]:
        s = math.sqrt(1.0 + m[1, 1] - m[0, 0] - m[2, 2]) * 2
        q = [(m[0, 1] + m[1, 0]) / s, 0.25 * s, (m[1, 2] + m[2, 1]) / s, (m[0, 2] - m[2, 0]) / s]
    else:
        s = math.sqrt(1.0 + m[2, 2] - m[0, 0] - m[1, 1]) * 2
        q = [(m[0, 2] + m[2, 0]) / s, (m[1, 2] + m[2, 1]) / s, 0.25 * s, (m[1, 0] - m[0, 1]) / s]
    q = np.array(q)
    return q / np.linalg.norm(q)


def project(cam_world, yfov, aspect, pts):
    """World points -> (px, py, depth) on the W x H screen."""
    view = np.linalg.inv(cam_world)
    pc = np.asarray(pts, dtype=np.float64) @ view[:3, :3].T + view[:3, 3]
    f = 1.0 / math.tan(yfov / 2.0)
    w = -pc[:, 2]
    px = (f / aspect * pc[:, 0] / w + 1.0) * 0.5 * W
    py = (1.0 - f * pc[:, 1] / w) * 0.5 * H
    return px, py, w


CAM_WORLD = camera_matrix(CAM_POS, CAM_TARGET)


# --------------------------------------------------------------------------
# Mesh parts
# --------------------------------------------------------------------------
class Part:
    """One primitive: its own vertices, so colour edges between parts are hard."""

    def __init__(self, name, material, ramp_name, mult=1.0):
        self.name, self.material, self.ramp, self.mult = name, material, ramp_name, mult
        self.P, self.UV, self.T, self.tag = [], [], [], []
        self._key = {}

    def vert(self, p, uv=None, group=0, tag=0):
        key = (round(p[0], 5), round(p[1], 5), round(p[2], 5), group)
        if key not in self._key:
            self._key[key] = len(self.P)
            self.P.append([float(p[0]), float(p[1]), float(p[2])])
            self.UV.append([0.0, 0.0] if uv is None else [float(uv[0]), float(uv[1])])
            self.tag.append(tag)
        return self._key[key]

    def tri(self, a, b, c):
        if len({a, b, c}) == 3:
            self.T.append([a, b, c])

    def poly(self, idx):
        for k in range(1, len(idx) - 1):
            self.tri(idx[0], idx[k], idx[k + 1])

    def finish(self, facing):
        """Wind every triangle counter-clockwise seen from `facing`'s side."""
        self.P = np.array(self.P, dtype=np.float64)
        self.UV = np.array(self.UV, dtype=np.float64)
        self.tag = np.array(self.tag)
        T = np.array(self.T, dtype=np.int64)
        a, b, c = self.P[T[:, 0]], self.P[T[:, 1]], self.P[T[:, 2]]
        fn = np.cross(b - a, c - a)
        area = 0.5 * np.linalg.norm(fn, axis=1)
        keep = area > 1e-7
        T, fn = T[keep], fn[keep]
        want = facing(self.P[T].mean(axis=1), fn) if callable(facing) else np.asarray(facing)
        flip = np.sum(fn * want, axis=1) < 0
        T[flip] = T[flip][:, [0, 2, 1]]
        fn[flip] *= -1
        self.T = T
        vn = np.zeros_like(self.P)
        for k in range(3):
            np.add.at(vn, T[:, k], fn)
        self.N = vn / np.maximum(np.linalg.norm(vn, axis=1, keepdims=True), 1e-12)
        return self


def grid_part(name, material, ramp_name, us, vs, pos, uv, facing, mult=1.0, group=0, into=None):
    part = into or Part(name, material, ramp_name, mult)
    idx = [[part.vert(pos(u, v), uv(u, v) if uv else None, group) for u in us] for v in vs]
    for j in range(len(vs) - 1):
        for i in range(len(us) - 1):
            part.poly([idx[j][i], idx[j][i + 1], idx[j + 1][i + 1], idx[j + 1][i]])
    return part if into else part.finish(facing)


def panel_front_z(x):
    """z of the freestanding panel's front face at x."""
    return PANEL_R[1] + (PANEL_R[0] - x) * math.tan(PANEL_YAW)


def plinth_dist(x, z):
    """Distance outside the plinth's footprint (0 inside)."""
    dx = np.maximum(np.maximum(PLINTH_X[0] - x, x - PLINTH_X[1]), 0.0)
    dz = np.maximum(np.maximum(PLINTH_Z[0] - z, z - PLINTH_Z[1]), 0.0)
    return np.hypot(dx, dz)


_rng = np.random.default_rng(SEED + 7)
_WAVES = [(_rng.uniform(0, math.pi), _rng.uniform(0.30, 0.85), _rng.uniform(0, 6.28),
           _rng.uniform(0.5, 1.0)) for _ in range(8)]


def sheet_height(x, z, edge_f):
    """Height of the crumpled sheet. Flat where it meets walls, its own edge
    and the plinth; nearly flat under PRESS START; bunched at the back left."""
    x, z = np.asarray(x, float), np.asarray(z, float)
    h = np.zeros_like(x)
    for ang, lam, ph, a in _WAVES:
        t = (x * math.cos(ang) + z * math.sin(ang)) * 2 * math.pi / lam + ph
        h += a * (1.0 - np.abs(np.sin(0.5 * t))) ** 1.6          # sharp ridges
    h /= sum(a for _, _, _, a in _WAVES)
    h = np.clip((h - 0.22) / 0.5, 0.0, 1.0)
    amp = 0.065 + 0.055 * smooth((-0.3 - x) / 1.0) + 0.030 * smooth((0.2 - z) / 0.8)
    calm = (smooth((x + 1.15) / 0.30) * smooth((1.25 - x) / 0.30)
            * smooth((z + 0.08) / 0.12) * smooth((0.56 - z) / 0.12))
    amp *= 1.0 - 0.82 * calm
    mask = (smooth((z - BACK_Z) / 0.14) * smooth((SIDE_X - x) / 0.14)
            * smooth(edge_f / 0.16) * smooth(plinth_dist(x, z) / 0.16))
    return h * amp * mask


def build_floor():
    """The floor is one grid, cut along the sheet's edge into the plastic
    sheet and the bare boards. The two share the cut, so nothing overlaps and
    nothing can z-fight; the tape is let into a hole in the sheet the same way."""
    X, Z = np.array(FLOOR_X), np.array(FLOOR_Z)
    gx, gz = np.meshgrid(X, Z)
    f = gx - sheet_edge_x(gz)                  # >= 0 on the sheet
    f = np.where(np.abs(f) < 0.03, 0.0, f)     # snap near-misses onto the cut

    sheet = Part('sheet', 'plastic', 'sheet')
    boards = Part('boards', 'boards', 'boards')
    tape = Part('tape', 'flat', 'tape')

    def sheet_vert(x, z, fv, on_cut=False):
        y = 0.0 if on_cut or fv <= 0 else float(sheet_height(x, z, fv / math.hypot(1, 1.4)))
        return sheet.vert((x, y, z), (x / SHEET_TILE + 5.0, z / SHEET_TILE + 3.0),
                          tag=1 if on_cut else 0)

    def board_vert(x, z):
        return boards.vert((x, 0.0, z), (x / BOARD_TILE[0] + 6.0, z / BOARD_TILE[1] + 1.0))

    def clip(cell, sign):
        """Part of a cell (list of (x, z, f)) on one side of the cut."""
        out = []
        for k in range(len(cell)):
            a, b = cell[k], cell[(k + 1) % len(cell)]
            fa, fb = a[2] * sign, b[2] * sign
            if fa >= 0:
                out.append((a[0], a[1], a[2], a[2] == 0))
            if (fa > 0 and fb < 0) or (fa < 0 and fb > 0):
                t = fa / (fa - fb)
                out.append((a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]), 0.0, True))
        return out

    px, py, _ = project(CAM_WORLD, YFOV, ASPECT,
                        np.stack([gx.ravel(), np.zeros(gx.size), gz.ravel()], axis=1))
    on_screen = ((px > -45) & (px < W + 45) & (py < H + 28)).reshape(gx.shape)

    for j in range(len(Z) - 1):
        for i in range(len(X) - 1):
            ij = [(j, i), (j, i + 1), (j + 1, i + 1), (j + 1, i)]
            cell = [(gx[a], gz[a], f[a]) for a in ij]
            if not any(on_screen[a] for a in ij):
                continue                                           # out of frame
            if all(c[0] <= -1.12 and c[1] <= panel_front_z(c[0]) - PANEL_THICK for c in cell):
                continue                                           # behind the panel
            if all(plinth_dist(c[0], c[1]) == 0 for c in cell):
                continue                                           # under the plinth
            if (X[i], X[i + 1]) == TAPE_CELL[0] and (Z[j], Z[j + 1]) == TAPE_CELL[1]:
                assert all(c[2] > 0 for c in cell), 'tape cell must be all sheet'
                outer = [sheet_vert(*c) for c in cell]
                cx, cz = 0.5 * (X[i] + X[i + 1]), 0.5 * (Z[j] + Z[j + 1])
                ca, sa = math.cos(TAPE_YAW), math.sin(TAPE_YAW)
                inner_s, inner_t = [], []
                for sx, sz in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                    lx, lz = sx * TAPE_SIZE[0] / 2, sz * TAPE_SIZE[1] / 2
                    x, z = cx + ca * lx - sa * lz, cz + sa * lx + ca * lz
                    u, v = (x - X[i]) / (X[i + 1] - X[i]), (z - Z[j]) / (Z[j + 1] - Z[j])
                    hs = [sheet.P[o][1] for o in outer]
                    y = ((1 - u) * (1 - v) * hs[0] + u * (1 - v) * hs[1]
                         + u * v * hs[2] + (1 - u) * v * hs[3])
                    inner_s.append(sheet.vert((x, y, z), (x / SHEET_TILE + 5.0, z / SHEET_TILE + 3.0)))
                    inner_t.append(tape.vert((x, y, z)))
                for k in range(4):
                    sheet.poly([outer[k], outer[(k + 1) % 4], inner_s[(k + 1) % 4], inner_s[k]])
                tape.poly(inner_t)
                continue
            vals = [c[2] for c in cell]
            if min(vals) >= 0:
                sheet.poly([sheet_vert(c[0], c[1], c[2], c[2] == 0) for c in cell])
            elif max(vals) <= 0:
                boards.poly([board_vert(c[0], c[1]) for c in cell])
            else:
                sheet.poly([sheet_vert(*c) for c in clip(cell, +1)])
                boards.poly([board_vert(c[0], c[1]) for c in clip(cell, -1)])
    up = [0.0, 1.0, 0.0]
    return sheet.finish(up), boards.finish(up), tape.finish(up)


def build_parts():
    parts = []
    wall_v = lambda y: (WALL_H - y) / WALL_TILE

    # back wall: two panels with the seam between, then the bright strip
    def back(name, material, ramp_name, xs):
        return grid_part(name, material, ramp_name, xs, WALL_Y,
                         lambda x, y: (x, y, BACK_Z),
                         (lambda x, y: ((x + 2.0) / WALL_TILE, wall_v(y))) if material == 'wall' else None,
                         [0, 0, 1])
    parts.append(back('back_wall_left', 'wall', 'wall', [BACK_X0, -1.05, -0.70, -0.40, SEAM_X[0]]))
    parts.append(back('seam', 'flat', 'seam', list(SEAM_X)))
    parts.append(back('back_wall_right', 'wall', 'wall', [SEAM_X[1], -0.05, 0.30, 0.70, 1.05, 1.28, STRIP_X[0]]))
    parts.append(back('light_strip', 'flat', 'strip', list(STRIP_X)))

    # right-hand wall
    parts.append(grid_part('side_wall', 'wall', 'wall',
                           [BACK_Z, -0.68, -0.40, -0.05, 0.30, 0.60, SIDE_Z1], WALL_Y,
                           lambda z, y: (SIDE_X, y, z),
                           lambda z, y: ((z + 1.0) / WALL_TILE + 0.37, wall_v(y)),
                           [-1, 0, 0], mult=0.975))

    # freestanding panel: front face and the end that shows
    along = np.array([-math.cos(PANEL_YAW), math.sin(PANEL_YAW)])     # towards its left end
    nrm = np.array([math.sin(PANEL_YAW), math.cos(PANEL_YAW)])        # out of the front face
    parts.append(grid_part('panel_front', 'wall', 'wall',
                           [0.0, 0.10, 0.40, 0.80, 1.20, PANEL_LEN], WALL_Y,
                           lambda t, y: (PANEL_R[0] + along[0] * t, y, PANEL_R[1] + along[1] * t),
                           lambda t, y: (t / WALL_TILE + 0.61, wall_v(y)),
                           [nrm[0], 0, nrm[1]], mult=1.03))
    parts.append(grid_part('panel_edge', 'wall', 'wall', [0.0, PANEL_THICK], WALL_Y,
                           lambda t, y: (PANEL_R[0] - nrm[0] * t, y, PANEL_R[1] - nrm[1] * t),
                           lambda t, y: (t / WALL_TILE + 0.13, wall_v(y)),
                           [-along[0], 0, -along[1]], mult=0.76))

    # plinth: a box, each face with its own vertices
    x0, x1 = PLINTH_X
    z0, z1 = PLINTH_Z
    ys = [0.0, 0.08, 0.25, PLINTH_H]
    pv = lambda y: (PLINTH_H - y) / WALL_TILE
    plinth = Part('plinth', 'wall', 'plinth', mult=1.02)
    grid_part(0, 0, 0, [x0, 0.5 * (x0 + x1), x1], ys, lambda x, y: (x, y, z1),
              lambda x, y: (x / WALL_TILE + 1.3, pv(y)), None, group=1, into=plinth)
    grid_part(0, 0, 0, [x0, 0.5 * (x0 + x1), x1], [z0, z1], lambda x, z: (x, PLINTH_H, z),
              lambda x, z: (x / WALL_TILE + 1.3, z / WALL_TILE + 2.2), None, group=2, into=plinth)
    grid_part(0, 0, 0, [z0, z1], ys, lambda z, y: (x0, y, z),
              lambda z, y: (z / WALL_TILE + 4.1, pv(y)), None, group=3, into=plinth)
    grid_part(0, 0, 0, [z0, z1], ys, lambda z, y: (x1, y, z),
              lambda z, y: (z / WALL_TILE + 5.6, pv(y)), None, group=4, into=plinth)
    grid_part(0, 0, 0, [x0, x1], [0.0, PLINTH_H], lambda x, y: (x, y, z0),
              lambda x, y: (x / WALL_TILE + 7.2, pv(y)), None, group=5, into=plinth)
    centre = np.array([0.5 * (x0 + x1), 0.5 * PLINTH_H, 0.5 * (z0 + z1)])
    parts.append(plinth.finish(lambda c, fn: c - centre))

    parts.extend(build_floor())
    return parts


# --------------------------------------------------------------------------
# The bake: ambient occlusion and a soft overhead light, per vertex
# --------------------------------------------------------------------------
def ray_nearest(orig, dirs, v0, e1, e2, chunk=384):
    """Nearest hit distance for each ray against all triangles (inf = none)."""
    out = np.full(len(orig), np.inf, dtype=np.float32)
    for s in range(0, len(orig), chunk):
        o, d = orig[s:s + chunk, None, :], dirs[s:s + chunk, None, :]
        pvec = np.cross(d, e2[None])
        det = np.einsum('tk,rtk->rt', e1, pvec)
        ok = np.abs(det) > 1e-9
        inv = 1.0 / np.where(ok, det, 1.0)
        tvec = o - v0[None]
        u = np.einsum('rtk,rtk->rt', tvec, pvec) * inv
        qvec = np.cross(tvec, e1[None])
        v = np.einsum('rtk,rtk->rt', np.broadcast_to(d, qvec.shape), qvec) * inv
        t = np.einsum('tk,rtk->rt', e2, qvec) * inv
        hit = ok & (u >= 0) & (v >= 0) & (u + v <= 1) & (t > 1e-4)
        out[s:s + chunk] = np.where(hit, t, np.inf).min(axis=1)
    return out


def occluders(parts):
    """Everything that blocks light: the scene, plus what the camera never
    sees (the panel's back, a wide floor and, if asked for, the umbrella)."""
    tris = [p.P[p.T] for p in parts]

    def quad(a, b, c, d):
        a, b, c, d = map(np.array, (a, b, c, d))
        tris.append(np.array([[a, b, c], [a, c, d]], dtype=np.float64))

    quad((-9, -0.002, -9), (9, -0.002, -9), (9, -0.002, 9), (-9, -0.002, 9))
    quad((-4, 0, BACK_Z), (BACK_X0, 0, BACK_Z), (BACK_X0, WALL_H, BACK_Z), (-4, WALL_H, BACK_Z))
    along = np.array([-math.cos(PANEL_YAW), math.sin(PANEL_YAW)])
    nrm = np.array([math.sin(PANEL_YAW), math.cos(PANEL_YAW)])
    r_back = PANEL_R - nrm * PANEL_THICK
    l_back = r_back + along * 2.6
    l_front = PANEL_R + along * 2.6
    quad((r_back[0], 0, r_back[1]), (l_back[0], 0, l_back[1]),
         (l_back[0], WALL_H, l_back[1]), (r_back[0], WALL_H, r_back[1]))
    quad((PANEL_R[0] + along[0] * PANEL_LEN, 0, PANEL_R[1] + along[1] * PANEL_LEN),
         (l_front[0], 0, l_front[1]), (l_front[0], WALL_H, l_front[1]),
         (PANEL_R[0] + along[0] * PANEL_LEN, WALL_H, PANEL_R[1] + along[1] * PANEL_LEN))
    quad((SIDE_X, 0, SIDE_Z1), (SIDE_X, 0, 3.0), (SIDE_X, WALL_H, 3.0), (SIDE_X, WALL_H, SIDE_Z1))
    if UMB_SHADOW:
        r = 0.5 * UMB_SCALE
        ang = np.linspace(0, 2 * math.pi, 13)
        rim = UMB_POS + np.stack([np.cos(ang) * r, np.sin(ang) * r, np.zeros_like(ang)], axis=1)
        tris.append(np.array([[UMB_POS, rim[k], rim[k + 1]] for k in range(12)]))
    return np.concatenate(tris).astype(np.float32)


def bake(parts, n_rays=128):
    occ = occluders(parts)
    v0, e1, e2 = occ[:, 0], occ[:, 1] - occ[:, 0], occ[:, 2] - occ[:, 0]

    P = np.concatenate([p.P for p in parts])
    N = np.concatenate([p.N for p in parts])
    nv = len(P)
    # Rays start just off the surface, and just inside the room: a vertex that
    # lies in a wall's plane would otherwise see straight past that wall.
    orig = P + N * 0.012
    orig[:, 0] = np.minimum(orig[:, 0], SIDE_X - 0.015)
    orig[:, 1] = np.maximum(orig[:, 1], 0.012)
    orig[:, 2] = np.maximum(orig[:, 2], BACK_Z + 0.015)
    cx, cz = 0.5 * (PLINTH_X[0] + PLINTH_X[1]), 0.5 * (PLINTH_Z[0] + PLINTH_Z[1])
    hx_, hz_ = 0.5 * (PLINTH_X[1] - PLINTH_X[0]) + 0.015, 0.5 * (PLINTH_Z[1] - PLINTH_Z[0]) + 0.015
    dx, dz = orig[:, 0] - cx, orig[:, 2] - cz
    under = (N[:, 1] > 0.5) & (P[:, 1] < 0.3) & (np.abs(dx) < hx_) & (np.abs(dz) < hz_)
    by_x = (hx_ - np.abs(dx)) < (hz_ - np.abs(dz))            # floor points at its foot
    orig[:, 0] = np.where(under & by_x, cx + np.where(dx < 0, -hx_, hx_), orig[:, 0])
    orig[:, 2] = np.where(under & ~by_x, cz + np.where(dz < 0, -hz_, hz_), orig[:, 2])
    orig = orig.astype(np.float32)

    # cosine-weighted hemisphere, the same pattern turned differently per vertex
    i = np.arange(n_rays)
    u1 = (i + 0.5) / n_rays
    u2 = np.array([int(bin(k)[2:].zfill(16)[::-1], 2) / 65536.0 for k in i])
    rad = np.sqrt(u1)
    phi = 2 * math.pi * (u2[None, :] + hash01(P, 3.0)[:, None])
    lx, ly, lz = rad * np.cos(phi), rad * np.sin(phi), np.sqrt(1 - u1)[None, :].repeat(nv, 0)
    ref = np.where(np.abs(N[:, [0]]) < 0.9, [[1.0, 0, 0]], [[0, 1.0, 0]])
    tx = np.cross(N, ref)
    tx /= np.linalg.norm(tx, axis=1, keepdims=True)
    ty = np.cross(N, tx)
    dirs = lx[..., None] * tx[:, None] + ly[..., None] * ty[:, None] + lz[..., None] * N[:, None]

    t = ray_nearest(np.repeat(orig, n_rays, axis=0), dirs.reshape(-1, 3).astype(np.float32),
                    v0, e1, e2).reshape(nv, n_rays)
    # light arriving along each ray: the open room is brighter overhead; a
    # nearby surface in the way is dim, a far one about as bright as the room
    sky = 0.62 + 0.38 * np.maximum(dirs[..., 1], 0.0)
    blocked = 0.26 + (0.62 - 0.26) * smooth(t / 1.6)
    ao = np.where(np.isinf(t), sky, blocked).mean(axis=1) / sky.mean(axis=1)

    # soft overhead light: a wide panel above and in front, with soft shadows
    rng = np.random.default_rng(SEED + 3)
    gxs, gzs = np.meshgrid(np.linspace(-1.2, 1.4, 6), np.linspace(0.3, 2.3, 4))
    L = np.stack([gxs.ravel() + rng.uniform(-0.15, 0.15, 24), np.full(24, 3.4),
                  gzs.ravel() + rng.uniform(-0.15, 0.15, 24)], axis=1)
    to = L[None] - P[:, None]
    dist = np.linalg.norm(to, axis=2)
    ldir = to / dist[..., None]
    wgt = np.maximum(np.einsum('vlk,vk->vl', ldir, N), 0) * np.maximum(ldir[..., 1], 0) / dist ** 2
    ts = ray_nearest(np.repeat(orig, 24, axis=0), ldir.reshape(-1, 3).astype(np.float32),
                     v0, e1, e2).reshape(nv, 24)
    lit = (wgt * (ts > dist - 0.05)).sum(axis=1) / np.maximum(wgt.sum(axis=1), 1e-9)
    direct = wgt.sum(axis=1)

    out, k = [], 0
    for p in parts:
        n = len(p.P)
        out.append((ao[k:k + n], lit[k:k + n], direct[k:k + n]))
        k += n
    return out


def shade(parts, baked, textures):
    """Turn the bake into linear vertex colours, allowing for each texture."""
    tex_of = {'wall': 'wall', 'plastic': 'plastic', 'boards': 'boards', 'flat': None}
    for p, (ao, lit, direct) in zip(parts, baked):
        P, N = p.P, p.N
        s = ao ** 1.25 * (1.0 - 0.15 * (1.0 - lit)) * p.mult
        # which way the surface faces: tops brightest, the back wall next
        s *= 0.965 + 0.07 * np.maximum(N[:, 1], 0) + 0.035 * N[:, 2] - 0.02 * N[:, 0]
        # the light's own falloff across each surface, gently
        s *= np.clip(direct / max(np.median(direct), 1e-9), 0.5, 1.6) ** 0.10
        if p.ramp in ('wall', 'seam'):
            s *= 0.972 + 0.028 * smooth(P[:, 1] / 2.4)                  # brighter higher up
            d = np.hypot(P[:, 0] - 0.5 * (STRIP_X[0] + STRIP_X[1]), P[:, 2] - BACK_Z)
            s += 0.07 * np.exp(-d / 0.10)                               # glow by the strip
        if p.ramp == 'strip':
            s = 0.93 + 0.09 * smooth(P[:, 1] / 2.6) + 0.03 * (hash01(P, 5.0) - 0.5)
        if p.ramp == 'sheet':
            # folds: valleys darker, ridges and slopes facing the light brighter
            nb_sum, nb_cnt = np.zeros(len(P)), np.zeros(len(P))
            for a, b in ((0, 1), (1, 2), (2, 0)):
                np.add.at(nb_sum, p.T[:, a], P[p.T[:, b], 1]); np.add.at(nb_cnt, p.T[:, a], 1)
                np.add.at(nb_sum, p.T[:, b], P[p.T[:, a], 1]); np.add.at(nb_cnt, p.T[:, b], 1)
            lap = nb_sum / np.maximum(nb_cnt, 1) - P[:, 1]
            s *= 1.0 - np.clip(lap * 8.0, -0.09, 0.22)
            key = np.array([0.0, 0.88, 0.47])
            s *= 1.0 + np.clip(0.95 * (N @ key - key[1]), -0.10, 0.07)
            s *= np.where(p.tag == 1, 0.93, 1.0)                        # its edge on the boards
            d = np.hypot(P[:, 0] - 0.5 * (STRIP_X[0] + STRIP_X[1]), P[:, 2] - BACK_Z)
            s += 0.16 * np.exp(-d / 0.22)                               # light spilling from the strip
        # no surface one flat colour: fine noise and a slow drift
        s *= 1.0 + 0.022 * (hash01(P, 1.0) - 0.5)
        s *= 1.0 + 0.012 * np.sin(1.7 * P[:, 0] + 1.1 * P[:, 1] + 2.3 * P[:, 2] + 0.6)
        col = ramp(p.ramp, s)
        drift = 0.006 * np.sin(2.1 * P[:, 0] - 1.3 * P[:, 2] + 0.9 * P[:, 1])
        col = col + np.stack([drift, 0 * drift, -drift], axis=1)        # warm/cool
        lin = srgb_to_linear(np.clip(col, 0, 1))
        t = tex_of[p.material]
        if t:
            lin = lin / srgb_to_linear(textures[t] / 255.0).mean()
        p.C = np.clip(lin, 0.0, 1.0)
        p.shade = s


# --------------------------------------------------------------------------
# glTF writer
# --------------------------------------------------------------------------
def write_glb(path, parts, textures):
    blob = bytearray()
    views, accessors = [], []

    def view(data, target=None):
        while len(blob) % 4:
            blob.append(0)
        v = {'buffer': 0, 'byteOffset': len(blob), 'byteLength': len(data)}
        if target:
            v['target'] = target
        blob.extend(data)
        views.append(v)
        return len(views) - 1

    def accessor(arr, ctype, kind, target, minmax=False):
        a = {'bufferView': view(arr.tobytes(), target), 'componentType': ctype,
             'count': len(arr), 'type': kind}
        if minmax:
            a['min'] = [float(x) for x in arr.min(axis=0)]
            a['max'] = [float(x) for x in arr.max(axis=0)]
        accessors.append(a)
        return len(accessors) - 1

    tex_names = ['wall', 'plastic', 'boards']
    images = [{'name': n + '_grain', 'mimeType': 'image/png',
               'bufferView': view(png_encode(textures[n]))} for n in tex_names]
    mat_names = ['wall', 'plastic', 'boards', 'flat']
    materials = []
    for n in mat_names:
        pbr = {'baseColorFactor': [1.0, 1.0, 1.0, 1.0], 'metallicFactor': 0.0, 'roughnessFactor': 1.0}
        if n in tex_names:
            pbr['baseColorTexture'] = {'index': tex_names.index(n)}
        materials.append({'name': n, 'pbrMetallicRoughness': pbr,
                          'extensions': {'KHR_materials_unlit': {}}})

    cam_q = np.round(quat_from_matrix(CAM_WORLD[:3, :3]), 9)
    nodes = [
        {'name': 'camera', 'camera': 0, 'translation': [float(x) for x in CAM_POS],
         'rotation': [float(x) + 0.0 for x in cam_q]},
        {'name': 'umbrella', 'translation': [float(x) for x in UMB_POS],
         'scale': [UMB_SCALE] * 3},
    ]
    meshes = []
    for p in parts:
        attrs = {'POSITION': accessor(p.P.astype('<f4'), 5126, 'VEC3', 34962, True),
                 'COLOR_0': accessor(p.C.astype('<f4'), 5126, 'VEC3', 34962)}
        if p.material != 'flat':
            attrs['TEXCOORD_0'] = accessor(p.UV.astype('<f4'), 5126, 'VEC2', 34962)
        idx = accessor(p.T.astype('<u2').reshape(-1), 5123, 'SCALAR', 34963)
        meshes.append({'name': p.name, 'primitives': [
            {'attributes': attrs, 'indices': idx, 'material': mat_names.index(p.material), 'mode': 4}]})
        nodes.append({'name': p.name, 'mesh': len(meshes) - 1})

    gltf = {
        'asset': {'version': '2.0', 'generator': 'make_gallery.py'},
        'extensionsUsed': ['KHR_materials_unlit'],
        'scene': 0,
        'scenes': [{'name': 'gallery', 'nodes': list(range(len(nodes)))}],
        'nodes': nodes,
        'cameras': [{'name': 'camera', 'type': 'perspective',
                     'perspective': {'yfov': YFOV, 'aspectRatio': ASPECT, 'znear': ZNEAR, 'zfar': ZFAR}}],
        'meshes': meshes,
        'materials': materials,
        'textures': [{'name': n, 'sampler': 0, 'source': i} for i, n in enumerate(tex_names)],
        'images': images,
        'samplers': [{'magFilter': 9729, 'minFilter': 9729, 'wrapS': 10497, 'wrapT': 10497}],
        'accessors': accessors,
        'bufferViews': views,
        'buffers': [{'byteLength': 0}],
    }
    while len(blob) % 4:
        blob.append(0)
    gltf['buffers'][0]['byteLength'] = len(blob)
    js = json.dumps(gltf, separators=(',', ':')).encode()
    js += b' ' * (-len(js) % 4)
    total = 12 + 8 + len(js) + 8 + len(blob)
    with open(path, 'wb') as fh:
        fh.write(struct.pack('<4sII', b'glTF', 2, total))
        fh.write(struct.pack('<I4s', len(js), b'JSON') + js)
        fh.write(struct.pack('<I4s', len(blob), b'BIN\x00') + bytes(blob))
    return total


# --------------------------------------------------------------------------
# Reading the file back, and a small rasterizer for the preview
# --------------------------------------------------------------------------
def load_glb(path):
    data = open(path, 'rb').read()
    magic, version, total = struct.unpack('<4sII', data[:12])
    assert magic == b'glTF' and version == 2 and total == len(data)
    n, kind = struct.unpack('<I4s', data[12:20])
    assert kind == b'JSON'
    gltf = json.loads(data[20:20 + n])
    off = 20 + n
    m, kind = struct.unpack('<I4s', data[off:off + 8])
    assert kind == b'BIN\x00'
    return gltf, data[off + 8:off + 8 + m]


def read_accessor(gltf, bin_, i):
    a = gltf['accessors'][i]
    v = gltf['bufferViews'][a['bufferView']]
    dt = {5126: '<f4', 5123: '<u2', 5125: '<u4', 5121: 'u1'}[a['componentType']]
    nc = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4}[a['type']]
    off = v.get('byteOffset', 0) + a.get('byteOffset', 0)
    arr = np.frombuffer(bin_, dt, a['count'] * nc, off)
    return arr.reshape(a['count'], nc) if nc > 1 else arr


def node_matrix(node):
    if 'matrix' in node:
        return np.array(node['matrix'], dtype=np.float64).reshape(4, 4).T
    m = np.eye(4)
    x, y, z, w = node.get('rotation', [0, 0, 0, 1])
    m[:3, :3] = [[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                 [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                 [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]]
    m[:3, :3] *= np.array(node.get('scale', [1, 1, 1]))[None, :]
    m[:3, 3] = node.get('translation', [0, 0, 0])
    return m


def load_scene(path):
    """Flatten a .glb into world-space primitives, the camera and the umbrella."""
    gltf, bin_ = load_glb(path)
    scene = {'prims': [], 'camera': None, 'umbrella': None, 'gltf': gltf}
    images = []
    for im in gltf.get('images', []):
        v = gltf['bufferViews'][im['bufferView']]
        images.append(png_decode(bin_[v.get('byteOffset', 0):v.get('byteOffset', 0) + v['byteLength']]))

    def walk(i, parent):
        node = gltf['nodes'][i]
        world = parent @ node_matrix(node)
        if 'camera' in node:
            scene['camera'] = (world, gltf['cameras'][node['camera']]['perspective'])
        if node.get('name') == 'umbrella':
            scene['umbrella'] = world
        if 'mesh' in node:
            for prim in gltf['meshes'][node['mesh']]['primitives']:
                at = prim['attributes']
                P = read_accessor(gltf, bin_, at['POSITION']).astype(np.float64)
                mat = gltf['materials'][prim['material']]
                pbr = mat['pbrMetallicRoughness']
                tex = None
                if 'baseColorTexture' in pbr:
                    tex = images[gltf['textures'][pbr['baseColorTexture']['index']]['source']]
                scene['prims'].append({
                    'name': node.get('name'),
                    'P': P @ world[:3, :3].T + world[:3, 3],
                    'C': read_accessor(gltf, bin_, at['COLOR_0']).astype(np.float64)[:, :3]
                         * np.array(pbr.get('baseColorFactor', [1, 1, 1, 1]))[:3],
                    'UV': read_accessor(gltf, bin_, at['TEXCOORD_0']).astype(np.float64)
                          if 'TEXCOORD_0' in at else None,
                    'T': read_accessor(gltf, bin_, prim['indices']).astype(np.int64).reshape(-1, 3),
                    'tex': tex})
        for c in node.get('children', []):
            walk(c, world)

    for i in gltf['scenes'][gltf.get('scene', 0)]['nodes']:
        walk(i, np.eye(4))
    return scene


UMBRELLA_COLOURS = ['#2f8f84', '#a9d8ee', '#2e7fe0', '#1f55d0', '#15203f', '#e0609e',
                    '#7c1330', '#d8232e', '#e8521f', '#f08a1c', '#f5b81e', '#f2d21c',
                    '#f6e21a', '#c5df2e', '#9ad94a', '#5fcf6a']


def render(scene, stand_in=True):
    """Draw the scene the way the N64 will: vertex colours converted to sRGB
    and blended straight across the screen, times the texture, z-buffered.
    Back faces are dropped, so a wrongly wound triangle shows as a hole."""
    cam_world, persp = scene['camera']
    view = np.linalg.inv(cam_world)
    f = 1.0 / math.tan(persp['yfov'] / 2.0)
    aspect, near = persp['aspectRatio'], persp['znear']
    img = np.zeros((H, W, 3))
    img[:] = (1.0, 0.0, 1.0)                    # magenta = nothing drawn here
    zbuf = np.full((H, W), np.inf)
    owner = np.full((H, W), -1)

    def draw(P, C, UV, T, tex, cull, ident):
        pc = P @ view[:3, :3].T + view[:3, 3]
        for tri in T:
            if np.any(-pc[tri, 2] < near):
                continue                         # nothing here comes near the camera
            w = -pc[tri, 2]
            sx = (f / aspect * pc[tri, 0] / w + 1.0) * 0.5 * W
            sy = (1.0 - f * pc[tri, 1] / w) * 0.5 * H
            area = (sx[1] - sx[0]) * (sy[2] - sy[0]) - (sx[2] - sx[0]) * (sy[1] - sy[0])
            if area == 0 or (cull and area > 0):
                continue
            x0, x1 = max(int(math.floor(sx.min())), 0), min(int(math.ceil(sx.max())), W - 1)
            y0, y1 = max(int(math.floor(sy.min())), 0), min(int(math.ceil(sy.max())), H - 1)
            if x0 > x1 or y0 > y1:
                continue
            xs, ys = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
            l0 = ((sx[1] - xs) * (sy[2] - ys) - (sx[2] - xs) * (sy[1] - ys)) / area
            l1 = ((sx[2] - xs) * (sy[0] - ys) - (sx[0] - xs) * (sy[2] - ys)) / area
            l2 = 1.0 - l0 - l1
            inside = (l0 >= 0) & (l1 >= 0) & (l2 >= 0)
            if not inside.any():
                continue
            iw = l0 / w[0] + l1 / w[1] + l2 / w[2]
            depth = 1.0 / iw
            sub = zbuf[y0:y1 + 1, x0:x1 + 1]
            vis = inside & (depth < sub)
            if not vis.any():
                continue
            col = (l0[..., None] * C[tri[0]] + l1[..., None] * C[tri[1]] + l2[..., None] * C[tri[2]])
            if tex is not None:
                uv = ((l0 / w[0])[..., None] * UV[tri[0]] + (l1 / w[1])[..., None] * UV[tri[1]]
                      + (l2 / w[2])[..., None] * UV[tri[2]]) / iw[..., None]
                th, tw = tex.shape
                u, v = uv[..., 0] * tw - 0.5, uv[..., 1] * th - 0.5
                u0, v0 = np.floor(u).astype(int), np.floor(v).astype(int)
                fu, fv = u - u0, v - v0
                t = tex.astype(np.float64) / 255.0
                s = ((1 - fu) * (1 - fv) * t[v0 % th, u0 % tw] + fu * (1 - fv) * t[v0 % th, (u0 + 1) % tw]
                     + (1 - fu) * fv * t[(v0 + 1) % th, u0 % tw] + fu * fv * t[(v0 + 1) % th, (u0 + 1) % tw])
                col = col * s[..., None]
            sub[vis] = depth[vis]
            img[y0:y1 + 1, x0:x1 + 1][vis] = col[vis]
            owner[y0:y1 + 1, x0:x1 + 1][vis] = ident

    for k, p in enumerate(scene['prims']):
        draw(p['P'], linear_to_srgb(p['C']), p['UV'], p['T'], p['tex'], True, k)
    if stand_in and scene['umbrella'] is not None:
        m = scene['umbrella']
        n = len(UMBRELLA_COLOURS)
        P, C, T = [], [], []
        for k in range(n):
            a0, a1 = math.pi / 2 - 2 * math.pi * k / n, math.pi / 2 - 2 * math.pi * (k + 1) / n
            local = np.array([[0, 0, 0], [0.5 * math.cos(a0), 0.5 * math.sin(a0), 0],
                              [0.5 * math.cos(a1), 0.5 * math.sin(a1), 0]])
            P.extend(local @ m[:3, :3].T + m[:3, 3])
            C.extend([hx(UMBRELLA_COLOURS[k])] * 3)
            T.append([3 * k, 3 * k + 1, 3 * k + 2])
        draw(np.array(P), np.array(C), None, np.array(T), None, False, -2)
    return img, owner


def to_png(img):
    return png_encode(np.clip(np.round(img * 255.0), 0, 255).astype(np.uint8))


def guides(img):
    big = np.repeat(np.repeat(img, 4, axis=0), 4, axis=1).copy()
    for (a, b), colour in ((LOGO_ROWS, (1.0, 0.25, 0.2)), (START_ROWS, (0.1, 0.5, 1.0))):
        for row in (a * 4, (b + 1) * 4 - 1):
            big[row - 1:row + 1, ::2] = colour
    return big


# --------------------------------------------------------------------------
def main():
    textures = make_textures()
    parts = build_parts()
    baked = bake(parts)
    shade(parts, baked, textures)
    size = write_glb('gallery.glb', parts, textures)

    scene = load_scene('gallery.glb')            # everything below reads the file
    img, owner = render(scene)
    open('preview.png', 'wb').write(to_png(img))
    if '--guides' in sys.argv:
        open('preview_guides.png', 'wb').write(to_png(guides(img)))

    tris = sum(len(p['T']) for p in scene['prims'])
    print(f'gallery.glb  {size} bytes')
    for p in scene['prims']:
        print(f"  {p['name']:16s} {len(p['T']):4d} triangles  {len(p['P']):4d} vertices"
              f"  {'textured' if p['tex'] is not None else 'vertex colour only'}")
    print(f'  total            {tris:4d} triangles  {sum(len(p["P"]) for p in scene["prims"])} vertices')
    for name, t in textures.items():
        print(f'  texture {name:8s} {t.shape[1]}x{t.shape[0]}  levels {sorted(set(t.ravel().tolist()))}')
    print(f'  pixels with nothing drawn: {int((owner == -1).sum())}')
    rows = np.where((owner == -2).any(axis=1))[0]
    print(f'  umbrella stand-in covers rows {rows.min()}..{rows.max()}'
          f' (logo {LOGO_ROWS}, PRESS START {START_ROWS})')
    names = [p['name'] for p in scene['prims']]
    start = owner[START_ROWS[0]:START_ROWS[1] + 1]
    cols = np.where((start == names.index('sheet')).all(axis=0))[0]
    print(f'  PRESS START rows are all drop sheet in columns {cols.min()}..{cols.max()}')
    lum = img @ np.array([0.299, 0.587, 0.114])
    for label, (a, b) in (('logo', LOGO_ROWS), ('PRESS START', START_ROWS)):
        band = lum[a:b + 1, 60:260]
        print(f'  {label} band (columns 60..259): brightness {band.min():.3f}..{band.max():.3f},'
              f' mean {band.mean():.3f}, sd {band.std():.3f}')
    assert tris <= 1000


if __name__ == '__main__':
    main()
