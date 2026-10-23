#include <libdragon.h>

#include "screens/title.h"
#include "screens/screen.h"

// See title.h.

#define TITLE_Y         100     // the title's baseline
#define PRESS_START_Y   164     // PRESS START's baseline

// PRESS START blinks: lit for BLINK_LIT_MS of every BLINK_PERIOD_MS. Timed
// on the 64-bit clock: the 32-bit tick counter wraps after about 91
// seconds, and the title can stay up much longer than that.
#define BLINK_PERIOD_MS 1000
#define BLINK_LIT_MS    600

// A START press is reported once (joypad_poll), so the press that left the
// Vines can't also be taken here.
title_choice_t title_play(void) {
    uint64_t shown_at = get_ticks_ms();
    for (;;) {
        joypad_poll();
        joypad_buttons_t pressed = joypad_get_buttons_pressed(JOYPAD_PORT_1);
        if (pressed.start) {
            return TITLE_START;
        }
        uint64_t into_period = (get_ticks_ms() - shown_at) % BLINK_PERIOD_MS;
        bool press_start_lit = into_period < BLINK_LIT_MS;

        surface_t *fb = screen_framebuffer();
        rdpq_attach_clear(fb, NULL);
        rdpq_text_print(&screen_centered, SCREEN_FONT, 0, TITLE_Y, "HOME INVADER");
        if (press_start_lit) {
            rdpq_text_print(&screen_centered, SCREEN_FONT, 0, PRESS_START_Y, "PRESS START");
        }
        rdpq_detach_show();
    }
}
