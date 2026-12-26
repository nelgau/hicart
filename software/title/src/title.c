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
// the first is shown; every SCENE_SHOW_MS, or at C-right, the next comes in
// through a dissolve ("Step 4"). The next is read and built while the old
// one goes on ("Step 4b"); then the renderer takes a still of the old one,
// the old one goes, and the still blends away over the next.
static int scene_count;
static int shown;                       // which of them
static const scene_t *scene;            // opened
static render_scene_t *rendered;        // and loaded into the renderer (NULL: not)

// The next scene, while it arrives: read (loading), then built a little
// each frame, BUILD_US of the CPU's time, after the frame is handed over
// (it waits most of every frame for the screen: 28 ms or more).
#define BUILD_US 8000
static int next_shown;
static const scene_t *next_scene;
static render_scene_t *next_rendered;
static bool next_ready;
static uint32_t next_read, next_built;  // in us, for the log

// The time constants, to be tuned by watching (Nelson: 15 seconds a scene,
// "20 tops"). A build for an emulator can shorten a scene's time
// (make CFLAGS_EXTRA=-DSCENE_STEP_MS=3000), and then also checks, after
// the second round, that closing the title gives back everything.
#ifdef SCENE_STEP_MS
#define SCENE_SHOW_MS SCENE_STEP_MS
#else
#define SCENE_SHOW_MS 15000
#endif
#define DISSOLVE_MS 1500

// Where the change of scene is: showing one; loading the next while it
// shows; or dissolving its still away over the next.
typedef enum { SHOWING, LOADING, DISSOLVING } change_t;
static change_t change;
static uint32_t change_since;           // by the console's clock, in ms
static scene_load_t *loading;
static uint32_t load_started;           // in us, for the log

// The title gives back everything it takes (TITLE.md, rule 4). Each time
// round the list, the heap should hold as much as it did the round before,
// used and free (nothing creeping); and once the title is closed, be as it
// was before it opened, to the byte. Where the free memory lies, in how
// many pieces, isn't compared round to round: the next scene is built
// while the old one is still there (TITLE.md, "Step 4b"), so they take
// turns in the heap and the gaps between them shift; it's logged, to
// watch.
static heap_stats_t heap_before_open;
static heap_stats_t heap_last_round;
static int rounds;

// For an emulator, with no hand on C-right: a step every so many
// milliseconds (make CFLAGS_EXTRA=-DSCENE_STEP_MS=4000); and after the
// second round, the title closed and opened again, to check it gave back
// everything.
#ifdef SCENE_STEP_MS
static bool reopened;
#endif

#ifdef SCENE_STEP_MS
static bool heap_same(const heap_stats_t *a, const heap_stats_t *b)
{
    return a->used == b->used && a->free == b->free && a->fragmented == b->fragmented;
}
#endif

#ifdef STRIP_TEST
// TITLE.md, "Step 4b", part 4, the first experiment (make CFLAGS_EXTRA=
// -DSTRIP_TEST): while each scene shows, a second copy of it is loaded (as
// the next scene will be), and each frame, before the frame itself, one
// strip of the copy's frame is drawn into the still: as many strips as the
// step says, none, then the whole frame in 1, 2, 4 and 8. Each step is
// STRIP_FRAMES frames, measured by the cart's counters and logged; then the
// next scene comes. With STRIP_SHOW=n too (and FREEZE_MS), it stays at n
// strips, and once they're all drawn the still is shown in place of the
// frame: in ares, the picture should be the frame's, to the pixel. With
// MESH_TEST too, the other way: the still drawn a run of its pieces a frame,
// the whole of it over as many frames as the step says (with a depth buffer
// of its own, so its depth lasts from frame to frame).
#ifdef STRIP_SHOW
static const int strip_steps[] = { STRIP_SHOW };
#else
static const int strip_steps[] = { 0, 1, 2, 4, 8 };
#endif
#define STRIP_STEPS ((int)(sizeof(strip_steps) / sizeof(strip_steps[0])))
#define STRIP_FRAMES 90
static render_scene_t *strip_scene;
static int strip_step, strip_frame;
static char strip_label[64];
#endif

static bool heap_holds_same(const heap_stats_t *a, const heap_stats_t *b)
{
    return a->used == b->used && a->free == b->free;
}

// The scene's arrival, logged: how long it took to read and to build, and
// the heap.
static void arrived(uint32_t start, uint32_t read, uint32_t built)
{
    heap_stats_t heap;
    sys_get_heap_stats(&heap);
    debugf("scene %d of %d: %s (heap used %d, fragmented %d)\n", shown + 1, scene_count, scene_list_path(shown),
           heap.used, heap.fragmented);
    debugf("  read in %lu ms, built in %lu ms\n", (unsigned long)(read - start) / 1000,
           (unsigned long)(built - read) / 1000);
}

// The first scene, waiting for it (before the first frame).
static void show(int which)
{
    shown = which;
    uint32_t start = get_ticks_us();
    scene = scene_open(scene_list_path(shown));
    uint32_t read = get_ticks_us();
    rendered = render_load(scene);
    arrived(start, read, get_ticks_us());
}

static void hide(void)
{
    // Closing while the next was arriving: let it finish, then close it.
    if (loading != NULL) {
        while ((next_scene = scene_load_poll(loading)) == NULL)
            ;
        loading = NULL;
    }
    if (next_scene != NULL && next_rendered == NULL)
        next_rendered = render_load_begin(next_scene);
    if (next_rendered != NULL) {
        render_load_poll(next_rendered, 0);
        render_unload(next_rendered);
        scene_close(next_scene);
    }
    next_rendered = NULL;
    next_scene = NULL;
    next_ready = false;
#ifdef STRIP_TEST
    if (strip_scene != NULL)
        render_unload(strip_scene);
    strip_scene = NULL;
#endif

    if (rendered != NULL)
        render_unload(rendered);
    rendered = NULL;
    if (scene != NULL)
        scene_close(scene);
    scene = NULL;
}

// Each time round the list, the heap as the round before; and in an
// emulator's build, once, closing the title and opening it again.
static void count_round(void)
{
    heap_stats_t now;
    sys_get_heap_stats(&now);
    rounds++;
    if (rounds == 1)
        debugf("round 1 of %d scenes: the heap used %d, free %d, fragmented %d\n", scene_count, now.used,
               now.free, now.fragmented);
    else
        debugf("round %d of %d scenes: the heap %s the round before (used %d, free %d; fragmented %d)\n",
               rounds, scene_count, heap_holds_same(&now, &heap_last_round) ? "holds as much as" : "DIFFERENT from",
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

// Time for the next scene: its read begun, this one going on.
static void begin_change(uint32_t clock_ms)
{
    next_shown = (shown + 1) % scene_count;
    load_started = get_ticks_us();
    loading = scene_load_begin(scene_list_path(next_shown));
    change = LOADING;
    change_since = clock_ms;
}

// At the start of each frame while the next arrives: its read moved along,
// and once in, its building begun (title_frame moves that along, after the
// frame); once built, a still of this one, this one gone, and the dissolve.
static void keep_loading(float sway, float bob, uint32_t now_ms, uint32_t clock_ms)
{
    if (loading != NULL) {
        next_scene = scene_load_poll(loading);
        if (next_scene == NULL)
            return;
        loading = NULL;
        next_read = get_ticks_us();
        next_rendered = render_load_begin(next_scene);
        return;
    }
    if (!next_ready)
        return;
    render_take_still(rendered, sway, bob, now_ms);
    render_unload(rendered);
    scene_close(scene);
    scene = next_scene;
    rendered = next_rendered;
    shown = next_shown;
    next_scene = NULL;
    next_rendered = NULL;
    next_ready = false;
    arrived(load_started, next_read, next_built);
    change = DISSOLVING;
    change_since = clock_ms;
    if (shown == 0)
        count_round();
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
// (make CFLAGS_EXTRA="-DTITLE_PARTS=1": RENDER_ROOM, no depth buffer).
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
    change = SHOWING;
    change_since = get_ticks_ms();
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

    // The change of scene, by the console's own clock (a frozen picture's
    // scenes still change).
    uint32_t clock_ms = get_ticks_ms();
#ifdef STRIP_TEST
    // The experiment's steps, while a scene shows; when they're done, the
    // next scene.
    if (change == SHOWING && strip_scene == NULL) {
        strip_scene = render_load(scene);
        strip_step = 0;
        strip_frame = 0;
        perf_restart();
    }
    bool change_now = pressed.c_right;
#else
    bool change_now = pressed.c_right || clock_ms - change_since >= SCENE_SHOW_MS;
#endif
    if (change == SHOWING && change_now)
        begin_change(clock_ms);
    else if (change == LOADING)
        keep_loading(sway, bob, now_ms, clock_ms);
    float still = 0.0f;
    if (change == DISSOLVING) {
#ifdef DISSOLVE_HOLD
        // For a picture of a dissolve partway (make CFLAGS_EXTRA=
        // -DDISSOLVE_HOLD=50): held there, that many percent of the still.
        still = DISSOLVE_HOLD / 100.0f;
#else
        still = 1.0f - (float)(clock_ms - change_since) / DISSOLVE_MS;
        if (still <= 0.0f) {
            still = 0.0f;
            change = SHOWING;
            change_since = clock_ms;
        }
#endif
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
#ifdef STRIP_TEST
    int strips = strip_scene != NULL ? strip_steps[strip_step] : 0;
#ifdef MESH_TEST
    if (strips > 0)
        render_still_part(strip_scene, sway, bob, now_ms, strip_frame % strips, strips);
#else
    if (strips > 0)
        render_still_strip(strip_scene, sway, bob, now_ms, strip_frame % strips, strips);
#endif
#endif
    rdpq_attach(disp, display_get_zbuf());

    render_frame(rendered, sway, bob, tiny, parts, now_ms);
    render_still_over(still);
#ifdef STRIP_SHOW
    if (strips > 0 && strip_frame >= strips)
        render_still_copy();
#endif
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

#ifdef STRIP_TEST
    if (strip_scene != NULL && ++strip_frame == STRIP_FRAMES) {
#ifndef STRIP_SHOW
#ifdef MESH_TEST
        snprintf(strip_label, sizeof strip_label, "%s, in %d frames", scene_list_path(shown), strip_steps[strip_step]);
#else
        snprintf(strip_label, sizeof strip_label, "%s, %d strips", scene_list_path(shown), strip_steps[strip_step]);
#endif
        perf_report_now(strip_label);
        strip_frame = 0;
        perf_restart();
        if (++strip_step == STRIP_STEPS) {
            render_unload(strip_scene);
            strip_scene = NULL;
            begin_change(clock_ms);
        }
#endif
    }
#endif

    // The next scene's building, a little, while this frame is drawn.
    if (change == LOADING && next_rendered != NULL && !next_ready) {
        next_ready = render_load_poll(next_rendered, BUILD_US);
        if (next_ready)
            next_built = get_ticks_us();
    }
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
