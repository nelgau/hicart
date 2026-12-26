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

// And for measuring, where the renderer can (RENDER_CAN). (Once more of
// them, each drawing its own copy of the scene; gone, TITLE.md, "Step 4b".)
#define RENDER_DISSOLVE 128 // the still blended half over it all, as in a
                            // dissolve (for timing)
extern const int RENDER_CAN;

// The renderer's two jobs, apart (TITLE.md, "Step 4"). render_open and
// render_close, once, for the title's whole life: Tiny3D, and what doesn't
// depend on a scene. render_load and render_unload, for each scene: its
// draw lists. A scene comes and goes through the renderer; the renderer
// stays.
//
// A loaded scene is held by its handle, everything the renderer keeps for
// it inside, so more than one can be loaded at once (TITLE.md, "Step 4b":
// the old scene drawn live while the next is made ready).
typedef struct render_scene render_scene_t;

void render_open(void);
render_scene_t *render_load(const scene_t *scene);

// Or loaded over frames, while another scene plays (TITLE.md, "Step 4b"):
// begun, then moved along a little each frame, by render_load_poll, which
// spends about `budget_us` of the CPU's time (0: as long as it takes; it
// stops between meshes, so a mesh can overrun it) and says when the scene
// is ready to draw.
render_scene_t *render_load_begin(const scene_t *scene);
bool render_load_poll(render_scene_t *rs, uint32_t budget_us);

// Draws it into the attached framebuffer, as it is at `now_ms`: the camera
// turned about the scene's focus by `sway` degrees (side to side) and
// `bob` (up and down). `tiny` draws into a 32-by-24 corner instead (a
// test: the same vertices, almost no pixels). `parts` says what to draw
// (RENDER_ALL, normally).
void render_frame(render_scene_t *rs, float sway, float bob, bool tiny, int parts, uint32_t now_ms);

void render_unload(render_scene_t *rs);
void render_close(void);

// The dissolve between scenes (TITLE.md, "Step 4"), the renderer's: the
// still is a loaded scene's frame, drawn once more (as render_frame would
// draw it, without what the title draws over it); then blended over the
// next scene's frames, `amount` of it (1: all still; 0: none), after
// render_frame, into the attached framebuffer.
void render_take_still(render_scene_t *rs, float sway, float bob, uint32_t now_ms);
void render_still_over(float amount);

#ifdef STRIP_TEST
// The still drawn a strip at a time (TITLE.md, "Step 4b", part 4), and the
// still shown as it is: for the experiment (title.c, STRIP_TEST).
void render_still_strip(render_scene_t *rs, float sway, float bob, uint32_t now_ms, int strip, int strips);
// Or a run of its pieces at a time, over `parts` calls, with a depth buffer
// of its own (-DMESH_TEST too).
void render_still_part(render_scene_t *rs, float sway, float bob, uint32_t now_ms, int part, int parts);
void render_still_copy(void);
#endif

// The name of the renderer, for the log.
extern const char *const RENDER_NAME;

#endif
