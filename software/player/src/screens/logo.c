#include <libdragon.h>

#include "screens/logo.h"
#include "screens/screen.h"
#include "screens/sound.h"
#include "screens/fade.h"
#include "core/resolution.h"

// See logo.h.

#define LOGO_BLACK_MS   100     // black, before the blip
#define LOGO_FADE_MS    500     // fading in, and fading out
#define LOGO_HOLD_MS    1000    // at alpha 1, in between
#define LOGO_Y          124     // the mark's baseline: the middle of 240 lines

// One frame of the logo, with this alpha (screens/fade.h).
static void draw_logo(float alpha) {
    surface_t *fb = screen_framebuffer();
    rdpq_attach_clear(fb, NULL);
    rdpq_text_print(&screen_centered, SCREEN_FONT, 0, LOGO_Y, "nelgau");
    fade_cover(alpha);
    rdpq_detach_show();
}

// The logo's display (TITLE.md, "Step 6": each screen owns its display):
// 320 by 240, 32 bits, two framebuffers. Closed once the last frame is
// drawn, the RDP done with it, so nothing is drawn into a framebuffer, or
// reads a picture, after it's freed.
static void open_display(void) {
    display_init(hi_resolution(), DEPTH_32_BPP, 2, HI_DISPLAY_GAMMA, FILTERS_RESAMPLE);
}

static void close_display(void) {
    rspq_wait();
    display_close();
}

// A beat of black; the blip, as it starts fading in; then in, held, out,
// and one last frame of black: a screen returns on black (VINES, "The
// front door: the shape"). The beat because the blip played at the very
// first moment after power on crackles in ares, at every reset, and a
// tenth of a second later doesn't (Nelson). Why isn't known: the console
// never runs out of sound there (NOTES, 2026-10-23, "The blip's
// crackle"); the real console will say whether it needs the beat.
void logo_play(void) {
    open_display();
    uint64_t black_since = get_ticks_ms();
    while (get_ticks_ms() - black_since < LOGO_BLACK_MS) {
        draw_logo(0.0f);
    }
    sound_blip();
    fade_t in = fade_in(LOGO_FADE_MS);
    while (!fade_done(&in)) {
        draw_logo(fade_alpha(&in));
    }
    uint64_t held_at = get_ticks_ms();
    while (get_ticks_ms() - held_at < LOGO_HOLD_MS) {
        draw_logo(1.0f);
    }
    fade_t out = fade_out(LOGO_FADE_MS);
    while (!fade_done(&out)) {
        draw_logo(fade_alpha(&out));
    }
    draw_logo(0.0f);
    close_display();
}
