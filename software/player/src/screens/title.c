#include <libdragon.h>

#include "screens/title.h"
#include "screens/egg.h"
#include "screens/screen.h"
#include "screens/sound.h"
#include "screens/input.h"
#include "core/fade.h"
#include "../title/src/title.h"

// See title.h.

#define TITLE_FADE_IN_MS    500
#define TITLE_FADE_OUT_MS   600     // after START

// The title's display (TITLE.md, "Step 6": each screen owns its display):
// 16 bits, what the title is built and measured for (32 would about double
// its drawing); three framebuffers; every frame on screen for two of the
// TV's fields, evenly, 30 a second on NTSC and 25 on PAL (unlimited, the
// motion juddered); and the depth buffer, made now, with the display. The
// next screen's display_init lifts the limit.
static void title_display_open(void) {
    display_init(RESOLUTION_320x240, DEPTH_16_BPP, 3, GAMMA_NONE, FILTERS_RESAMPLE_ANTIALIAS_DEDITHER);
    display_set_fps_limit(get_tv_type() == TV_PAL ? 25.0f : 30.0f);
    display_get_zbuf();
}

// Fades in with its music, then waits for START or A, or L and R held
// together on a card with the egg; then, for START, the chime; PRESS START
// stays lit (blinking, it could flash off and on again as it faded:
// Nelson), and the title and the music fade out together; one last frame
// of black, and everything closed: a screen returns on black, and only the
// chime's tail carries over (VINES, "The front door: the shape").
title_choice_t title_play(void) {
    title_display_open();
    title_open();
    fade_t in = fade_in(TITLE_FADE_IN_MS);
    sound_music_fade_in(TITLE_FADE_IN_MS);
    title_choice_t choice;
    for (;;) {
        joypad_buttons_t pressed = input_pressed();
        joypad_buttons_t held = input_held();
        if (pressed.start || pressed.a) {
            choice = TITLE_START;
            break;
        }
        if (held.l && held.r && egg_here()) {
            choice = TITLE_EGG;
            break;
        }
        title_frame(screen_framebuffer(), fade_alpha(&in));
    }
    if (choice == TITLE_START) {
        sound_chime();
    }
    title_press_start_steady();
    fade_t out = fade_out(TITLE_FADE_OUT_MS);
    sound_music_fade_out(TITLE_FADE_OUT_MS);
    while (!fade_done(&out)) {
        title_frame(screen_framebuffer(), fade_alpha(&out));
    }
    title_frame(screen_framebuffer(), 0.0f);
    title_close();
    screen_close();
    sound_music_close();
    return choice;
}
