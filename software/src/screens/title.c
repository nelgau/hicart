#include <libdragon.h>

#include "screens/title.h"
#include "screens/egg.h"
#include "screens/screen.h"
#include "screens/sound.h"
#include "screens/input.h"
#include "core/fade.h"

// See title.h.

#define TITLE_Y         100     // the title's baseline
#define PRESS_START_Y   164     // PRESS START's baseline

#define TITLE_FADE_IN_MS    500
#define TITLE_FADE_OUT_MS   600     // after START

// PRESS START blinks: lit for BLINK_LIT_MS of every BLINK_PERIOD_MS. Timed
// on the 64-bit clock: the 32-bit tick counter wraps after about 91
// seconds, and the title can stay up much longer than that.
#define BLINK_PERIOD_MS 1000
#define BLINK_LIT_MS    600

// Whether PRESS START is lit now, the title having come up at came_up_at.
static bool press_start_lit(uint64_t came_up_at) {
    uint64_t into_period = (get_ticks_ms() - came_up_at) % BLINK_PERIOD_MS;
    return into_period < BLINK_LIT_MS;
}

// One frame of the title, with this alpha (core/fade.h).
static void draw_title(float alpha, bool lit) {
    surface_t *fb = screen_framebuffer();
    rdpq_attach_clear(fb, NULL);
    rdpq_text_print(&screen_centered, SCREEN_FONT, 0, TITLE_Y, "HOME INVADER");
    if (lit) {
        rdpq_text_print(&screen_centered, SCREEN_FONT, 0, PRESS_START_Y, "PRESS START");
    }
    fade_cover(alpha);
    rdpq_detach_show();
}

// Fades in with its music, then waits for START, or L and R held together
// on a card with the egg; then, for START, the chime; and the picture
// (PRESS START lit, no longer blinking) and the music fade out together,
// one last frame of black, and the music closed: a screen returns on
// black, and only the chime's tail carries over (DESIGN, "The front door:
// the shape").
title_choice_t title_play(void) {
    uint64_t came_up_at = get_ticks_ms();
    fade_t in = fade_in(TITLE_FADE_IN_MS);
    sound_music_fade_in(TITLE_FADE_IN_MS);
    title_choice_t choice;
    for (;;) {
        joypad_buttons_t pressed = input_pressed();
        joypad_buttons_t held = input_held();
        if (pressed.start) {
            choice = TITLE_START;
            break;
        }
        if (held.l && held.r && egg_here()) {
            choice = TITLE_EGG;
            break;
        }
        draw_title(fade_alpha(&in), press_start_lit(came_up_at));
    }
    // From here on, PRESS START stays lit: still blinking, it could flash
    // off and on again as it faded (Nelson).
    if (choice == TITLE_START) {
        sound_chime();
    }
    fade_t out = fade_out(TITLE_FADE_OUT_MS);
    sound_music_fade_out(TITLE_FADE_OUT_MS);
    while (!fade_done(&out)) {
        draw_title(fade_alpha(&out), true);
    }
    draw_title(0.0f, false);
    sound_music_close();
    return choice;
}
