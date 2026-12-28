// A scene for the title screen: a room, made elsewhere as a .glb, turned
// into a file by scripts/title/glb2scene.py and loaded by scene_file.c (the rules are
// art/scenes/REQUIREMENTS.md). Its
// triangles are already in world space, coloured with their shading baked
// in; a few carry a grey texture, multiplied by those colours. The scene
// brings its camera, and the point the camera drifts round.
#ifndef SCENE_H
#define SCENE_H

#include <math.h>
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>

typedef struct {
    int width, height;
    const uint8_t *texels;      // grey, 0 to 255, row by row (I8)
    bool repeat_s, repeat_t;
    bool mirror_s, mirror_t;
    bool nearest;               // nearest texel, not the N64's bilinear
    bool colour;                // texels in colour, 16 bits each (RGBA16), not grey
    bool cutout;                // in colour, some texels not there (alpha 0): drawn
                                // with the alpha compared, so they show what's behind
    const uint16_t *palette;    // or, texels as indices into these colours (RGBA16),
    int palette_colours;        // this many (16 for 4-bit indices, up to 256 for 8),
    int index_bits;             // 4 bits each (two to a byte, the first high) or 8
    int soft_alpha;             // or glass's, with its alpha kept: 0, or its alpha's bits,
                                // 8 (colour: RGBA32; grey: IA16) or 4 (grey: IA8)
} scene_texture_t;

typedef struct {
    const float *positions;     // x, y, z for each vertex, in metres
    const uint8_t *colours;     // r, g, b, a for each vertex (sRGB)
    const float *texcoords;     // s, t for each vertex, or NULL
    const uint16_t *indices;    // three for each triangle
    int vertex_count;
    int index_count;
    int texture;                // in the scene's textures, or -1 for none
    int mover;                  // 0, still; or 1 + which of the scene's movers it's on,
                                // its positions then in that mover's frame
    bool glass;                 // see-through: its colours' alpha says how much of it shows;
                                // drawn after the rest, blended, without writing depth
    bool background;            // behind everything else: drawn first, in order, without
                                // the depth buffer (most of a pixel's and a row's cost)
    bool two_colour;            // its texture blends from shade_colour (dark texels) to
    uint8_t shade_colour[3];    // the vertex colours (light), not from black (sRGB)
    const float *normals;       // lit (TITLE.md, "Step 1: the umbrella"): x, y, z for each
                                // vertex, in its frame, and lit by the scene's light as
                                // it's drawn, not baked; or NULL
} scene_mesh_t;

// What a thing that moves does: one behavior (TITLE.md, "Step 5", the
// behaviors split), its kind and its own numbers. Each is a function of
// the clock (render.c, behavior_move).
typedef enum {
    SCENE_SWING = 1,            // rocks about its own X axis, `degrees` each way,
                                // once in `seconds`
    SCENE_ROCK = 2,             // the same, and rolls along its own Z axis as it turns,
                                // as a curve of `radius` meters rolls on the floor
    SCENE_SLIDE = 3,            // slides along its own X axis, `meters` in `seconds`, then
                                // starts again from where it began (steps moving on by one
                                // step, which looks the same as standing still, but moving)
    SCENE_SPIN = 4,             // turns round its own Z axis once in `seconds`
    SCENE_WAVE = 5,             // a wave through its cloth: each vertex pushed along Z by
                                // `meters` x how far it hangs below the X axis (to `depth`,
                                // the lowest, it grows from 0 to all of it) x a sine
                                // travelling along X, `length` long, once every `seconds`;
                                // its folds catch the light: each vertex's colour times
                                // 1 + `shade` x how far it hangs x the wave's slope
    SCENE_LOOK = 6,             // looks around, as eyes do: every `seconds`, somewhere new,
                                // up to `across` degrees each way about its own Y axis and
                                // `up` about its X; gets there quickly (two thirds of the
                                // way in `ease` seconds) and holds. Looks with the same
                                // `seed` look the same way at the same moments (eyes, and
                                // the head they're in)
} scene_behavior_kind_t;

typedef struct {
    scene_behavior_kind_t kind;
    union {
        struct { float degrees, seconds, phase; } swing;        // phase: where in its
        struct { float degrees, seconds, phase, radius; } rock; // cycle it starts, 0 to 1
        struct { float meters, seconds, phase; } slide;         // (so two alike can be
        struct { float seconds; } spin;                         // out of step)
        struct { float meters, seconds, length, depth, shade; } wave;
        struct { float across, up, seconds, ease, seed; } look;
    };
} scene_behavior_t;

// A thing that moves: its frame in the world, and what it does, innermost
// first (the first moves it in its own frame, the next moves that; a wave,
// which moves its cloth's vertices, comes first, if at all). It can sit
// inside another mover, as in the glb, and then moves with that one too
// (TITLE.md, "Step 5", the tree): the mask's gleam turns with the mask.
#define SCENE_MAX_BEHAVIORS 4
typedef struct {
    float matrix[16];           // its frame in the world (column-major)
    int parent;                 // the mover it sits inside, earlier in the list; -1: none
    float local[16];            // its frame in that one's (column-major), if it has one
    int behavior_count;
    scene_behavior_t behaviors[SCENE_MAX_BEHAVIORS];
} scene_mover_t;

// Its wave, or NULL.
static inline const scene_behavior_t *scene_mover_wave(const scene_mover_t *mover)
{
    return mover->behavior_count > 0 && mover->behaviors[0].kind == SCENE_WAVE ? &mover->behaviors[0] : NULL;
}

// Whether a scene wants to be live at its start and its end (docs/TITLE.md,
// "Step 4c"; its shot.json): live, it must be moving as it dissolves in, or
// out; either, no opinion; still, it would rather be the still. Not live, it
// eases into, or out of, motion.
typedef enum { SCENE_LIVE, SCENE_EITHER, SCENE_STILL } scene_edge_t;

typedef struct {
    const scene_mesh_t *meshes;
    int mesh_count;
    const scene_texture_t *textures;
    int texture_count;

    // The camera: its lens, and the world as it sees it (column-major, for
    // glLoadMatrixf).
    float yfov_degrees;
    float aspect;
    float znear, zfar;
    float view[16];

    // The point the camera drifts round, in metres: the scene's focus
    // (art/scenes/REQUIREMENTS.md), or the world's origin.
    float focus[3];

    const scene_mover_t *movers;
    int mover_count;

    // Fog, when fog_far is more than 0: from fog_near to fog_far metres
    // from the camera, what's drawn fades to fog_colour (sRGB).
    float fog_near, fog_far;
    uint8_t fog_colour[3];
    // Behind everything (sRGB), when the scene says; otherwise render.h's.
    bool has_background;
    uint8_t background[3];
    // The light on its lit meshes (TITLE.md, "Step 1: the umbrella"): towards
    // it, in its world (+Y up); a lit colour is its own times light_ambient,
    // plus light_colour as much as it faces the light (sRGB).
    bool has_light;
    float light_direction[3];
    uint8_t light_colour[3];
    uint8_t light_ambient[3];

    // How it can start and end.
    scene_edge_t start, end;
} scene_t;

#endif
