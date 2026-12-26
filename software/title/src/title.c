#include <math.h>

#include <libdragon.h>

#include "lettering.h"
#include "perf.h"
#include "render.h"
#include "scene.h"
#include "scene_file.h"
#include "title.h"

// The title screen: a scene, and over it the title and PRESS START,
// blinking. The title keeps its place whatever the scene, so scenes are
// composed around it: Crown, centred at the top (NOTES, "the title's
// layout: Crown"; the lettering, scripts/lettering.py).

// The scenes, from art/scenes/, as files in the ROM's filesystem (TITLE.md,
// "Step 2: a scene is a file"), as many as the build carries ("Step 3"):
// the first is shown, and C-right steps to the next, closing the one before
// all the way, so only one is in memory at a time.
static int scene_count;
static int shown;                       // which of them
static const scene_t *scene;

// The title gives back everything it takes (TITLE.md, rule 4). Each time
// round the list, the heap should be as it was the round before (nothing
// creeping; the first time round lays the scenes out in a fresh heap, so
// it's the second that's compared), and once the title is closed, as it
// was before it opened.
static heap_stats_t heap_before_open;
static heap_stats_t heap_last_round;
static int rounds;

// For an emulator, with no hand on C-right: a step every so many
// milliseconds (make CFLAGS_EXTRA=-DSCENE_STEP_MS=4000); and after the
// second round, the title closed and opened again, to check it gave back
// everything.
#ifdef SCENE_STEP_MS
static uint32_t stepped_at;
static bool reopened;
#endif

static bool heap_same(const heap_stats_t *a, const heap_stats_t *b)
{
    return a->used == b->used && a->free == b->free && a->fragmented == b->fragmented;
}

static void show(int which)
{
    shown = which;
    // How long a scene takes to arrive, read and then built, on the cart
    // (TITLE.md, "Step 4": the dissolve's still covers it, so it decides
    // whether building ever needs to happen in the background).
    uint32_t start = get_ticks_us();
    scene = scene_open(scene_list_path(shown));
    uint32_t read = get_ticks_us();
    render_load(scene);
    uint32_t built = get_ticks_us();
    heap_stats_t heap;
    sys_get_heap_stats(&heap);
    debugf("scene %d of %d: %s (heap used %d, fragmented %d)\n", shown + 1, scene_count, scene_list_path(shown),
           heap.used, heap.fragmented);
    debugf("  read in %lu ms, built in %lu ms\n", (unsigned long)(read - start) / 1000,
           (unsigned long)(built - read) / 1000);
}

static void hide(void)
{
    render_unload();
    scene_close(scene);
    scene = NULL;
}

static void step(void)
{
    hide();
    show((shown + 1) % scene_count);
    if (shown != 0)
        return;
    heap_stats_t now;
    sys_get_heap_stats(&now);
    rounds++;
    if (rounds == 1)
        debugf("round 1 of %d scenes: the heap used %d, free %d, fragmented %d\n", scene_count, now.used,
               now.free, now.fragmented);
    else
        debugf("round %d of %d scenes: the heap %s the round before (used %d, free %d, fragmented %d)\n",
               rounds, scene_count, heap_same(&now, &heap_last_round) ? "the same as" : "DIFFERENT from",
               now.used, now.free, now.fragmented);
    heap_last_round = now;
#ifdef SCENE_STEP_MS
    if (rounds == 2 && !reopened) {
        reopened = true;
        title_close();
        heap_stats_t closed;
        sys_get_heap_stats(&closed);
        debugf("the title closed: the heap %s before it opened (used %d, free %d, fragmented %d)\n",
               heap_same(&closed, &heap_before_open) ? "the same as" : "DIFFERENT from", closed.used,
               closed.free, closed.fragmented);
        title_open();
    }
#endif
}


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

    sys_get_heap_stats(&heap_before_open);
    render_open();
    scene_count = scene_list_open();
    show(0);
    rounds = 0;
    debugf("drawn with %s\n", RENDER_NAME);
#ifdef SCENE_STEP_MS
    stepped_at = get_ticks_ms();
#endif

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
    if (pressed.c_right)
        step();
#ifdef SCENE_STEP_MS
    if (get_ticks_ms() - stepped_at >= SCENE_STEP_MS) {
        stepped_at = get_ticks_ms();
        step();
    }
#endif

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
    hide();
    scene_list_close();
    render_close();
}
