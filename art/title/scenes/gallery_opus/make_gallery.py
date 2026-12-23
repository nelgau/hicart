#!/usr/bin/env python3
"""Make the gallery room for the title screen.

    python3 make_gallery.py

writes gallery.glb and preview.png beside this script. It needs only numpy.

The steps, in the order main() runs them:

    build     each part of the room is a small mesh (a Part)
    bake      rays are cast from every vertex to find how much light reaches it
    paint     that light is turned into a colour between two chosen greys
    write     everything goes into one .glb
    check     the file is read back and held to the brief's contract
    preview   the file, not the meshes above, is drawn at 320x240

Units are metres, +Y is up, the floor is y = 0, and the camera looks toward -Z.
"""

import json
import struct
import zlib
from dataclasses import dataclass
from pathlib import Path

import numpy as np

OUTPUT_DIR = Path(__file__).resolve().parent
GLB_PATH = OUTPUT_DIR / "gallery.glb"
PREVIEW_PATH = OUTPUT_DIR / "preview.png"


# ----------------------------------------------------------------------------
# The scene's measurements
# ----------------------------------------------------------------------------

SCREEN_WIDTH = 320
SCREEN_HEIGHT = 240

CAMERA_POSITION = np.array([0.0, 1.50, 2.25])
# Aimed a little above the umbrella. That sits it between the text bands, and puts the plinth's foot
# just below PRESS START, so the words lie on the plinth's plain face.
CAMERA_TARGET = np.array([0.0, 1.14, 0.0])
CAMERA_YFOV = 0.8727
CAMERA_ASPECT = 1.3333
CAMERA_ZNEAR = 0.5
CAMERA_ZFAR = 10.0

UMBRELLA_CENTRE = np.array([0.0, 1.0, 0.0])
UMBRELLA_SCALE = 1.1  # at scale 1 the umbrella is 1.0 m across

WALL_HEIGHT = 2.9  # past the top of the screen everywhere
FOOT_GAP = 0.045  # the walls stop this far above the floor, over a dark recess
RECESS_DEPTH = 0.03  # how far the dark strips sit behind the wall's face

BACK_WALL_Z = -1.25
BACK_WALL_LEFT_X = -2.05
SEAM_X = -0.47  # centre of the seam between the two back panels
SEAM_WIDTH = 0.026

RIGHT_WALL_X = 1.60
RIGHT_WALL_FRONT_Z = 0.15
LIGHT_GAP_WIDTH = 0.028  # the bright strip in the right-hand corner

LEFT_PANEL_CORNER = np.array([-1.13, 0.0, -0.62])  # front right corner of the freestanding panel
LEFT_PANEL_LENGTH = 1.15
LEFT_PANEL_THICKNESS = 0.15
LEFT_PANEL_ANGLE = np.radians(7.0)  # its left end comes toward the camera

# The plinth stands behind the umbrella, as in the Vine. Its front stays more than 0.13 m back, so the
# dome cannot touch it.
PLINTH_CENTRE_X = 0.0
PLINTH_CENTRE_Z = -0.32
PLINTH_WIDTH = 0.72
PLINTH_DEPTH = 0.28
PLINTH_HEIGHT = 0.62
PLINTH_ANGLE = np.radians(3.0)
PLINTH_BEVEL = 0.012

BOARD_WIDTH = 0.125
BOARD_GAP = 0.018
BOARD_ANGLE = np.radians(48.0)  # from +X toward the camera

RANDOM_SEED = 2013


# ----------------------------------------------------------------------------
# Paints: the colour of each surface in full light and in shade (sRGB)
# ----------------------------------------------------------------------------


@dataclass
class Paint:
    """A surface's colour in light and in shade, and the light levels where each applies.

    Light levels are what the bake measures: 1.0 is a surface seeing only bright ceiling.
    """

    lit: str
    shade: str
    lit_level: float
    shade_level: float


WALL_PAINT = Paint("#d8dadb", "#c4c7cc", lit_level=0.62, shade_level=0.54)
PLINTH_PAINT = Paint("#dcdedf", "#bcc0c6", lit_level=0.80, shade_level=0.58)
SHEET_PAINT = Paint("#eff1f0", "#bdc4c8", lit_level=0.77, shade_level=0.56)
BOARD_PAINT = Paint("#c0b299", "#a5977f", lit_level=0.78, shade_level=0.56)
TAPE_PAINT = Paint("#ec3f92", "#c22c74", lit_level=0.62, shade_level=0.50)
SEAM_PAINT = Paint("#7e8289", "#5c6068", lit_level=0.60, shade_level=0.42)
LIGHT_GAP_PAINT = Paint("#fbfdff", "#eceff3", lit_level=1.55, shade_level=1.25)
UMBRELLA_PAINT = Paint("#a0a0a0", "#808080", lit_level=0.8, shade_level=0.6)  # only bounces light in the bake


def srgb_to_linear(srgb):
    srgb = np.asarray(srgb, dtype=np.float64)
    return np.where(srgb <= 0.04045, srgb / 12.92, ((srgb + 0.055) / 1.055) ** 2.4)


def linear_to_srgb(linear):
    linear = np.clip(np.asarray(linear, dtype=np.float64), 0.0, 1.0)
    return np.where(linear <= 0.0031308, linear * 12.92, 1.055 * linear ** (1 / 2.4) - 0.055)


def hex_to_srgb(text):
    return np.array([int(text[i : i + 2], 16) for i in (1, 3, 5)]) / 255.0


def hex_to_linear(text):
    return srgb_to_linear(hex_to_srgb(text))


# ----------------------------------------------------------------------------
# Meshes
# ----------------------------------------------------------------------------


@dataclass
class Part:
    """One mesh in the scene. Triangles are counter-clockwise from the side that shows."""

    name: str
    paint: Paint
    positions: np.ndarray  # (vertices, 3)
    triangles: np.ndarray  # (triangles, 3)
    uvs: np.ndarray  # (vertices, 2), in metres along the surface until the file is written
    texture: str = None  # a key of TEXTURES, or None for vertex colour alone
    tone: np.ndarray = None  # (vertices,) small brightness changes: patchy paint, uneven boards
    light_points: np.ndarray = None  # where to measure the light, if not just above each vertex
    emission: float = 0.0  # light the surface gives off itself
    blocks_light: bool = True  # False for the tape, too thin to shade the sheet it lies on
    exported: bool = True  # False for the umbrella's stand-in, which only blocks light
    colours: np.ndarray = None  # (vertices, 3) linear, filled in by paint_parts

    def __post_init__(self):
        if self.tone is None:
            self.tone = np.ones(len(self.positions))


def grid(origin, across, up, across_steps, up_steps):
    """A flat grid facing the direction (across x up). Returns positions, triangles, uvs."""
    across_steps = np.asarray(across_steps, dtype=np.float64)
    up_steps = np.asarray(up_steps, dtype=np.float64)
    columns = len(across_steps)
    positions = []
    uvs = []
    for v in up_steps:
        for u in across_steps:
            positions.append(np.asarray(origin) + u * np.asarray(across) + v * np.asarray(up))
            uvs.append((u, v))
    triangles = []
    for row in range(len(up_steps) - 1):
        for column in range(columns - 1):
            lower_left = row * columns + column
            lower_right = lower_left + 1
            upper_left = lower_left + columns
            upper_right = upper_left + 1
            # Alternate the diagonal so the shading does not all lean one way.
            if (row + column) % 2 == 0:
                triangles.append((lower_left, lower_right, upper_right))
                triangles.append((lower_left, upper_right, upper_left))
            else:
                triangles.append((lower_left, lower_right, upper_left))
                triangles.append((lower_right, upper_right, upper_left))
    return np.array(positions), np.array(triangles), np.array(uvs)


def join(meshes):
    """Put several (positions, triangles, uvs) meshes together, sharing no vertices."""
    positions = []
    triangles = []
    uvs = []
    vertex_count = 0
    for mesh_positions, mesh_triangles, mesh_uvs in meshes:
        positions.append(mesh_positions)
        triangles.append(mesh_triangles + vertex_count)
        uvs.append(mesh_uvs)
        vertex_count += len(mesh_positions)
    return np.concatenate(positions), np.concatenate(triangles), np.concatenate(uvs)


def triangle_normals(positions, triangles):
    """Normals whose length is twice the triangle's area."""
    a, b, c = (positions[triangles[:, i]] for i in range(3))
    return np.cross(b - a, c - a)


def vertex_normals(positions, triangles):
    """Unit normals, averaged over each vertex's triangles by area."""
    normals = np.zeros_like(positions)
    face_normals = triangle_normals(positions, triangles)
    for corner in range(3):
        np.add.at(normals, triangles[:, corner], face_normals)
    return normals / np.linalg.norm(normals, axis=1, keepdims=True)


def split_creases(positions, triangles, uvs, crease_angle):
    """Split vertices where neighbouring triangles meet more sharply than crease_angle.

    Each side of the crease then gets its own colour, which is what makes a fold look sharp.
    """
    face_normals = triangle_normals(positions, triangles)
    face_normals /= np.linalg.norm(face_normals, axis=1, keepdims=True)
    cosine_limit = np.cos(crease_angle)

    new_positions = []
    new_uvs = []
    new_triangles = triangles.copy()
    for vertex in range(len(positions)):
        faces, corners = np.nonzero(triangles == vertex)
        ungrouped = list(range(len(faces)))
        while ungrouped:
            # Grow a group of faces that are smooth with one another across shared edges.
            group = [ungrouped.pop(0)]
            grew = True
            while grew:
                grew = False
                for candidate in list(ungrouped):
                    for member in group:
                        shares_edge = len(set(triangles[faces[candidate]]) & set(triangles[faces[member]])) == 2
                        smooth = face_normals[faces[candidate]] @ face_normals[faces[member]] > cosine_limit
                        if shares_edge and smooth:
                            group.append(candidate)
                            ungrouped.remove(candidate)
                            grew = True
                            break
            for member in group:
                new_triangles[faces[member], corners[member]] = len(new_positions)
            new_positions.append(positions[vertex])
            new_uvs.append(uvs[vertex])
    return np.array(new_positions), new_triangles, np.array(new_uvs)


def patchy_tone(count, amount, rng):
    """Small random brightness changes, so no surface is one flat colour."""
    return 1.0 + amount * rng.uniform(-1.0, 1.0, count)


# ----------------------------------------------------------------------------
# The walls
# ----------------------------------------------------------------------------

UP = np.array([0.0, 1.0, 0.0])
RIGHT = np.array([1.0, 0.0, 0.0])
TOWARD_CAMERA = np.array([0.0, 0.0, 1.0])

# Rows of vertices up the walls, closest together near the floor where the shading changes fastest.
WALL_ROWS = [FOOT_GAP, 0.14, 0.32, 0.62, 1.10, 1.75, WALL_HEIGHT]


def strip(origin, across, up, width, length_steps):
    """A narrow strip facing (across x up), lit as if seen from its own middle line."""
    positions, triangles, uvs = grid(origin, across, up, [0.0, width], length_steps)
    middle = positions + np.outer(width / 2 - uvs[:, 0], across)
    normal = np.cross(across, up)
    return positions, triangles, uvs, middle + 0.004 * normal


def make_back_wall(rng):
    seam_left = SEAM_X - SEAM_WIDTH / 2
    seam_right = SEAM_X + SEAM_WIDTH / 2
    light_gap_left = RIGHT_WALL_X - LIGHT_GAP_WIDTH

    left_columns = np.array([BACK_WALL_LEFT_X, -1.40, -1.18, -0.86, -0.60, seam_left])
    right_columns = np.array([seam_right, -0.30, 0.45, 0.95, 1.25, 1.44, light_gap_left])
    left_panel = grid([0, 0, BACK_WALL_Z], RIGHT, UP, left_columns, WALL_ROWS)
    right_panel = grid([0, 0, BACK_WALL_Z], RIGHT, UP, right_columns, WALL_ROWS)
    positions, triangles, uvs = join([left_panel, right_panel])

    # The right-hand panel is a slightly different white, as in the frame.
    tone = patchy_tone(len(positions), 0.012, rng)
    tone[len(left_panel[0]) :] *= 0.955
    return Part("back_wall", WALL_PAINT, positions, triangles, uvs, texture="paint", tone=tone)


def make_right_wall(rng):
    # Runs from the front to the back corner, so that it faces into the room.
    depth = RIGHT_WALL_FRONT_Z - BACK_WALL_Z
    columns = [0.0, 0.45 * depth, 0.68 * depth, 0.86 * depth, 0.96 * depth, depth + RECESS_DEPTH]
    positions, triangles, uvs = grid(
        [RIGHT_WALL_X, 0, RIGHT_WALL_FRONT_Z], -TOWARD_CAMERA, UP, columns, WALL_ROWS
    )
    positions, triangles = face_toward(positions, triangles, -RIGHT)
    tone = 0.97 * patchy_tone(len(positions), 0.012, rng)
    return Part("right_wall", WALL_PAINT, positions, triangles, uvs, texture="paint", tone=tone)


def face_toward(positions, triangles, direction):
    """Reverse the triangles if they face away from the given direction."""
    if triangle_normals(positions, triangles).sum(axis=0) @ direction < 0:
        triangles = triangles[:, ::-1]
    return positions, triangles


def left_panel_directions():
    """Unit vectors along the freestanding panel (rightward) and out of its front."""
    along = np.array([np.cos(LEFT_PANEL_ANGLE), 0.0, -np.sin(LEFT_PANEL_ANGLE)])
    front = np.cross(along, UP)
    return along, front


def make_left_panel(rng):
    along, front = left_panel_directions()
    front_columns = [-LEFT_PANEL_LENGTH, -0.62, -0.32, -0.12, 0.0]
    front_face = grid(LEFT_PANEL_CORNER, along, UP, front_columns, WALL_ROWS)
    edge_face = grid(LEFT_PANEL_CORNER, -front, UP, [0.0, LEFT_PANEL_THICKNESS], WALL_ROWS)
    positions, triangles, uvs = join([front_face, edge_face])

    # The panel's cut edge is a touch darker than its painted face, so it reads as an edge.
    tone = patchy_tone(len(positions), 0.012, rng)
    tone[len(front_face[0]) :] *= 0.84
    return Part("left_panel", WALL_PAINT, positions, triangles, uvs, texture="paint", tone=tone)


def make_seams(rng):
    """The dark strips: the seam between the back panels, and the gap under the walls."""
    overlap = 0.03  # each strip runs on behind the panels, so no crack can open beside it
    recess = np.array([0.0, 0.0, -RECESS_DEPTH])
    foot_height = FOOT_GAP + overlap

    seam = strip(
        [SEAM_X - SEAM_WIDTH / 2 - overlap, 0, BACK_WALL_Z] + recess,
        RIGHT, UP, SEAM_WIDTH + 2 * overlap, [0.0, 0.3, 1.1, 1.8, WALL_HEIGHT],
    )

    # The foot strips are long sideways and short upward, so "across" is down and "up" is along.
    down = -UP
    back_foot = strip(
        [BACK_WALL_LEFT_X, foot_height, BACK_WALL_Z] + recess,
        down, RIGHT, foot_height, [0.0, 0.7, 1.4, 2.2, 3.0, RIGHT_WALL_X - BACK_WALL_LEFT_X],
    )
    along, front = left_panel_directions()
    panel_foot = strip(
        LEFT_PANEL_CORNER - LEFT_PANEL_LENGTH * along + foot_height * UP - RECESS_DEPTH * front,
        down, along, foot_height, [0.0, 0.5, 0.9, LEFT_PANEL_LENGTH],
    )
    panel_edge_foot = strip(
        LEFT_PANEL_CORNER + foot_height * UP - RECESS_DEPTH * along,
        down, -front, foot_height, [0.0, LEFT_PANEL_THICKNESS],
    )
    right_foot = strip(
        [RIGHT_WALL_X + RECESS_DEPTH, foot_height, BACK_WALL_Z],
        down, TOWARD_CAMERA, foot_height, [0.0, 0.5, RIGHT_WALL_FRONT_Z - BACK_WALL_Z],
    )

    strips = [seam, back_foot, panel_foot, panel_edge_foot, right_foot]
    positions, triangles, uvs = join([(p, t, uv) for p, t, uv, _ in strips])
    light_points = np.concatenate([points for _, _, _, points in strips])
    tone = patchy_tone(len(positions), 0.08, rng)
    return Part("seams", SEAM_PAINT, positions, triangles, uvs, tone=tone, light_points=light_points)


def make_light_gap():
    """The bright strip in the right-hand corner, where light gets in."""
    overlap = 0.02
    positions, triangles, uvs, light_points = strip(
        np.array([RIGHT_WALL_X - LIGHT_GAP_WIDTH - overlap, 0.0, BACK_WALL_Z - RECESS_DEPTH / 2]),
        RIGHT, UP, LIGHT_GAP_WIDTH + overlap, [0.0, 0.14, 0.62, 1.4, WALL_HEIGHT],
    )
    light_points = light_points + 0.03 * TOWARD_CAMERA
    return Part("light_gap", LIGHT_GAP_PAINT, positions, triangles, uvs, light_points=light_points, emission=1.0)


# ----------------------------------------------------------------------------
# The plinth
# ----------------------------------------------------------------------------


def make_plinth(rng):
    """A box with narrow bevels on the edges that face the camera. It has no back or underside."""
    half_width = PLINTH_WIDTH / 2
    half_depth = PLINTH_DEPTH / 2
    top = PLINTH_HEIGHT
    bevel = PLINTH_BEVEL
    rows = [0.0, 0.10, 0.28, top - bevel]
    columns = [-half_width + bevel, 0.0, half_width - bevel]
    depth_steps = [-half_depth, 0.0, half_depth - bevel]

    front = grid([0, 0, half_depth], RIGHT, UP, columns, rows)
    right_side = grid([half_width, 0, 0], -TOWARD_CAMERA, UP, [-half_depth + bevel, 0.0, half_depth], rows)
    left_side = grid([-half_width, 0, 0], TOWARD_CAMERA, UP, depth_steps, rows)
    lid = grid([0, top, 0], RIGHT, -TOWARD_CAMERA, columns, [-half_depth + bevel, 0.0, half_depth])

    # The bevels lean between the faces they join.
    front_top = grid(
        [0, top - bevel, half_depth], RIGHT, np.array([0, bevel, -bevel]), columns, [0.0, 1.0]
    )
    front_right = grid(
        [half_width - bevel, 0, half_depth], np.array([bevel, 0, -bevel]), UP, [0.0, 1.0], rows
    )
    front_left = grid(
        [-half_width, 0, half_depth - bevel], np.array([bevel, 0, bevel]), UP, [0.0, 1.0], rows
    )
    # The lid's ends and the two top corners close the shape.
    lid_right = grid(
        [half_width - bevel, top, 0], np.array([bevel, -bevel, 0]), -TOWARD_CAMERA,
        [0.0, 1.0], [-half_depth + bevel, 0.0, half_depth],
    )
    lid_left = grid(
        [-half_width, top - bevel, 0], np.array([bevel, bevel, 0]), -TOWARD_CAMERA,
        [0.0, 1.0], [-half_depth + bevel, 0.0, half_depth],
    )
    corners = []
    for side in (-1, 1):
        corner_positions = np.array([
            [side * (half_width - bevel), top - bevel, half_depth],
            [side * half_width, top - bevel, half_depth - bevel],
            [side * (half_width - bevel), top, half_depth - bevel],
        ])
        corner_triangles = np.array([[0, 1, 2]])
        corner_positions, corner_triangles = face_toward(
            corner_positions, corner_triangles, np.array([side, 1.0, 1.0])
        )
        corners.append((corner_positions, corner_triangles, corner_positions[:, :2]))

    faces = [front, right_side, left_side, lid]
    bevels = [front_top, front_right, front_left, lid_right, lid_left] + corners
    positions, triangles, uvs = join(faces + bevels)

    # A worn edge catches the light.
    tone = patchy_tone(len(positions), 0.012, rng)
    face_vertex_count = sum(len(face[0]) for face in faces)
    tone[face_vertex_count:] *= 1.06

    cosine, sine = np.cos(PLINTH_ANGLE), np.sin(PLINTH_ANGLE)
    turn = np.array([[cosine, 0, sine], [0, 1, 0], [-sine, 0, cosine]])
    positions = positions @ turn.T + np.array([PLINTH_CENTRE_X, 0.0, PLINTH_CENTRE_Z])
    return Part("plinth", PLINTH_PAINT, positions, triangles, uvs, texture="paint", tone=tone)


# ----------------------------------------------------------------------------
# The floorboards, which only exist where the sheet leaves them bare
# ----------------------------------------------------------------------------

BARE_FLOOR_X = (-1.98, -0.42)
BARE_FLOOR_Z = (-0.60, 0.20)


def make_floorboards(rng):
    along = np.array([np.cos(BOARD_ANGLE), 0.0, np.sin(BOARD_ANGLE)])
    across = np.array([np.sin(BOARD_ANGLE), 0.0, -np.cos(BOARD_ANGLE)])
    pitch = BOARD_WIDTH + BOARD_GAP

    corners = np.array([[x, 0.0, z] for x in BARE_FLOOR_X for z in BARE_FLOOR_Z])
    first = int(np.floor((corners @ across).min() / pitch))
    last = int(np.ceil((corners @ across).max() / pitch))

    boards = []
    board_tones = []
    gaps = []
    for index in range(first, last):
        start = index * pitch
        extent = board_extent(along, across, start + BOARD_WIDTH / 2)
        if extent is None:
            continue
        near, far = extent
        segments = max(1, int(round((far - near) / 0.25)))
        lengths = np.linspace(near, far, segments + 1)
        positions, triangles, uvs = grid(np.zeros(3), along, across, lengths, [start, start + BOARD_WIDTH])
        positions, triangles = face_toward(positions, triangles, UP)
        # Slide the grain along and across so that no two boards show the same piece of it.
        uvs = uvs - [near, start] + rng.uniform(0.0, 1.0, 2)
        boards.append((positions, triangles, uvs))
        board_tones.append(np.full(len(positions), rng.uniform(0.90, 1.08)))

        # The gap is a dark strip just below, reaching under the boards on both sides.
        gap_positions, gap_triangles, gap_uvs = grid(
            np.array([0.0, -0.008, 0.0]), along, across,
            [near, far], [start + BOARD_WIDTH - 0.02, start + pitch + 0.02],
        )
        gap_positions, gap_triangles = face_toward(gap_positions, gap_triangles, UP)
        gaps.append((gap_positions, gap_triangles, gap_uvs))

    positions, triangles, uvs = join(boards)
    tone = np.concatenate(board_tones) * patchy_tone(len(positions), 0.03, rng)
    boards_part = Part("floorboards", BOARD_PAINT, positions, triangles, uvs, texture="wood", tone=tone)

    positions, triangles, uvs = join(gaps)
    gaps_part = Part(
        "floorboard_gaps", Paint("#857a67", "#6b6152", lit_level=0.78, shade_level=0.56), positions, triangles, uvs,
        tone=patchy_tone(len(positions), 0.10, rng), light_points=positions + 0.02 * UP,
    )
    return boards_part, gaps_part


def board_extent(along, across, offset):
    """Where the line at this offset enters and leaves the bare part of the floor."""
    near, far = -np.inf, np.inf
    for axis, (low, high) in ((0, BARE_FLOOR_X), (2, BARE_FLOOR_Z)):
        base = across[axis] * offset
        crossings = sorted(((low - base) / along[axis], (high - base) / along[axis]))
        near = max(near, crossings[0])
        far = min(far, crossings[1])
    if far - near < 0.10:
        return None
    return near, far


# ----------------------------------------------------------------------------
# The plastic sheet
# ----------------------------------------------------------------------------


@dataclass
class Fold:
    """A ridge in the sheet, along a curve through three (x, z) points."""

    start: tuple
    middle: tuple
    end: tuple
    height: float
    half_width: float

    def curve(self, count):
        t = np.linspace(0.0, 1.0, count)[:, None]
        start, middle, end = (np.array(p, dtype=np.float64) for p in (self.start, self.middle, self.end))
        control = 2.0 * middle - 0.5 * (start + end)  # so the curve passes through the middle point
        return (1 - t) ** 2 * start + 2 * t * (1 - t) * control + t**2 * end

    def length(self):
        return np.linalg.norm(np.diff(self.curve(20), axis=0), axis=1).sum()

    def vertex_count(self):
        """How many vertices to put along the crest."""
        return max(3, int(round(self.length() / 0.125)) + 1)

    def height_at(self, points):
        """The ridge's height over each point: a sharp crest, tapering toward both ends."""
        curve = self.curve(40)
        distances = np.linalg.norm(points[:, None, :] - curve[None, :, :], axis=2)
        nearest = distances.argmin(axis=1)
        across = distances[np.arange(len(points)), nearest] / self.half_width
        t = nearest / (len(curve) - 1)
        taper = 0.20 + 0.80 * np.sin(np.pi * t) ** 0.7
        return self.height * taper * np.clip(1.0 - across, 0.0, 1.0)


# The sheet's rolled front edge, from the foot of the left panel round to the front of the plinth.
HEM = np.array([
    (-1.98, -0.455), (-1.78, -0.440), (-1.58, -0.430), (-1.42, -0.415), (-1.28, -0.38), (-1.17, -0.31),
    (-1.09, -0.21), (-1.00, -0.12), (-0.88, -0.05), (-0.74, 0.02), (-0.60, 0.09), (-0.48, 0.16),
])

# The rest of its outline: along the front, up the right wall, and back along the back wall.
SHEET_BORDER = np.array([
    (-0.20, 0.17), (0.10, 0.17), (0.40, 0.17), (0.70, 0.17), (1.00, 0.17), (1.30, 0.17), (1.61, 0.17),
    (1.61, 0.04), (1.61, -0.10), (1.61, -0.26), (1.61, -0.42), (1.61, -0.60),
    (1.61, -0.78), (1.61, -0.98), (1.61, -1.13), (1.61, -1.265),
    (1.44, -1.265), (1.22, -1.265), (1.02, -1.265), (0.84, -1.265), (0.62, -1.265), (0.35, -1.265), (0.0, -1.265),
    (-0.35, -1.265), (-0.55, -1.265), (-0.72, -1.265), (-0.90, -1.265), (-1.08, -1.265),
    (-1.28, -1.265), (-1.60, -1.265),
    (-1.98, -0.95),
])

FOLDS = [
    # The roll just inside the hem.
    Fold((-1.95, -0.50), (-1.55, -0.49), (-1.30, -0.46), 0.030, 0.07),
    Fold((-1.25, -0.46), (-1.06, -0.30), (-0.93, -0.16), 0.060, 0.08),
    Fold((-0.92, -0.14), (-0.72, -0.04), (-0.44, 0.09), 0.060, 0.08),
    # On the left, long folds pulled toward the plinth.
    Fold((-1.18, -0.62), (-0.85, -0.58), (-0.42, -0.62), 0.080, 0.09),
    Fold((-1.00, -0.42), (-0.74, -0.37), (-0.40, -0.40), 0.075, 0.09),
    Fold((-1.04, -0.84), (-0.74, -0.88), (-0.42, -0.82), 0.065, 0.09),
    Fold((-0.76, -0.21), (-0.58, -0.19), (-0.38, -0.18), 0.055, 0.08),
    Fold((-0.95, -1.13), (-0.76, -1.05), (-0.48, -1.08), 0.050, 0.08),
    # In front of the plinth.
    Fold((-0.34, 0.02), (0.02, -0.03), (0.36, 0.01), 0.045, 0.08),
    # On the right, sweeps off the plinth, a ridge along the wall, and loose folds between.
    Fold((0.44, -0.46), (0.76, -0.32), (1.16, -0.26), 0.080, 0.09),
    Fold((0.42, -0.20), (0.76, -0.13), (1.24, -0.14), 0.070, 0.08),
    Fold((0.50, 0.02), (0.82, 0.03), (1.36, -0.03), 0.060, 0.07),
    Fold((1.40, -1.08), (1.36, -0.70), (1.45, -0.20), 0.075, 0.09),
    Fold((0.46, -0.80), (0.84, -0.64), (1.22, -0.62), 0.070, 0.09),
    Fold((0.62, -1.08), (0.90, -0.98), (1.22, -1.00), 0.050, 0.08),
    Fold((0.92, -0.48), (1.10, -0.44), (1.28, -0.50), 0.045, 0.07),
]

# Vertices close around the plinth's foot, to hold the dark line where it meets the sheet.
PLINTH_FOOT = np.array([
    (-0.39, -0.46), (-0.39, -0.30), (-0.38, -0.145), (-0.19, -0.135), (0.0, -0.13), (0.19, -0.125), (0.37, -0.12),
    (0.39, -0.28), (0.39, -0.46),
])


def sheet_height(points, rng_phase):
    """How far the sheet lies above the boards at each (x, z) point."""
    x, z = points[:, 0], points[:, 1]
    rumple = 0.5 + 0.25 * np.sin(9.1 * x + 5.3 * z + rng_phase[0]) + 0.25 * np.sin(12.7 * z - 7.9 * x + rng_phase[1])
    height = 0.010 + 0.014 * rumple
    height += np.max([fold.height_at(points) for fold in FOLDS], axis=0)
    # Where it reaches the back and right walls the spare plastic piles up a little, unevenly.
    to_right_wall = RIGHT_WALL_X - x
    to_back_wall = z - BACK_WALL_Z
    height += 0.045 * np.exp(-np.maximum(to_right_wall, 0) / 0.05) * (0.55 + 0.45 * np.sin(8.0 * z + rng_phase[2]))
    height += 0.030 * np.exp(-np.maximum(to_back_wall, 0) / 0.05) * (0.50 + 0.50 * np.sin(6.0 * x + rng_phase[3]))
    return height


def sheet_spacing(point):
    """How far apart to scatter vertices: close where the camera sees the sheet, wide where it cannot."""
    on_floor = np.array([point[0], 0.0, point[1]])
    column, row = project_to_screen(on_floor, CAMERA_POSITION, camera_rotation(), CAMERA_YFOV)
    behind_plinth = 124 < column < 196 and point[1] < PLINTH_CENTRE_Z
    behind_panel = point[0] < LEFT_PANEL_CORNER[0] - 0.12 and point[1] < LEFT_PANEL_CORNER[2] - 0.05
    off_screen = not (-12 < column < SCREEN_WIDTH + 12 and row < SCREEN_HEIGHT + 8)
    if behind_plinth or behind_panel or off_screen:
        return 0.40
    return 0.15


def make_sheet(rng):
    outline = np.concatenate([HEM, SHEET_BORDER])
    points = list(outline)

    def add_point(point, spacing):
        distances = np.linalg.norm(np.array(points) - point, axis=1)
        if distances.min() >= spacing and inside_polygon(point, outline):
            points.append(np.asarray(point, dtype=np.float64))

    for point in PLINTH_FOOT:
        add_point(point, 0.03)
    # Each fold is three matching rows of vertices, its crest and the foot of either side, so that
    # edges run along it and straight down it. The crests go first, to win where folds meet.
    for fold in FOLDS:
        for point in fold.curve(fold.vertex_count()):
            add_point(point, 0.05)
    for fold in FOLDS:
        curve = fold.curve(fold.vertex_count())
        direction = np.gradient(curve, axis=0)
        sideways = np.stack([-direction[:, 1], direction[:, 0]], axis=1)
        sideways /= np.linalg.norm(sideways, axis=1, keepdims=True)
        for side in (-1.0, 1.0):
            for point in curve + side * fold.half_width * sideways:
                add_point(point, 0.06)
    # Then scatter the rest between the folds, but not on them.
    for _ in range(6000):
        point = np.array([rng.uniform(-2.0, 1.62), rng.uniform(-1.27, 0.17)])
        on_a_fold = any(fold.height_at(point[None, :])[0] > 0 for fold in FOLDS)
        if not on_a_fold:
            add_point(point, sheet_spacing(point))

    points = np.array(points)
    triangles = delaunay(points)
    centroids = points[triangles].mean(axis=1)
    triangles = triangles[[inside_polygon(centroid, outline) for centroid in centroids]]

    heights = sheet_height(points, rng.uniform(0.0, 2 * np.pi, 4))
    heights[: len(HEM)] = 0.002  # the hem rests on the boards
    positions = np.stack([points[:, 0], heights, points[:, 1]], axis=1)
    facing = triangle_normals(positions, triangles)[:, 1]
    triangles[facing < 0] = triangles[facing < 0][:, ::-1]

    positions, triangles, uvs = split_creases(positions, triangles, points, crease_angle=np.radians(45.0))
    tone = patchy_tone(len(positions), 0.018, rng)
    return Part("sheet", SHEET_PAINT, positions, triangles, uvs, texture="plastic", tone=tone)


def make_tape(sheet, rng):
    """A scrap of pink tape with one folded corner, lying on the sheet."""
    centre = np.array([-0.56, 0.0, -0.085])
    shape = np.array([(-0.075, 0.000), (0.010, -0.050), (0.070, 0.070), (0.030, 0.085), (-0.010, 0.012)])
    lift = np.array([0.008, 0.012, 0.005, 0.005, 0.009])
    positions = np.array([
        centre + [x, height_on(sheet, centre[0] + x, centre[2] + z) + rise, z]
        for (x, z), rise in zip(shape, lift)
    ])
    triangles = np.array([[0, 4, 1], [1, 4, 2], [4, 3, 2]])
    positions, triangles = face_toward(positions, triangles, UP)
    # Its triangles are stiffer than the sheet's, so raise it until no fold pokes through.
    middles = np.concatenate([
        positions[triangles].mean(axis=1),
        (positions[triangles] + positions[np.roll(triangles, 1, axis=1)]).reshape(-1, 3) / 2,
    ])
    clearance = min(y - height_on(sheet, x, z) for x, y, z in middles)
    positions[:, 1] += max(0.0, 0.005 - clearance)
    tone = patchy_tone(len(positions), 0.10, rng)
    return Part("tape", TAPE_PAINT, positions, triangles, shape, tone=tone, blocks_light=False)


def height_on(part, x, z):
    """The height of a part's surface at (x, z)."""
    for a, b, c in part.positions[part.triangles]:
        edges = np.array([[b[0] - a[0], c[0] - a[0]], [b[2] - a[2], c[2] - a[2]]])
        if abs(np.linalg.det(edges)) < 1e-9:
            continue
        u, v = np.linalg.solve(edges, [x - a[0], z - a[2]])
        if u >= -1e-9 and v >= -1e-9 and u + v <= 1 + 1e-9:
            return a[1] + u * (b[1] - a[1]) + v * (c[1] - a[1])
    raise ValueError(f"nothing in {part.name} at x={x}, z={z}")


def inside_polygon(point, polygon):
    x, y = point
    inside = False
    for (x0, y0), (x1, y1) in zip(polygon, np.roll(polygon, -1, axis=0)):
        if (y0 > y) != (y1 > y):
            if x < x0 + (y - y0) * (x1 - x0) / (y1 - y0):
                inside = not inside
    return inside


def delaunay(points):
    """Delaunay triangulation of 2D points, by adding them one at a time (Bowyer-Watson)."""
    count = len(points)
    # Points in exact lines make the method fragile, so triangulate very slightly shaken copies.
    shaken = points + np.random.default_rng(1).uniform(-1e-6, 1e-6, points.shape)
    vertices = np.concatenate([shaken, [(-900.0, -900.0), (900.0, -900.0), (0.0, 900.0)]])

    def circumcircle(triangle):
        (ax, ay), (bx, by), (cx, cy) = vertices[list(triangle)]
        d = 2 * (ax * (by - cy) + bx * (cy - ay) + cx * (ay - by))
        a2, b2, c2 = ax * ax + ay * ay, bx * bx + by * by, cx * cx + cy * cy
        x = (a2 * (by - cy) + b2 * (cy - ay) + c2 * (ay - by)) / d
        y = (a2 * (cx - bx) + b2 * (ax - cx) + c2 * (bx - ax)) / d
        return x, y, (ax - x) ** 2 + (ay - y) ** 2

    circles = {(count, count + 1, count + 2): circumcircle((count, count + 1, count + 2))}
    for index in range(count):
        px, py = vertices[index]
        broken = [t for t, (x, y, r2) in circles.items() if (px - x) ** 2 + (py - y) ** 2 < r2]
        edges = {}
        for a, b, c in broken:
            del circles[(a, b, c)]
            for edge in ((a, b), (b, c), (c, a)):
                key = tuple(sorted(edge))
                edges[key] = edges.get(key, 0) + 1
        for (a, b), uses in edges.items():
            if uses == 1:  # the rim of the hole left by the broken triangles
                circles[(a, b, index)] = circumcircle((a, b, index))

    triangles = np.array([t for t in circles if max(t) < count])
    a, b, c = (points[triangles[:, i]] for i in range(3))
    area = 0.5 * np.abs((b - a)[:, 0] * (c - a)[:, 1] - (b - a)[:, 1] * (c - a)[:, 0])
    return triangles[area > 1e-4]


# ----------------------------------------------------------------------------
# The umbrella's stand-in, which blocks light in the bake but is not exported
# ----------------------------------------------------------------------------


def make_umbrella_stand_in():
    angles = np.linspace(0.0, 2 * np.pi, 14, endpoint=False)
    rim = np.stack([np.cos(angles), np.sin(angles), np.zeros(14)], axis=1) * 0.5 * UMBRELLA_SCALE
    positions = np.concatenate([[UMBRELLA_CENTRE], UMBRELLA_CENTRE + rim])
    triangles = np.array([[0, 1 + i, 1 + (i + 1) % 14] for i in range(14)])
    return Part("umbrella_stand_in", UMBRELLA_PAINT, positions, triangles, positions[:, :2], exported=False)


# ----------------------------------------------------------------------------
# Baking the light
# ----------------------------------------------------------------------------

RAYS_PER_VERTEX = 1024
BOUNCES = 4
KEY_DIRECTION = np.array([0.35, 0.80, 0.50]) / np.linalg.norm([0.35, 0.80, 0.50])


def room_light(directions):
    """How bright the unmodelled part of the room looks in each direction.

    A flat fluorescent ceiling above, a dimmer room behind the camera, and slightly more light
    from the tubes in front of the wall, to the right.
    """
    height = directions[:, 1]
    ceiling = np.clip((height + 0.05) / 0.55, 0.0, 1.0)
    ceiling = ceiling * ceiling * (3.0 - 2.0 * ceiling)
    key = np.clip(directions @ KEY_DIRECTION, 0.0, 1.0) ** 4
    return 0.42 + 0.46 * ceiling + 0.22 * key


def cosine_hemisphere(count):
    """Evenly spread directions about +Z, denser toward it, so that a plain mean gives the light received."""
    index = np.arange(count) + 0.5
    radius = np.sqrt(index / count)
    angle = index * np.pi * (3.0 - np.sqrt(5.0))
    return np.stack([radius * np.cos(angle), radius * np.sin(angle), np.sqrt(1.0 - index / count)], axis=1)


def frame_around(normal):
    """Two unit vectors that make a right-handed frame with the normal."""
    helper = np.array([0.0, 0.0, 1.0]) if abs(normal[1]) > 0.9 else np.array([0.0, 1.0, 0.0])
    tangent = np.cross(helper, normal)
    tangent /= np.linalg.norm(tangent)
    return tangent, np.cross(normal, tangent)


def nearest_hits(origin, directions, corners):
    """For rays from one point: the nearest triangle each hits (or -1), and where in it.

    Seen from the origin, a ray passes through a triangle when it lies on the same side of the
    three planes through the origin and the triangle's edges.
    """
    a, b, c = (corners[:, i] - origin for i in range(3))
    weight_a = directions @ np.cross(b, c).T
    weight_b = directions @ np.cross(c, a).T
    weight_c = directions @ np.cross(a, b).T
    total = weight_a + weight_b + weight_c
    volume = np.einsum("ij,ij->i", a, np.cross(b, c))
    same_side = ((weight_a > 0) & (weight_b > 0) & (weight_c > 0)) | ((weight_a < 0) & (weight_b < 0) & (weight_c < 0))
    with np.errstate(divide="ignore", invalid="ignore"):
        distance = volume / total
    distance = np.where(same_side & (distance > 1e-4), distance, np.inf)

    nearest = distance.argmin(axis=1)
    rays = np.arange(len(directions))
    hit = np.isfinite(distance[rays, nearest])
    weights = np.stack([weight_a[rays, nearest], weight_b[rays, nearest], weight_c[rays, nearest]], axis=1)
    weights = np.where(hit[:, None], weights / np.where(hit, total[rays, nearest], 1.0)[:, None], 0.0)
    return np.where(hit, nearest, -1), weights


def light_sample_points(part, normals):
    """Just above each vertex, and drawn slightly in from edges so it is not inside a neighbour."""
    if part.light_points is not None:
        return part.light_points
    centroids = part.positions[part.triangles].mean(axis=1)
    totals = np.zeros_like(part.positions)
    counts = np.zeros(len(part.positions))
    for corner in range(3):
        np.add.at(totals, part.triangles[:, corner], centroids)
        np.add.at(counts, part.triangles[:, corner], 1)
    inward = totals / counts[:, None] - part.positions
    distance = np.linalg.norm(inward, axis=1, keepdims=True)
    inward *= np.minimum(0.15, 0.03 / np.maximum(distance, 1e-9))
    return part.positions + inward + 0.006 * normals


def bake_light(parts):
    """The light reaching each vertex of each part, after several bounces. 1.0 is full ceiling light."""
    offsets = np.cumsum([0] + [len(part.positions) for part in parts])
    triangles = np.concatenate([
        part.triangles + offset for part, offset in zip(parts, offsets) if part.blocks_light
    ])
    positions = np.concatenate([part.positions for part in parts]).astype(np.float32)
    normals = np.concatenate([vertex_normals(part.positions, part.triangles) for part in parts])
    points = np.concatenate([
        light_sample_points(part, normals[start:end])
        for part, start, end in zip(parts, offsets[:-1], offsets[1:])
    ])
    emission = np.concatenate([np.full(len(part.positions), part.emission) for part in parts])
    reflectance = np.concatenate([
        np.full(len(part.positions), hex_to_linear(part.paint.lit).mean()) for part in parts
    ])
    corners = positions[triangles]
    hemisphere = cosine_hemisphere(RAYS_PER_VERTEX)

    from_room = np.zeros(len(points))
    hit_vertices = np.zeros((len(points), RAYS_PER_VERTEX, 3), dtype=np.int32)
    hit_weights = np.zeros((len(points), RAYS_PER_VERTEX, 3), dtype=np.float32)
    for index, (point, normal) in enumerate(zip(points, normals)):
        tangent, bitangent = frame_around(normal)
        directions = hemisphere @ np.stack([tangent, bitangent, normal])
        hits, weights = nearest_hits(point.astype(np.float32), directions.astype(np.float32), corners)
        from_room[index] = np.where(hits < 0, room_light(directions), 0.0).mean()
        hit_vertices[index] = triangles[hits]
        hit_weights[index] = weights  # all zero where the ray left the room

    light = emission + from_room
    for _ in range(BOUNCES):
        bounced = (reflectance * light)[hit_vertices] * hit_weights
        light = emission + from_room + bounced.sum(axis=2).mean(axis=1)
    return [light[start:end] for start, end in zip(offsets[:-1], offsets[1:])]


# ----------------------------------------------------------------------------
# Textures: greyscale, tiling, and mostly near white, since they multiply the vertex colours
# ----------------------------------------------------------------------------


def tiling_noise(width, height, scale_x, scale_y, rng):
    """Smooth random noise that repeats, with features about scale_x by scale_y texels. Mean 0, spread 1."""
    frequency_x = np.fft.fftfreq(width)[None, :]
    frequency_y = np.fft.fftfreq(height)[:, None]
    keep = np.exp(-0.5 * ((frequency_x * scale_x * 2) ** 2 + (frequency_y * scale_y * 2) ** 2))
    noise = np.fft.ifft2(np.fft.fft2(rng.normal(size=(height, width))) * keep).real
    noise -= noise.mean()
    return noise / noise.std()


def quantise(image, bits):
    """Round to the levels an N64 I4 or I8 texture has, so that storing it loses nothing."""
    levels = 2**bits - 1
    return (np.round(np.clip(image, 0.0, 1.0) * levels) * (255 // levels)).astype(np.uint8)


def make_paint_texture(rng):
    """Roller-painted wall: fine stipple over faint upright streaks."""
    stipple = tiling_noise(64, 32, 1.5, 1.8, rng)
    streaks = tiling_noise(64, 32, 4.0, 14.0, rng)
    return quantise(0.965 + 0.008 * stipple + 0.007 * streaks, bits=8)


def make_wood_texture(rng):
    """Pale board: long grain, with a few darker lines."""
    broad = tiling_noise(64, 64, 26.0, 4.0, rng)
    fine = tiling_noise(64, 64, 18.0, 1.4, rng)
    lines = np.clip(tiling_noise(64, 64, 22.0, 1.8, rng) - 1.0, 0.0, 2.0)
    return quantise(0.91 + 0.030 * broad + 0.030 * fine - 0.07 * lines, bits=4)


def make_plastic_texture(rng):
    """Crinkled plastic: faint cloudiness, with thin creases where a smooth noise crosses zero."""
    cloudy = tiling_noise(64, 32, 7.0, 4.0, rng)
    creases = np.exp(-((tiling_noise(64, 32, 9.0, 4.0, rng) / 0.20) ** 2))
    return quantise(0.97 + 0.009 * cloudy - 0.035 * creases, bits=8)


@dataclass
class Texture:
    image: np.ndarray  # (height, width) uint8
    metres: tuple  # the width and height that one repeat covers on a surface
    bits: int  # what the N64 needs to store it without loss


def make_textures(rng):
    return {
        "paint": Texture(make_paint_texture(rng), metres=(1.0, 0.5), bits=8),
        "wood": Texture(make_wood_texture(rng), metres=(0.9, 0.36), bits=4),
        "plastic": Texture(make_plastic_texture(rng), metres=(1.0, 0.5), bits=8),
    }


# ----------------------------------------------------------------------------
# Turning light into colour
# ----------------------------------------------------------------------------


def paint_parts(parts, lights, textures):
    """Give every vertex its colour: linear light, before the texture multiplies it."""
    for part, light in zip(parts, lights):
        paint = part.paint
        lit = hex_to_linear(paint.lit)
        shade = hex_to_linear(paint.shade)
        # 0 in full light, 1 at the shade colour, and on past it in the darkest corners.
        depth = (paint.lit_level - light) / (paint.lit_level - paint.shade_level)
        depth = np.maximum(depth, -0.35)
        colours = lit * (shade / lit) ** depth[:, None]
        colours *= part.tone[:, None]
        if part.texture is not None:
            # Make up for the texture's own darkness, so the paint's colours come out as written.
            colours /= srgb_to_linear(textures[part.texture].image / 255.0).mean()
        part.colours = np.clip(colours, 0.0, 1.0)


# ----------------------------------------------------------------------------
# Writing the .glb
# ----------------------------------------------------------------------------

FLOAT = 5126
UNSIGNED_SHORT = 5123
ARRAY_BUFFER = 34962
ELEMENT_ARRAY_BUFFER = 34963
TRIANGLES_MODE = 4
REPEAT = 10497
LINEAR = 9729


def encode_png(image):
    """An 8-bit PNG: (height, width) for greyscale, (height, width, 3) for colour."""
    height, width = image.shape[:2]
    colour_type = 0 if image.ndim == 2 else 2
    rows = image.reshape(height, -1)
    raw = b"".join(b"\x00" + row.tobytes() for row in rows)

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    header = struct.pack(">IIBBBBB", width, height, 8, colour_type, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b"")


class GlbWriter:
    """Collects the JSON and the binary buffer of a glTF file."""

    def __init__(self):
        self.binary = bytearray()
        self.gltf = {
            "asset": {"version": "2.0", "generator": "make_gallery.py"},
            "extensionsUsed": ["KHR_materials_unlit"],
            "scene": 0,
            "scenes": [{"name": "gallery", "nodes": []}],
            "nodes": [],
            "cameras": [],
            "meshes": [],
            "materials": [],
            "textures": [],
            "images": [],
            "samplers": [{"magFilter": LINEAR, "minFilter": LINEAR, "wrapS": REPEAT, "wrapT": REPEAT}],
            "accessors": [],
            "bufferViews": [],
        }

    def add(self, kind, item):
        self.gltf[kind].append(item)
        return len(self.gltf[kind]) - 1

    def add_node(self, node):
        self.gltf["scenes"][0]["nodes"].append(self.add("nodes", node))

    def add_bytes(self, data, target=None):
        while len(self.binary) % 4 != 0:
            self.binary.append(0)
        view = {"buffer": 0, "byteOffset": len(self.binary), "byteLength": len(data)}
        if target is not None:
            view["target"] = target
        self.binary += data
        return self.add("bufferViews", view)

    def add_floats(self, array, kind, with_bounds=False):
        array = np.asarray(array, dtype="<f4")
        accessor = {
            "bufferView": self.add_bytes(array.tobytes(), ARRAY_BUFFER),
            "componentType": FLOAT, "count": len(array), "type": kind,
        }
        if with_bounds:
            accessor["min"] = array.min(axis=0).tolist()
            accessor["max"] = array.max(axis=0).tolist()
        return self.add("accessors", accessor)

    def add_indices(self, triangles):
        array = np.asarray(triangles, dtype="<u2").reshape(-1)
        view = self.add_bytes(array.tobytes(), ELEMENT_ARRAY_BUFFER)
        return self.add("accessors", {
            "bufferView": view, "componentType": UNSIGNED_SHORT, "count": len(array), "type": "SCALAR",
        })

    def write(self, path):
        while len(self.binary) % 4 != 0:
            self.binary.append(0)
        self.gltf["buffers"] = [{"byteLength": len(self.binary)}]
        text = json.dumps(self.gltf, separators=(",", ":")).encode()
        text += b" " * (-len(text) % 4)
        length = 12 + 8 + len(text) + 8 + len(self.binary)
        path.write_bytes(
            struct.pack("<4sII", b"glTF", 2, length)
            + struct.pack("<I4s", len(text), b"JSON") + text
            + struct.pack("<I4s", len(self.binary), b"BIN\x00") + bytes(self.binary)
        )


def camera_rotation():
    """The rotation that turns a camera looking along -Z toward the target, as a matrix."""
    backward = CAMERA_POSITION - CAMERA_TARGET
    backward /= np.linalg.norm(backward)
    right = np.cross(UP, backward)
    right /= np.linalg.norm(right)
    return np.stack([right, np.cross(backward, right), backward], axis=1)


def matrix_to_quaternion(matrix):
    """As glTF wants it: x, y, z, w. Fine for turns well short of half a circle, which this is."""
    w = 0.5 * np.sqrt(1.0 + np.trace(matrix))
    x = (matrix[2, 1] - matrix[1, 2]) / (4 * w)
    y = (matrix[0, 2] - matrix[2, 0]) / (4 * w)
    z = (matrix[1, 0] - matrix[0, 1]) / (4 * w)
    return np.array([x, y, z, w])


def quaternion_to_matrix(quaternion):
    x, y, z, w = quaternion
    return np.array([
        [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
        [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
        [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)],
    ])


def project_to_screen(point, position, rotation, yfov):
    """The column and row where a world point lands on the 320x240 screen."""
    local = (np.asarray(point) - position) @ rotation
    focal = (SCREEN_HEIGHT / 2) / np.tan(yfov / 2)
    return SCREEN_WIDTH / 2 + focal * local[0] / -local[2], SCREEN_HEIGHT / 2 - focal * local[1] / -local[2]


def write_glb(path, parts, textures):
    glb = GlbWriter()

    camera = glb.add("cameras", {
        "name": "camera",
        "type": "perspective",
        "perspective": {
            "yfov": CAMERA_YFOV, "aspectRatio": CAMERA_ASPECT, "znear": CAMERA_ZNEAR, "zfar": CAMERA_ZFAR,
        },
    })
    glb.add_node({
        "name": "camera",
        "camera": camera,
        "translation": CAMERA_POSITION.tolist(),
        "rotation": matrix_to_quaternion(camera_rotation()).tolist(),
    })
    glb.add_node({
        "name": "umbrella",
        "translation": UMBRELLA_CENTRE.tolist(),
        "scale": [UMBRELLA_SCALE] * 3,
    })

    def add_material(name, pbr):
        return glb.add("materials", {
            "name": name, "pbrMetallicRoughness": pbr, "extensions": {"KHR_materials_unlit": {}},
        })

    white = [1.0, 1.0, 1.0, 1.0]
    materials = {None: add_material("plain", {"baseColorFactor": white})}
    for name, texture in textures.items():
        image = glb.add("images", {
            "name": name, "mimeType": "image/png", "bufferView": glb.add_bytes(encode_png(texture.image)),
        })
        source = glb.add("textures", {"name": name, "sampler": 0, "source": image})
        materials[name] = add_material(name, {"baseColorFactor": white, "baseColorTexture": {"index": source}})

    for part in parts:
        attributes = {
            "POSITION": glb.add_floats(part.positions, "VEC3", with_bounds=True),
            "COLOR_0": glb.add_floats(part.colours, "VEC3"),
        }
        if part.texture is not None:
            uvs = part.uvs / textures[part.texture].metres
            uvs = uvs - np.floor(uvs.min(axis=0))  # keep the coordinates small, for the N64's fixed point
            attributes["TEXCOORD_0"] = glb.add_floats(uvs, "VEC2")
        mesh = glb.add("meshes", {"name": part.name, "primitives": [{
            "attributes": attributes,
            "indices": glb.add_indices(part.triangles),
            "material": materials[part.texture],
            "mode": TRIANGLES_MODE,
        }]})
        glb.add_node({"name": part.name, "mesh": mesh})

    glb.write(path)


# ----------------------------------------------------------------------------
# Reading the .glb back, and holding it to the contract
# ----------------------------------------------------------------------------

MAX_TRIANGLES = 1000
MAX_TEXTURES = 4
MAX_TEXTURE_SIZE = 64
TMEM_BYTES = 4096


def decode_grey_png(data):
    """Read back the kind of PNG encode_png writes: 8-bit greyscale, unfiltered."""
    width, height, depth, colour_type = struct.unpack(">IIBB", data[16:26])
    if (depth, colour_type) != (8, 0):
        raise ValueError("textures must be 8-bit greyscale PNGs")
    compressed = b""
    position = 8
    while position < len(data):
        length, kind = struct.unpack(">I4s", data[position : position + 8])
        if kind == b"IDAT":
            compressed += data[position + 8 : position + 8 + length]
        position += 12 + length
    rows = np.frombuffer(zlib.decompress(compressed), dtype=np.uint8).reshape(height, width + 1)
    if rows[:, 0].any():
        raise ValueError("this reader only handles unfiltered PNG rows")
    return rows[:, 1:]


class GlbReader:
    """Reads back a file that write_glb made."""

    def __init__(self, path):
        data = path.read_bytes()
        magic, version, length = struct.unpack("<4sII", data[:12])
        if (magic, version, length) != (b"glTF", 2, len(data)):
            raise ValueError(f"{path} is not a glTF 2.0 binary file")
        json_length = struct.unpack("<I", data[12:16])[0]
        self.gltf = json.loads(data[20 : 20 + json_length])
        self.binary = data[20 + json_length + 8 :]

    def view(self, index):
        view = self.gltf["bufferViews"][index]
        return self.binary[view["byteOffset"] : view["byteOffset"] + view["byteLength"]]

    def accessor(self, index):
        accessor = self.gltf["accessors"][index]
        dtype = {FLOAT: "<f4", UNSIGNED_SHORT: "<u2"}[accessor["componentType"]]
        width = {"SCALAR": 1, "VEC2": 2, "VEC3": 3}[accessor["type"]]
        return np.frombuffer(self.view(accessor["bufferView"]), dtype=dtype).reshape(accessor["count"], width)

    def node(self, name):
        (node,) = [node for node in self.gltf["nodes"] if node["name"] == name]
        return node

    def camera(self):
        """The camera's position, its rotation as a matrix, and its vertical field of view."""
        node = self.node("camera")
        yfov = self.gltf["cameras"][node["camera"]]["perspective"]["yfov"]
        return np.array(node["translation"]), quaternion_to_matrix(node["rotation"]), yfov

    def primitives(self):
        """Every (name, primitive) pair. The mesh nodes have no transforms, so positions are world ones."""
        for node in self.gltf["nodes"]:
            if "mesh" in node:
                for primitive in self.gltf["meshes"][node["mesh"]]["primitives"]:
                    yield node["name"], primitive

    def texture_images(self):
        return [decode_grey_png(self.view(image["bufferView"])) for image in self.gltf["images"]]


def require(condition, rule):
    if not condition:
        raise ValueError(f"contract broken: {rule}")


def check_contract(path):
    glb = GlbReader(path)
    camera = glb.gltf["cameras"][glb.node("camera")["camera"]]["perspective"]
    require(camera["yfov"] == 0.8727 and camera["aspectRatio"] == 1.3333, "the camera's yfov and aspectRatio")
    require("mesh" not in glb.node("umbrella"), "the umbrella node is empty")
    require(all("KHR_materials_unlit" in m["extensions"] for m in glb.gltf["materials"]), "materials are unlit")

    triangle_count = 0
    for name, primitive in glb.primitives():
        require(primitive["mode"] == TRIANGLES_MODE and "indices" in primitive, f"{name}: indexed TRIANGLES")
        require("COLOR_0" in primitive["attributes"], f"{name}: COLOR_0 on every primitive")
        positions = glb.accessor(primitive["attributes"]["POSITION"])
        colours = glb.accessor(primitive["attributes"]["COLOR_0"])
        triangles = glb.accessor(primitive["indices"]).reshape(-1, 3)
        areas = np.linalg.norm(triangle_normals(positions.astype(np.float64), triangles), axis=1) / 2
        require(triangles.max() < len(positions), f"{name}: indices within range")
        require(areas.min() > 1e-7, f"{name}: no empty triangles")
        require(colours.min() >= 0 and colours.max() <= 1, f"{name}: colours from 0 to 1")
        require(np.ptp(colours, axis=0).max() > 0.005, f"{name}: not one flat colour")
        triangle_count += len(triangles)
    require(triangle_count <= MAX_TRIANGLES, f"{triangle_count} triangles is more than {MAX_TRIANGLES}")

    images = glb.texture_images()
    require(len(images) <= MAX_TEXTURES, f"no more than {MAX_TEXTURES} textures")
    for image in images:
        for size in image.shape:
            require(size <= MAX_TEXTURE_SIZE and size & (size - 1) == 0, "texture sizes")
        require(image.size <= TMEM_BYTES, "a texture fits in texture memory")

    # The umbrella must stay clear of the logo's rows and the PRESS START line.
    umbrella = glb.node("umbrella")
    rows = []
    for angle in np.linspace(0, 2 * np.pi, 64):
        for depth in (-0.12, 0.0, 0.12):  # the dome may be drawn on either side of the node
            local = np.array([0.5 * np.cos(angle), 0.5 * np.sin(angle), depth])
            point = umbrella["translation"] + local * umbrella["scale"]
            rows.append(project_to_screen(point, *glb.camera())[1])
    require(min(rows) > 60 and max(rows) < 210, "the umbrella is clear of the text bands")
    return triangle_count, (min(rows), max(rows))


# ----------------------------------------------------------------------------
# The preview: a small rasterizer that combines colours the way the N64 will
# ----------------------------------------------------------------------------

# The umbrella's panels, clockwise from the top, roughly as in the frame.
UMBRELLA_PANELS = [
    "#a9cfe6", "#1f5fcb", "#1b57c4", "#23232b", "#d0508f", "#5a0d1c", "#7a0f1e",
    "#c81820", "#ee7d14", "#e6c93f", "#e8dc78", "#f3ee12", "#86df66", "#2f8a83",
]


def umbrella_triangles(node):
    """A flat disc in the umbrella's colours, to stand in for the one the title screen draws."""
    centre = np.array(node["translation"])
    radius = 0.5 * node["scale"][0]
    angles = np.pi / 2 - np.linspace(0, 2 * np.pi, len(UMBRELLA_PANELS) + 1)
    rim = centre + radius * np.stack([np.cos(angles), np.sin(angles), np.zeros_like(angles)], axis=1)
    for index, panel in enumerate(UMBRELLA_PANELS):
        yield np.array([centre, rim[index + 1], rim[index]]), np.tile(hex_to_srgb(panel), (3, 1))


def render(path, supersample=4, with_umbrella=True):
    """Draw the file. Returns the 320x240 picture (sRGB, 0 to 1) and how much of each pixel was covered.

    As on the N64, vertex colours become sRGB first; they are then blended across the triangle and
    multiplied by the texture as they are.
    """
    glb = GlbReader(path)
    width, height = SCREEN_WIDTH * supersample, SCREEN_HEIGHT * supersample
    picture = np.zeros((height, width, 3))
    depth_buffer = np.full((height, width), np.inf)
    camera_position, rotation, yfov = glb.camera()
    focal = (height / 2) / np.tan(yfov / 2)
    images = glb.texture_images()

    def draw(corners, colours, uvs=None, image=None):
        local = (corners - camera_position) @ rotation
        depth = -local[:, 2]
        if depth.min() < CAMERA_ZNEAR:
            return
        x = width / 2 + focal * local[:, 0] / depth
        y = height / 2 - focal * local[:, 1] / depth
        area = (x[1] - x[0]) * (y[2] - y[0]) - (x[2] - x[0]) * (y[1] - y[0])
        if area >= 0:  # facing away (rows run downward, so the front is clockwise here)
            return
        left, right = max(int(x.min()), 0), min(int(x.max()) + 2, width)
        top, bottom = max(int(y.min()), 0), min(int(y.max()) + 2, height)
        if left >= right or top >= bottom:
            return
        px, py = np.meshgrid(np.arange(left, right) + 0.5, np.arange(top, bottom) + 0.5)
        w0 = ((x[1] - px) * (y[2] - py) - (x[2] - px) * (y[1] - py)) / area
        w1 = ((x[2] - px) * (y[0] - py) - (x[0] - px) * (y[2] - py)) / area
        w2 = 1.0 - w0 - w1
        inside = (w0 >= 0) & (w1 >= 0) & (w2 >= 0)
        weights = np.stack([w0, w1, w2], axis=-1) / depth
        inverse_depth = weights.sum(axis=-1)
        pixel_depth = 1.0 / np.where(inside, inverse_depth, 1.0)
        window = (slice(top, bottom), slice(left, right))
        visible = inside & (pixel_depth < depth_buffer[window])
        if not visible.any():
            return
        weights = weights[visible] * pixel_depth[visible][:, None]
        shaded = weights @ colours
        if image is not None:
            shaded = shaded * sample_bilinear(image, weights @ uvs)[:, None]
        picture[window][visible] = shaded
        depth_buffer[window][visible] = pixel_depth[visible]

    for _, primitive in glb.primitives():
        attributes = primitive["attributes"]
        positions = glb.accessor(attributes["POSITION"]).astype(np.float64)
        colours = linear_to_srgb(glb.accessor(attributes["COLOR_0"]))
        triangles = glb.accessor(primitive["indices"]).reshape(-1, 3)
        pbr = glb.gltf["materials"][primitive["material"]]["pbrMetallicRoughness"]
        uvs, image = None, None
        if "baseColorTexture" in pbr:
            uvs = glb.accessor(attributes["TEXCOORD_0"])
            image = images[glb.gltf["textures"][pbr["baseColorTexture"]["index"]]["source"]] / 255.0
        for triangle in triangles:
            draw(positions[triangle], colours[triangle], None if uvs is None else uvs[triangle], image)

    if with_umbrella:
        for corners, colours in umbrella_triangles(glb.node("umbrella")):
            draw(corners, colours)

    def shrink(image):
        blocks = image.reshape(SCREEN_HEIGHT, supersample, SCREEN_WIDTH, supersample, -1)
        return blocks.mean(axis=(1, 3))

    return shrink(picture), shrink(np.isfinite(depth_buffer).astype(np.float64))[:, :, 0]


def sample_bilinear(image, uvs):
    height, width = image.shape
    x = uvs[:, 0] * width - 0.5
    y = uvs[:, 1] * height - 0.5
    x0, y0 = np.floor(x).astype(int), np.floor(y).astype(int)
    fx, fy = x - x0, y - y0
    top = image[y0 % height, x0 % width] * (1 - fx) + image[y0 % height, (x0 + 1) % width] * fx
    bottom = image[(y0 + 1) % height, x0 % width] * (1 - fx) + image[(y0 + 1) % height, (x0 + 1) % width] * fx
    return top * (1 - fy) + bottom * fy


# ----------------------------------------------------------------------------


def build_parts():
    rng = np.random.default_rng(RANDOM_SEED)
    sheet = make_sheet(rng)
    boards, board_gaps = make_floorboards(rng)
    return [
        make_back_wall(rng),
        make_right_wall(rng),
        make_left_panel(rng),
        make_seams(rng),
        make_light_gap(),
        board_gaps,
        boards,
        sheet,
        make_tape(sheet, rng),
        make_plinth(rng),
        make_umbrella_stand_in(),
    ]


def main():
    parts = build_parts()
    textures = make_textures(np.random.default_rng(RANDOM_SEED))
    lights = bake_light(parts)
    paint_parts(parts, lights, textures)
    exported = [part for part in parts if part.exported]
    write_glb(GLB_PATH, exported, textures)

    triangle_count, umbrella_rows = check_contract(GLB_PATH)
    print(f"{GLB_PATH.name}: {triangle_count} triangles, {GLB_PATH.stat().st_size} bytes")
    print(f"umbrella on rows {umbrella_rows[0]:.0f} to {umbrella_rows[1]:.0f}")
    for part, light in zip(parts, lights):
        low, middle, high = np.percentile(light, [5, 50, 95])
        print(f"  {part.name:18} {len(part.triangles):4} triangles {len(part.positions):4} vertices"
              f"   light {low:.2f} {middle:.2f} {high:.2f}")

    picture, covered = render(GLB_PATH)
    require(covered.min() == 1.0, "every pixel of the screen is covered")
    PREVIEW_PATH.write_bytes(encode_png(np.round(picture * 255).astype(np.uint8)))
    print(f"{PREVIEW_PATH.name}: written")


if __name__ == "__main__":
    main()
