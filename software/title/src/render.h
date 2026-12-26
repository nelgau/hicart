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

// The tiny test's corner.
#define RENDER_TINY_WIDTH 32
#define RENDER_TINY_HEIGHT 24

// What render_frame draws: all of it, or (for the experiments, bench.c)
// some of it. The screen is always cleared.
#define RENDER_ROOM 1
#define RENDER_DEPTH 4      // the depth buffer: off, things overlap wrongly
#define RENDER_ALL (RENDER_ROOM | RENDER_DEPTH)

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

// The renderer's two jobs, apart (TITLE.md, "Step 4"). render_open and
// render_close, once, for the title's whole life: Tiny3D, and what doesn't
// depend on a scene. render_load and render_unload, for each scene: its
// draw lists. A scene comes and goes through the renderer; the renderer
// stays.
void render_open(void);
void render_load(const scene_t *scene);

// Draws it into the attached framebuffer, as it is at `now_ms`: the camera
// turned about the scene's focus by `sway` degrees (side to side) and
// `bob` (up and down). `tiny` draws into a 32-by-24 corner instead (a
// test: the same vertices, almost no pixels). `parts` says what to draw
// (RENDER_ALL, normally).
void render_frame(float sway, float bob, bool tiny, int parts, uint32_t now_ms);

void render_unload(void);
void render_close(void);

// The dissolve between scenes (TITLE.md, "Step 4"), the renderer's: the
// still is the loaded scene's frame, drawn once more (as render_frame would
// draw it, without what the title draws over it); kept while the next
// scene arrives, shown alone (render_still_only); then blended over the
// new scene's frames, `amount` of it (1: all still; 0: none), after
// render_frame. Each into the attached framebuffer.
void render_take_still(float sway, float bob, uint32_t now_ms);
void render_still_only(void);
void render_still_over(float amount);

// The name of the renderer, for the log.
extern const char *const RENDER_NAME;

#endif
