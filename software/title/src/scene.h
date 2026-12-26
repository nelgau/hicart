// A scene for the title screen: a room, made elsewhere as a .glb, turned
// into a file by scripts/glb2scene.py and loaded by scene_file.c (the rules are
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

// Something that moves: it rocks about its own X axis, a swing of so many
// degrees each way, once in so many seconds; a rocker also rolls along its
// own Z axis as it turns, as a curve of that radius rolls on the floor. Or
// it slides along its own X axis, so many metres in so many seconds, then
// starts again from where it began (steps moving on by one step, which
// looks the same as standing still, but moving).
typedef struct {
    float matrix[16];           // its frame in the world (column-major)
    float swing_degrees;
    float swing_seconds;
    float roll_radius;          // metres, or 0
    float slide_metres;         // or 0
    float slide_seconds;
    float swing_phase;          // where in its cycle each starts, 0 to 1 (so
    float slide_phase;          // two alike can be out of step)
    // A wave through its cloth (or 0): each vertex, in the mover's frame,
    // pushed along Z by wave_metres x how far it hangs below the X axis
    // (to wave_depth, the lowest, it grows from 0 to all of it) x a sine
    // travelling along X, wave_length long, once every wave_seconds.
    float wave_metres;
    float wave_seconds;
    float wave_length;
    float wave_depth;           // metres: the cloth's lowest point below its X axis
    float wave_shade;           // its folds catch the light: each vertex's colour
                                // times 1 + wave_shade x how far it hangs (0 to 1)
                                // x the wave's slope (the sine's cosine)
    // It spins (or 0): once round its own Z axis in this many seconds.
    float spin_seconds;
} scene_mover_t;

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

// Where a mover is at a moment (milliseconds, whole, so it stays exact
// however long the title runs): turned by `degrees` about its X axis,
// rolled `roll` metres along its Z axis, so a rocker's curve rolls on the
// floor without slipping, slid `slide` metres along its X axis, and spun
// `spin` degrees round its Z axis.
static inline void scene_mover_pose(const scene_mover_t *mover, uint32_t now_ms, float *degrees, float *roll,
                                    float *slide, float *spin)
{
    // A phase starts the cycle that far through: in whole milliseconds too.
    uint32_t period = (uint32_t)(mover->swing_seconds * 1000.0f);
    uint32_t ahead = (uint32_t)(mover->swing_phase * (float)period);
    float phase = period ? (float)((now_ms + ahead) % period) / (float)period : 0.0f;
    *degrees = mover->swing_degrees * sinf(2.0f * (float)M_PI * phase);
    *roll = mover->roll_radius * *degrees * (float)M_PI / 180.0f;
    uint32_t slide_period = (uint32_t)(mover->slide_seconds * 1000.0f);
    uint32_t slide_ahead = (uint32_t)(mover->slide_phase * (float)slide_period);
    float slide_phase = slide_period ? (float)((now_ms + slide_ahead) % slide_period) / (float)slide_period : 0.0f;
    *slide = mover->slide_metres * slide_phase;
    uint32_t spin_period = (uint32_t)(mover->spin_seconds * 1000.0f);
    *spin = spin_period ? 360.0f * (float)(now_ms % spin_period) / (float)spin_period : 0.0f;
}

#endif
