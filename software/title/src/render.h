// What the title asks of what draws its 3D: Tiny3D (render_t3d.c). (It
// once had libdragon's GL beside it, render_gl.c, to compare on the cart;
// NOTES, "GL removed".)
#ifndef RENDER_H
#define RENDER_H

#include <stdbool.h>
#include <stdint.h>

#include "scene.h"


// Behind everything, if the scene ever leaves a gap: the gallery's light
// grey, from the 2013-05-16 Vine's walls.
#ifdef BACKGROUND_MAGENTA   // to find cracks: anything magenta is the background, showing through
static const float RENDER_BACKGROUND[4] = { 1.0f, 0.0f, 1.0f, 1.0f };
#else
static const float RENDER_BACKGROUND[4] = { 0.86f, 0.86f, 0.85f, 1.0f };
#endif

// The light on the umbrella (the room's light is baked into the room): from
// above, a little in front and to the right, in the scene's world (+Y up,
// +Z towards the camera). Gentle, as the gallery's light was: a panel
// facing the camera keeps its full colour (GL's own ambient 0.2, plus 0.6,
// plus 0.37 of the light, which meets it at 0.55), and one facing away
// keeps 80% of it.
static const float LIGHT_DIRECTION[4] = { 0.4f, 1.0f, 0.7f, 0.0f };
static const float LIGHT_AMBIENT[4] = { 0.6f, 0.6f, 0.6f, 1.0f };
static const float LIGHT_DIFFUSE[4] = { 0.37f, 0.37f, 0.37f, 1.0f };

// The tiny test's corner.
#define RENDER_TINY_WIDTH 32
#define RENDER_TINY_HEIGHT 24

// What render_frame draws: all of it, or (for the experiments, bench.c)
// some of it. The screen is always cleared.
#define RENDER_ROOM 1
#define RENDER_UMBRELLA 2
#define RENDER_DEPTH 4      // the depth buffer: off, things overlap wrongly
#define RENDER_ALL (RENDER_ROOM | RENDER_UMBRELLA | RENDER_DEPTH)

// And for measuring what triangles cost, the room drawn differently, where
// the renderer can (RENDER_CAN):
#define RENDER_PLAIN 8      // without its textures
#define RENDER_SPLIT 16     // each triangle cut into four: the same pixels
#define RENDER_RELOAD 32    // its textures loaded again for every batch
#define RENDER_LERP 64      // its textures blending two colours, not multiplying
                            // one (shade to the environment colour; for timing)
#define RENDER_DISSOLVE 128 // a full-screen picture blended over it all, as a
                            // crossfade's snapshot would be (for timing)
extern const int RENDER_CAN;

// Makes the scene and the umbrella ready, once.
void render_open(const scene_t *scene);

// Draws them into the attached framebuffer: the camera turned about the
// umbrella's centre by `sway` degrees (side to side) and `bob` (up and
// down), the umbrella turned by `spin` degrees about its own axis. `tiny`
// draws into a 32-by-24 corner instead (a test: the same vertices, almost
// no pixels). `parts` says what to draw (RENDER_ALL, normally).
void render_frame(float sway, float bob, float spin, bool tiny, int parts, uint32_t now_ms);

void render_close(void);

// The name of the renderer, for the log.
extern const char *const RENDER_NAME;

#endif
