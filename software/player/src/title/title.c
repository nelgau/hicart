#include <math.h>

#include <libdragon.h>

#include "title/lettering.h"
#include "title/perf.h"
#include "title/render.h"
#include "title/scene.h"
#include "title/scene_file.h"
#include "title/scene_order.h"
#include "title/title.h"
#include "core/resolution.h"

// The title screen: a scene, and over it the title and PRESS START,
// blinking. The title keeps its place whatever the scene, so scenes are
// composed around it: Crown, centered at the top (NOTES, "the title's
// layout: Crown"; the lettering, scripts/title/lettering.py).

// The scenes, from art/scenes/, as files in the ROM's filesystem (TITLE.md,
// "Step 2: a scene is a file"), as many as the build carries ("Step 3"):
// shown in an order found for them ("Step 4c", below); every SCENE_SHOW_MS,
// or at C-right, the next comes in through a dissolve ("Step 4"). The old scene goes on throughout
// ("Step 4b"): the next is read and built, its first frame is drawn into
// the still a little each frame, the still blends in over the old scene,
// and then the old one goes and the next comes to life, from the very
// frame the still shows.
static int scene_count;
static int shown;                       // which of them, in the list

// The order they're shown in (TITLE.md, "Step 4c"): found at open from each
// scene's start and end, so every change works; and where in it the title
// is. One round is the order once through.
//
// The place is kept from one visit to the next (Nelson, 2026-12-28: coming
// back from the Vines, it showed the mask every time): the title opens
// where it is, and closing moves it on one, so while it's closed it's where
// the next visit starts, and each return goes on round the order. From
// power-on, where title_start_from says (the launch's seed), or the order's
// start. A number, not memory: nothing a screen made outlives it (VINES,
// rule 5).
#define MAX_SCENES 32
static int order[MAX_SCENES];
static int position;
static int next_position;
static bool start_given;                // title_start_from's, till title_open
static uint32_t start_seed;
static scene_edge_t starts[MAX_SCENES], ends[MAX_SCENES];  // each scene's, by list number

// Which way round a change goes (TITLE.md, "Step 4c"): which scene keeps the
// life, the other being the still. The old one keeps it if it must, or if
// the next would rather be the still and it wouldn't; otherwise the next
// comes in live, from its first frame (it must; or the old one would rather
// be still; or it's a tie, which goes to the entering scene).
static bool old_stays_live;

static bool old_keeps_life(scene_edge_t old_end, scene_edge_t next_start)
{
    if (old_end == SCENE_LIVE)
        return true;
    if (next_start == SCENE_LIVE)
        return false;
    return next_start == SCENE_STILL && old_end != SCENE_STILL;
}
static const scene_t *scene;            // opened
static title_render_scene_t *rendered;        // and loaded into the renderer (NULL: not)

// Each scene has its own clock (scene_clock), from the title's (title_frame's
// now_ms), so a scene can wait at the moment its still shows and start from
// there, or slow to a stop for its still to be taken. The first scene's runs
// with the title's.
//
// The still never starts or stops at full speed (starting at once was
// abrupt on the cart; cut had no use, Nelson): its clock speeds up evenly
// from nothing to the title's over EASE_MS, or slows evenly from it to
// nothing, so where everything is and how fast it moves both carry on
// without a jolt (Nelson's easing, TITLE.md, "Later").
#define EASE_MS 1000
typedef enum { CLOCK_RUNS, CLOCK_EASES_IN, CLOCK_EASES_OUT } clock_way_t;
static clock_way_t shown_way;
static uint32_t shown_base;             // the scene's time when its clock began this way
static uint32_t shown_since;            // the title's, then
static uint32_t next_ms;                // the next scene's time, held for its still

static uint32_t scene_clock(uint32_t now_ms)
{
    uint32_t since = now_ms - shown_since;
    switch (shown_way) {
    case CLOCK_EASES_IN:
        return shown_base + (since < EASE_MS ? since * since / (2 * EASE_MS) : since - EASE_MS / 2);
    case CLOCK_EASES_OUT:
        return shown_base + (since < EASE_MS ? since - since * since / (2 * EASE_MS) : EASE_MS / 2);
    default:
        return shown_base + since;
    }
}

// The shown scene's clock, going on from `base` this way from now.
static void set_clock(clock_way_t way, uint32_t base, uint32_t now_ms)
{
    shown_way = way;
    shown_base = base;
    shown_since = now_ms;
}

// The next scene, while it arrives: read (loading), then built a little
// each frame, BUILD_US of the CPU's time, after the frame is handed over
// (it waits most of every frame for the screen: 28 ms or more).
#define BUILD_US 8000
static int next_shown;
static const scene_t *next_scene;
static title_render_scene_t *next_rendered;
static bool next_ready;
static uint32_t next_read, next_built;  // in us, for the log

// Its still drawn over this many frames, a run of its pieces each: about
// 2.5 ms of the RDP's time a frame, for the busiest scenes 22.5 + 2.8 of
// the 33 (TITLE.md, "Step 4b", part 4; over 4 frames, twice that).
#define STILL_FRAMES 8
static int still_part;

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
// shows; stopping this one (when it's to be the still); drawing the still;
// or dissolving.
typedef enum { SHOWING, LOADING, STOPPING, PREPARING, DISSOLVING } change_t;
static change_t change;
static uint32_t change_since;           // by the console's clock, in ms
static scene_load_t *loading;
static uint32_t load_started;           // in us, for the log

// The title gives back everything it takes (TITLE.md, rule 4). Each time
// round the list, the heap should hold as much as it did the round before,
// used and free, but for a few bytes of wobble (HEAP_WOBBLE; nothing
// creeping); and once the title is closed, be as it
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

// Round to round, the heap's used memory wobbles by a few bytes: memory
// handed out aligned keeps a little slack, more or less as where it lands,
// and where it lands shifts with the gaps each round starts from (in ares,
// 16 to 24 bytes, up and down, never climbing). A leak would be more, and
// would grow: a scene's smallest allocation is larger than this (Nelson:
// 64 bytes).
#define HEAP_WOBBLE 64

static bool heap_holds_same(const heap_stats_t *a, const heap_stats_t *b)
{
    int used = a->used - b->used;
    return used <= HEAP_WOBBLE && used >= -HEAP_WOBBLE && a->used + a->free == b->used + b->free;
}

// A scene's arrival, logged: its place in the order, how long it took to
// read and to build, and the heap (`both`: with the scene before it still
// there).
static void arrived(int place, bool both, uint32_t start, uint32_t read, uint32_t built)
{
    heap_stats_t heap;
    sys_get_heap_stats(&heap);
    debugf("scene %d of %d: %s (heap used %d, fragmented %d%s)\n", place + 1, scene_count,
           scene_list_path(order[place]),
           heap.used, heap.fragmented, both ? ", with the scene before it" : "");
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
    rendered = title_render_load(scene);
    arrived(position, false, start, read, get_ticks_us());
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
        next_rendered = title_render_load_begin(next_scene);
    if (next_rendered != NULL) {
        title_render_load_poll(next_rendered, 0);
        title_render_unload(next_rendered);
        scene_close(next_scene);
    }
    next_rendered = NULL;
    next_scene = NULL;
    next_ready = false;

    if (rendered != NULL)
        title_render_unload(rendered);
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
        debugf("round %d of %d scenes: the heap %s the round before (used %d, %+d; free %d; fragmented %d)\n",
               rounds, scene_count, heap_holds_same(&now, &heap_last_round) ? "holds as much as" : "DIFFERENT from",
               now.used, now.used - heap_last_round.used, now.free, now.fragmented);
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
    next_position = (position + 1) % scene_count;
    next_shown = order[next_position];
    load_started = get_ticks_us();
    loading = scene_load_begin(scene_list_path(next_shown));
    change = LOADING;
    change_since = clock_ms;
}

// At the start of each frame while the next arrives: its read moved along,
// and once in, its building begun (title_frame moves that along, after the
// frame); once built, the change's way round chosen: this scene stays live,
// and the next's still is begun, its clock held where the still shows it;
// or this one eases to a stop, for its own still.
static void keep_loading(uint32_t now_ms, uint32_t clock_ms)
{
    if (loading != NULL) {
        next_scene = scene_load_poll(loading);
        if (next_scene == NULL)
            return;
        loading = NULL;
        next_read = get_ticks_us();
        next_rendered = title_render_load_begin(next_scene);
        return;
    }
    if (!next_ready)
        return;
    arrived(next_position, true, load_started, next_read, next_built);
    still_part = 0;
    old_stays_live = old_keeps_life(ends[shown], starts[next_shown]);
#ifdef SHOW_STILL
    debugf("the still: %s\n", scene_list_path(old_stays_live ? next_shown : shown));
#endif
    if (old_stays_live) {
        next_ms = now_ms;
        change = PREPARING;
    } else {
        set_clock(CLOCK_EASES_OUT, scene_clock(now_ms), now_ms);
        change = STOPPING;
        change_since = clock_ms;
    }
}

// The next shown: the old scene gone, its clock and its place handed on.
static void hand_on(clock_way_t way, uint32_t base, uint32_t now_ms)
{
    title_render_unload(rendered);
    scene_close(scene);
    scene = next_scene;
    rendered = next_rendered;
    shown = next_shown;
    position = next_position;
    set_clock(way, base, now_ms);
    next_scene = NULL;
    next_rendered = NULL;
    next_ready = false;
    if (position == 0)
        count_round();
}

// The old scene's still drawn: it goes, and the next comes in live under
// the still, running from its first frame, as the still dissolves away.
static void bring_in(uint32_t now_ms, uint32_t clock_ms)
{
    hand_on(CLOCK_RUNS, now_ms, now_ms);
    change = DISSOLVING;
    change_since = clock_ms;
}

// The old scene live to the end of the dissolve: it goes, and the next
// comes to life from where its still held it, easing into motion.
// (A build holding a dissolve partway, DISSOLVE_HOLD, never gets here.)
__attribute__((unused)) static void swap(uint32_t now_ms, uint32_t clock_ms)
{
    hand_on(CLOCK_EASES_IN, next_ms, now_ms);
    change = SHOWING;
    change_since = clock_ms;
}

// The camera drifts, so the scene isn't still: it swings slowly from side
// to side round the scene's focus, and a little up and down, at different
// rates. Degrees, and seconds for a whole swing.
#define SWAY_DEGREES 2.5f
#define SWAY_MS 14000
#define BOB_DEGREES 0.8f
#define BOB_MS 9000

// For comparing two builds picture by picture: the build can stop the
// clock (make CFLAGS_EXTRA=-DFREEZE_MS=1234), so every frame is the same;
// or run it from the frame count, FRAME_CLOCK_MS a frame
// (-DFRAME_CLOCK_MS=250), so the same frame is always the same moment and
// what moves can be compared too (scripts/prove-frames.sh --moving).

// How far through a cycle of `period` milliseconds the clock is, from 0 to
// 1. In whole milliseconds, so it stays exact however long the title runs.
static float phase(uint32_t now_ms, uint32_t period)
{
    return (float)(now_ms % period) / (float)period;
}

// The camera's drift, by a scene's clock.
static void drift(uint32_t ms, float *sway, float *bob)
{
    *sway = SWAY_DEGREES * sinf(2.0f * (float)M_PI * phase(ms, SWAY_MS));
    *bob = BOB_DEGREES * sinf(2.0f * (float)M_PI * phase(ms, BOB_MS));
}

// PRESS START is shown for this many frames, then hidden as many.
#define BLINK_FRAMES 30

static surface_t title_surface, press_start_surface;

// Lit for good, rather than blinking (title_press_start_steady).
static bool press_start_steady;

void title_press_start_steady(void)
{
    press_start_steady = true;
}
static int frame;

static surface_t lettering_surface(const lettering_t *lettering)
{
    return surface_make((void *)lettering->texels, FMT_RGBA16, lettering->width, lettering->height,
                        lettering->width * 2);
}

// The title's display (TITLE.md, "Step 6": each screen owns its display;
// here, with the code that draws on it, so the settings and the drawing
// can't disagree, and the title alone, its test and its screen share them):
// 16 bits, what the title is built and measured for (32 would about double
// its drawing); three framebuffers; every frame on screen for two of the
// TV's fields, evenly, 30 a second on NTSC and 25 on PAL (unlimited, the
// motion juddered); and the depth buffer, made now, with the display:
// libdragon makes it the first time it's asked for, which would be the
// title's first frame, and keeps it until the display closes. The next
// display_init lifts the limit.
static void display_open(void)
{
    display_init(hi_resolution(), DEPTH_16_BPP, 3, HI_DISPLAY_GAMMA, FILTERS_RESAMPLE_ANTIALIAS_DEDITHER);
    display_set_fps_limit(get_tv_type() == TV_PAL ? 25.0f : 30.0f);
    display_get_zbuf();
}

void title_open(void)
{
    display_open();
    title_surface = lettering_surface(&lettering_title);
    press_start_surface = lettering_surface(&lettering_press_start);
    press_start_steady = false;

    sys_get_heap_stats(&heap_before_open);
    title_render_open();
    scene_count = scene_list_open();
    assertf(scene_count <= MAX_SCENES, "title: %d scenes, more than %d", scene_count, MAX_SCENES);
    for (int i = 0; i < scene_count; i++)
        scene_edges(scene_list_path(i), &starts[i], &ends[i]);
    bool ordered = scene_order_find(starts, ends, scene_count, SCENE_ORDER_SEED, order);
    assertf(ordered, "title: no order of the scenes works (the build checks this: scripts/title/scene_order.py)");
    debugf("the order (seed %d):", SCENE_ORDER_SEED);
    for (int i = 0; i < scene_count; i++)
        debugf(" %s", scene_list_path(order[i]));
    debugf("\n");
    if (start_given) {
        position = start_seed % scene_count;
        start_given = false;
    }
    // Past the end only if the list had shrunk, which it can't (it's the
    // ROM's); but order[] is read at position, so make sure.
    if (position >= scene_count)
        position = 0;
    debugf("the title starts at %s, %d in the order\n", scene_list_path(order[position]), position);
    show(order[position]);
    set_clock(CLOCK_RUNS, 0, 0);
    rounds = 0;
    change = SHOWING;
    change_since = get_ticks_ms();
    debugf("drawn with %s\n", TITLE_RENDER_NAME);

    frame = 0;
}

static void draw_lettering(void)
{
    // Copied onto the frame as they are, their transparent texels left out.
    rdpq_set_mode_copy(true);
    rdpq_tex_blit(&title_surface, lettering_title.x, lettering_title.y, NULL);

#ifdef FREEZE_MS
    bool shown = true;
#else
    bool shown = press_start_steady || (frame / BLINK_FRAMES) % 2 == 0;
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

// Asked for by title_skip, taken up at the next frame.
static bool skip;

void title_skip(void)
{
    skip = true;
}

void title_frame(surface_t *screen, title_overlay_t overlay, void *ctx)
{
    frame++;

#ifdef HI_VI_DUMP
    // An instrument (HI_VI_DUMP=1, Makefile.libdragon): the VI's registers
    // as the hardware holds them, read straight from it, once, after the
    // title has been up a few seconds: to set beside the ones Super Mario
    // 64 writes (PAL's washed-out color).
    if (frame == 100) {
        for (int i = 0; i < 14; i++)
            debugf("VI[%2d] %08lx\n", i, (unsigned long)VI_REGISTERS[i]);
    }
#endif

    // The title's clock: each scene's runs from it (scene_clock).
#ifdef FREEZE_MS
    uint32_t now_ms = FREEZE_MS;
#elif defined(FRAME_CLOCK_MS)
    uint32_t now_ms = (uint32_t)frame * FRAME_CLOCK_MS;
#elif defined(CRACK_HUNT)
    uint32_t now_ms = (uint32_t)frame * 33;
#else
    uint32_t now_ms = get_ticks_ms();
#endif

    // The change of scene, by the console's own clock (a frozen picture's
    // scenes still change).
    uint32_t clock_ms = get_ticks_ms();
    bool skipping = skip;
    skip = false;
    if (change == SHOWING && (skipping || clock_ms - change_since >= SCENE_SHOW_MS))
        begin_change(clock_ms);
    else if (change == LOADING)
        keep_loading(now_ms, clock_ms);
    else if (change == STOPPING && clock_ms - change_since >= EASE_MS)
        change = PREPARING;
    float still = 0.0f;
    if (change == DISSOLVING) {
#ifdef DISSOLVE_HOLD
        // For a picture of a dissolve partway (make CFLAGS_EXTRA=
        // -DDISSOLVE_HOLD=50): held there, that many percent of the still.
        still = DISSOLVE_HOLD / 100.0f;
#else
        // The still blending in over the live old scene, or away over the
        // live new one.
        float through = (float)(clock_ms - change_since) / DISSOLVE_MS;
        still = old_stays_live ? through : 1.0f - through;
        if (through >= 1.0f) {
            still = 0.0f;
            if (old_stays_live) {
                swap(now_ms, clock_ms);
            } else {
                change = SHOWING;
                change_since = clock_ms;
            }
        }
#endif
    }

    // The drift, and where everything that moves is, by the shown scene's
    // clock.
    uint32_t scene_ms = scene_clock(now_ms);
    float sway, bob;
    drift(scene_ms, &sway, &bob);

#ifdef RDP_LOG_FRAME
    // One frame's RDP commands, in the log (make CFLAGS_EXTRA="-DRDP_LOG_FRAME=300"),
    // every triangle. A big frame's log is slower than rspq's wait allows,
    // and crashes: then log one mesh's (render.c, RDP_LOG_MESH).
    if (frame == RDP_LOG_FRAME) {
        extern int __rdpq_debug_log_flags;
        __rdpq_debug_log_flags = 1;     // RDPQ_LOG_FLAG_SHOWTRIS: every triangle, not a count
        rdpq_debug_log(true);
    }
#endif
    // A part of the still: the next scene's, as its clock holds it; or this
    // one's, stopped, as it's drawn below.
    if (change == PREPARING) {
        if (old_stays_live) {
            float next_sway, next_bob;
            drift(next_ms, &next_sway, &next_bob);
            title_render_still_part(next_rendered, next_sway, next_bob, next_ms, still_part, STILL_FRAMES);
        } else {
            title_render_still_part(rendered, sway, bob, scene_ms, still_part, STILL_FRAMES);
        }
    }
    rdpq_attach(screen, display_get_zbuf());

    title_render_frame(rendered, sway, bob, scene_ms);
    title_render_still_over(still);
#ifdef SHOW_STILL
    // For checking a still (scripts/prove-frames.sh --still): through the
    // dissolve, the still alone, exactly as it is, in place of the blend.
    if (change == DISSOLVING)
        title_render_still_show();
#endif
#ifdef CRACK_HUNT
    hunt_cracks(screen, scene_ms);
#endif

    draw_lettering();
    if (overlay != NULL)
        overlay(ctx);

#ifdef HI_BARS
    // An instrument (HI_BARS=1, Makefile.libdragon): the title's picture
    // covered by 75% color bars, full height, so every line of the
    // composite video is the same and any line the scope triggers on will
    // do. The standard order: white, yellow, cyan, green, magenta, red,
    // blue, black; 40 pixels each. For measuring the color against the
    // burst on NTSC and on PAL (PAL's washed-out color).
    {
#if HI_BARS == 2
        // HI_BARS=2: the same bars with a quarter of their color, each
        // keeping its brightness (Y + (C - Y) / 4, Rec. 601's Y): pastels,
        // to see whether weak color is lost where strong color isn't.
        static const color_t bars[8] = {
            {191, 191, 191, 255}, {175, 175, 127, 255}, {100, 148, 148, 255}, {84, 132, 84, 255},
            {107, 59, 107, 255},  {91, 43, 43, 255},    {16, 16, 64, 255},    {0, 0, 0, 255},
        };
#else
        static const color_t bars[8] = {
            {191, 191, 191, 255}, {191, 191, 0, 255}, {0, 191, 191, 255}, {0, 191, 0, 255},
            {191, 0, 191, 255},   {191, 0, 0, 255},   {0, 0, 191, 255},   {0, 0, 0, 255},
        };
#endif
        rdpq_set_mode_fill(bars[0]);
        for (int i = 0; i < 8; i++) {
            rdpq_set_fill_color(bars[i]);
            rdpq_fill_rectangle(i * 40, 0, (i + 1) * 40, 240);
        }
    }
#endif

    rdpq_detach_show();
#ifdef FRAME_HASH
    // For proving frames the same (scripts/prove-frames.sh): a hash of this
    // frame's framebuffer itself, every byte (FNV-1a), in the log. ares's
    // pictures of the same frame vary a little from run to run; the
    // framebuffer doesn't. FRAME_HASH_COUNT frames, FRAME_HASH_EVERY apart,
    // for what moves (one, normally).
#ifndef FRAME_HASH_COUNT
#define FRAME_HASH_COUNT 1
#endif
#ifndef FRAME_HASH_EVERY
#define FRAME_HASH_EVERY 1
#endif
    if (frame >= FRAME_HASH && (frame - FRAME_HASH) % FRAME_HASH_EVERY == 0 &&
        (frame - FRAME_HASH) / FRAME_HASH_EVERY < FRAME_HASH_COUNT) {
        rspq_wait();
        data_cache_hit_invalidate(screen->buffer, screen->stride * screen->height);
        uint32_t hash = 2166136261u;
        const uint8_t *bytes = screen->buffer;
        for (int i = 0; i < screen->stride * screen->height; i++) {
            hash ^= bytes[i];
            hash *= 16777619u;
        }
        debugf("frame %d's hash: %08lx\n", frame, (unsigned long)hash);
    }
#endif
#ifdef RDP_LOG_FRAME
    if (frame == RDP_LOG_FRAME) {
        rspq_wait();
        rdpq_debug_log(false);
        debugf("end of the RDP log\n");
    }
#endif

    // Once the still is whole, the dissolve: over the live old scene; or,
    // the old one gone, away over the live new one.
    if (change == PREPARING && ++still_part == STILL_FRAMES) {
        if (old_stays_live) {
            change = DISSOLVING;
            change_since = clock_ms;
        } else {
            bring_in(now_ms, clock_ms);
        }
    }

    // The next scene's building, a little, while this frame is drawn.
    if (change == LOADING && next_rendered != NULL && !next_ready) {
        next_ready = title_render_load_poll(next_rendered, BUILD_US);
        if (next_ready)
            next_built = get_ticks_us();
    }
}

void title_start_from(uint32_t seed)
{
    start_seed = seed;
    start_given = true;
}

void title_close(void)
{
    position = (position + 1) % scene_count;    // the next visit's (above)
    hide();
    scene_list_close();
    title_render_close();   // waits for the RSP and the RDP
    display_close();
}
