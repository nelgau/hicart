#include <math.h>

#include <libdragon.h>

#include "perf.h"
#include "render.h"
#include "scene.h"
#include "title.h"

// A first sketch: the umbrella spinning in the gallery, a box where the
// logo will go, and PRESS START blinking. The logo keeps its place whatever
// the scene, so scenes are composed around it.

// The scene, from art/scenes/ (the build turns its .glb into C, and names
// it: make title SCENE=gallery/004 draws scene_gallery_004).
#ifndef TITLE_SCENE
#define TITLE_SCENE scene_gallery_001
#endif
extern const scene_t TITLE_SCENE;
static const scene_t *const SCENE = &TITLE_SCENE;

#define FONT_TEXT 1

// Where the logo goes, and PRESS START.
#define LOGO_X0 40
#define LOGO_Y0 16
#define LOGO_X1 280
#define LOGO_Y1 60
#define PRESS_START_Y 216

// The camera drifts, so the scene isn't still: it swings slowly from side
// to side round the umbrella, and a little up and down, at different
// rates. Degrees, and seconds for a whole swing.
#define SWAY_DEGREES 2.5f
#define SWAY_MS 14000
#define BOB_DEGREES 0.8f
#define BOB_MS 9000

// The umbrella's turn, once in this many milliseconds: by the clock, not
// the frame, so it turns at the same speed however fast the frames come.
// (It was 3 degrees a frame; at 60 frames a second, the speed first seen.)
#define SPIN_MS 2000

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
// (make CFLAGS_EXTRA="-DTITLE_PARTS=19": RENDER_ROOM | _UMBRELLA | _SPLIT).
#ifndef TITLE_PARTS
#define TITLE_PARTS RENDER_ALL
#endif
static int parts = TITLE_PARTS;
static bool finish;

static rdpq_font_t *font;
static int frame;

void title_open(void)
{
    font = rdpq_font_load_builtin(FONT_BUILTIN_DEBUG_MONO);
    rdpq_font_style(font, 0, &(rdpq_fontstyle_t){ .color = RGBA32(0x30, 0x30, 0x30, 0xff) });
    rdpq_text_register_font(FONT_TEXT, font);

    render_open(SCENE);
    debugf("drawn with %s\n", RENDER_NAME);

    frame = 0;
}

static void draw_overlay(void)
{
    // The logo's place, outlined until there's a logo.
    rdpq_set_mode_fill(RGBA32(0x90, 0x90, 0x90, 0xff));
    rdpq_fill_rectangle(LOGO_X0, LOGO_Y0, LOGO_X1, LOGO_Y0 + 1);
    rdpq_fill_rectangle(LOGO_X0, LOGO_Y1 - 1, LOGO_X1, LOGO_Y1);
    rdpq_fill_rectangle(LOGO_X0, LOGO_Y0, LOGO_X0 + 1, LOGO_Y1);
    rdpq_fill_rectangle(LOGO_X1 - 1, LOGO_Y0, LOGO_X1, LOGO_Y1);

#ifdef FREEZE_MS
    bool shown = true;
#else
    bool shown = (frame / BLINK_FRAMES) % 2 == 0;
#endif
    if (shown) {
        rdpq_text_print(&(rdpq_textparms_t){ .width = 320, .align = ALIGN_CENTER },
                        FONT_TEXT, 0, PRESS_START_Y, "PRESS START");
    }
}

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
    // One frame's RDP commands, in the log (make CFLAGS_EXTRA="-DRDP_LOG_FRAME=300").
    if (frame == RDP_LOG_FRAME) {
        rdpq_debug_log(true);
    }
#endif
    rdpq_attach(disp, display_get_zbuf());

    // The drift, and the umbrella's turn.
#ifdef FREEZE_MS
    uint32_t now_ms = FREEZE_MS;
#else
    uint32_t now_ms = get_ticks_ms();
#endif
    float sway = SWAY_DEGREES * sinf(2.0f * (float)M_PI * phase(now_ms, SWAY_MS));
    float bob = BOB_DEGREES * sinf(2.0f * (float)M_PI * phase(now_ms, BOB_MS));
    float spin = 360.0f * phase(now_ms, SPIN_MS);
    render_frame(sway, bob, spin, tiny, parts, now_ms);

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
    rdpq_text_unregister_font(FONT_TEXT);
    rdpq_font_free(font);
    font = NULL;
}
