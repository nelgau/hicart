#include <math.h>

#include <libdragon.h>

#include "lettering.h"
#include "perf.h"
#include "render.h"
#include "scene.h"
#include "scene_check.h"
#include "scene_file.h"
#include "title.h"

// The title screen: a scene, and over it the title and PRESS START,
// blinking. The title keeps its place whatever the scene, so scenes are
// composed around it: Crown, centred at the top (NOTES, "the title's
// layout: Crown"; the lettering, scripts/lettering.py).

// The scene, from art/scenes/ (the build turns its .glb into C, and names
// it: make title SCENE=gallery/004 draws scene_gallery_004).
#ifndef TITLE_SCENE
#define TITLE_SCENE scene_gallery_006c
#endif
extern const scene_t TITLE_SCENE;

// And the same scene as a file in the ROM's filesystem (TITLE.md, "Step 2:
// a scene is a file"), named by the build. For now the title draws the one
// compiled in, unless the build says to load it from its file
// (make CFLAGS_EXTRA=-DSCENE_FROM_FILE); once they're proven the same, the
// file is the only way in.
#ifndef TITLE_SCENE_FILE
#define TITLE_SCENE_FILE "gallery-006c.scene"
#endif
static const scene_t *scene;


// The camera drifts, so the scene isn't still: it swings slowly from side
// to side round the scene's focus, and a little up and down, at different
// rates. Degrees, and seconds for a whole swing.
#define SWAY_DEGREES 2.5f
#define SWAY_MS 14000
#define BOB_DEGREES 0.8f
#define BOB_MS 9000

// For comparing two builds picture by picture: the build can stop the
// clock (make CFLAGS_EXTRA=-DFREEZE_MS=1234), so every frame is the same.

// How far through a cycle of `period` milliseconds the clock is, from 0 to
// 1. In whole milliseconds, so it stays exact however long the title runs.
static float phase(uint32_t now_ms, uint32_t period)
{
    return (float)(now_ms % period) / (float)period;
}

// PRESS START is shown for this many frames, then hidden as many.
#define BLINK_FRAMES 30

// A test: R draws the scene into a tiny corner of the screen, 32 by 24, and
// back. The vertex work is the same, but there are almost no pixels: if
// the frame rate barely changes, vertices are the limit, not pixels.
static bool tiny;

// What's drawn, and whether each frame is finished before the next
// (title_test).
// A build can start with part of it, to look at in an emulator
// (make CFLAGS_EXTRA="-DTITLE_PARTS=17": RENDER_ROOM | RENDER_SPLIT).
#ifndef TITLE_PARTS
#define TITLE_PARTS RENDER_ALL
#endif
static int parts = TITLE_PARTS;
static bool finish;

static surface_t title_surface, press_start_surface;
static int frame;

static surface_t lettering_surface(const lettering_t *lettering)
{
    return surface_make((void *)lettering->texels, FMT_RGBA16, lettering->width, lettering->height,
                        lettering->width * 2);
}

void title_open(void)
{
    title_surface = lettering_surface(&lettering_title);
    press_start_surface = lettering_surface(&lettering_press_start);

#ifdef SCENE_FILE_CHECK
    scene_file_check(&TITLE_SCENE, TITLE_SCENE_FILE);
#endif
#ifdef SCENE_FROM_FILE
    scene = scene_open(TITLE_SCENE_FILE);
    debugf("the scene from its file, %s\n", TITLE_SCENE_FILE);
#else
    scene = &TITLE_SCENE;
#endif
    render_open(scene);
    debugf("drawn with %s\n", RENDER_NAME);

    frame = 0;
}

static void draw_overlay(void)
{
    // Copied onto the frame as they are, their transparent texels left out.
    rdpq_set_mode_copy(true);
    rdpq_tex_blit(&title_surface, lettering_title.x, lettering_title.y, NULL);

#ifdef FREEZE_MS
    bool shown = true;
#else
    bool shown = (frame / BLINK_FRAMES) % 2 == 0;
#endif
    if (shown) {
        rdpq_tex_blit(&press_start_surface, lettering_press_start.x, lettering_press_start.y, NULL);
    }
}

#ifdef CRACK_HUNT
// Looking for cracks between triangles (make CFLAGS_EXTRA="-DCRACK_HUNT
// -DBACKGROUND_MAGENTA"): time steps a fixed 33 ms a frame, whatever the
// frame took, and every frame is searched for the background's magenta. A
// frame with any is logged, with its time, so FREEZE_MS can bring it back.
static int hunted, cracked;

static void hunt_cracks(surface_t *disp, uint32_t now_ms)
{
    rspq_wait();
    const uint16_t *pixels = disp->buffer;
    data_cache_hit_invalidate(disp->buffer, disp->stride * disp->height);
    const uint16_t magenta = color_to_packed16(RGBA32(0xff, 0x00, 0xff, 0xff));
    int count = 0, first_x = -1, first_y = -1;
    for (int y = 0; y < disp->height; y++) {
        const uint16_t *row = pixels + y * (disp->stride / 2);
        for (int x = 0; x < disp->width; x++) {
            if ((row[x] & 0xfffe) == (magenta & 0xfffe)) {
                if (count++ == 0) {
                    first_x = x;
                    first_y = y;
                }
            }
        }
    }
    hunted++;
    if (count > 0) {
        cracked++;
        debugf("crack: frame %d, %lu ms: %d pixels, the first at (%d, %d)\n", frame, (unsigned long)now_ms, count,
               first_x, first_y);
    }
    if (hunted % 300 == 0) {
        debugf("hunted %d frames, %d with cracks\n", hunted, cracked);
    }
}
#endif

void title_frame(void)
{
    frame++;

    joypad_buttons_t pressed = joypad_get_buttons_pressed(JOYPAD_PORT_1);
    if (pressed.r) {
        tiny = !tiny;
        debugf("drawing %s\n", tiny ? "tiny (32 by 24)" : "full size");
    }

    perf_wait_begin();
    surface_t *disp = display_get();
    perf_wait_end();
    if (finish) {
        perf_draw_begin();
    }
#ifdef RDP_LOG_FRAME
    // One frame's RDP commands, in the log (make CFLAGS_EXTRA="-DRDP_LOG_FRAME=300"),
    // every triangle. A big frame's log is slower than rspq's wait allows,
    // and crashes: then log one mesh's (render_t3d.c, RDP_LOG_MESH).
    if (frame == RDP_LOG_FRAME) {
        extern int __rdpq_debug_log_flags;
        __rdpq_debug_log_flags = 1;     // RDPQ_LOG_FLAG_SHOWTRIS: every triangle, not a count
        rdpq_debug_log(true);
    }
#endif
    rdpq_attach(disp, display_get_zbuf());

    // The drift, and where everything that moves is, by the clock.
#ifdef FREEZE_MS
    uint32_t now_ms = FREEZE_MS;
#elif defined(CRACK_HUNT)
    uint32_t now_ms = (uint32_t)frame * 33;
#else
    uint32_t now_ms = get_ticks_ms();
#endif
    float sway = SWAY_DEGREES * sinf(2.0f * (float)M_PI * phase(now_ms, SWAY_MS));
    float bob = BOB_DEGREES * sinf(2.0f * (float)M_PI * phase(now_ms, BOB_MS));
    render_frame(sway, bob, tiny, parts, now_ms);
#ifdef CRACK_HUNT
    hunt_cracks(disp, now_ms);
#endif

    draw_overlay();

    rdpq_detach_show();
    if (finish) {
        rspq_wait();
        perf_draw_end();
    }
#ifdef RDP_LOG_FRAME
    if (frame == RDP_LOG_FRAME) {
        rspq_wait();
        rdpq_debug_log(false);
        debugf("end of the RDP log\n");
    }
#endif
}

void title_test(int test_parts, bool test_tiny, bool test_finish)
{
    parts = test_parts;
    tiny = test_tiny;
    finish = test_finish;
}

void title_close(void)
{
    render_close();
}
