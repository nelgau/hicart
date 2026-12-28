// What the title asks of what draws its 3D: Tiny3D (render.c, called
// render_t3d.c until 2026-12-26: it once had libdragon's GL beside it,
// render_gl.c, to compare on the cart; NOTES, "GL removed").
#ifndef RENDER_H
#define RENDER_H

#include <stdbool.h>
#include <stdint.h>

#include "title/scene.h"


// Behind everything, if the scene ever leaves a gap: the gallery's light
// gray, from the 2013-05-16 Vine's walls.
#ifdef BACKGROUND_MAGENTA   // to find cracks: anything magenta is the background, showing through
static const float TITLE_RENDER_BACKGROUND[4] = { 1.0f, 0.0f, 1.0f, 1.0f };
#else
static const float TITLE_RENDER_BACKGROUND[4] = { 0.86f, 0.86f, 0.85f, 1.0f };
#endif

// The renderer's two jobs, apart (TITLE.md, "Step 4"). title_render_open and
// title_render_close, once, for the title's whole life: Tiny3D, and what doesn't
// depend on a scene. title_render_load and title_render_unload, for each scene: its
// draw lists. A scene comes and goes through the renderer; the renderer
// stays.
//
// A loaded scene is held by its handle, everything the renderer keeps for
// it inside, so more than one can be loaded at once (TITLE.md, "Step 4b":
// the old scene drawn live while the next is made ready).
typedef struct title_render_scene title_render_scene_t;

void title_render_open(void);
title_render_scene_t *title_render_load(const scene_t *scene);

// Or loaded over frames, while another scene plays (TITLE.md, "Step 4b"):
// begun, then moved along a little each frame, by title_render_load_poll, which
// spends about `budget_us` of the CPU's time (0: as long as it takes; it
// stops between meshes, so a mesh can overrun it) and says when the scene
// is ready to draw.
title_render_scene_t *title_render_load_begin(const scene_t *scene);
bool title_render_load_poll(title_render_scene_t *rs, uint32_t budget_us);

// Draws it into the attached framebuffer, as it is at `now_ms`: the camera
// turned about the scene's focus by `sway` degrees (side to side) and
// `bob` (up and down).
void title_render_frame(title_render_scene_t *rs, float sway, float bob, uint32_t now_ms);

void title_render_unload(title_render_scene_t *rs);
void title_render_close(void);

// The dissolve between scenes (TITLE.md, "Step 4b"), the renderer's: the
// still is the next scene's first frame (as title_render_frame would draw it,
// without what the title draws over it), drawn into it over `parts` calls,
// part 0 first, each a run of the frame's pieces (title_render_still_part), while
// the old scene plays; then blended in over the old scene's frames,
// `amount` of it (0: none; 1: all still), after title_render_frame, into the
// attached framebuffer (title_render_still_over).
void title_render_still_part(title_render_scene_t *rs, float sway, float bob, uint32_t now_ms, int part, int parts);
void title_render_still_over(float amount);
// The still alone, exactly as it is, over the attached framebuffer: for
// checking it (title.c, SHOW_STILL).
void title_render_still_show(void);

// The name of the renderer, for the log.
extern const char *const TITLE_RENDER_NAME;

#endif
