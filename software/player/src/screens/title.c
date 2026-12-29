#include <libdragon.h>

#include "screens/title.h"
#include "screens/egg.h"
#include "screens/screen.h"
#include "screens/sound.h"
#include "screens/input.h"
#include "screens/fade.h"
#include "core/seed.h"
#include "title/title.h"

// See title.h.

#define TITLE_FADE_IN_MS    500
#define TITLE_FADE_OUT_MS   600     // after START

// Fades in with its music, then waits for START, or L and R held
// together on a card with the egg; then, for START, the chime; PRESS START
// stays lit (blinking, it could flash off and on again as it faded:
// Nelson), and the title and the music fade out together; one last frame
// of black, and everything closed: a screen returns on black, and only the
// chime's tail carries over (VINES, "The front door: the shape").
// Over each frame of the title, through its overlay: how much of it shows
// (1 all of it, 0 black), as the fade in and out has it.
static void draw_fade(void *ctx) {
    fade_cover(*(float *)ctx);
}

// The title starts this power-on where the launch's seed says (core/seed.h),
// a different scene each launch; then goes on round from there (title.h).
static bool title_started;

// The title opens and closes its own display (title/title.c).
title_choice_t title_play(void) {
    uint32_t seed;
    if (!title_started && seed_get(&seed))
        title_start_from(seed);
    title_started = true;
    title_open();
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
        float alpha = fade_alpha(&in);
        title_frame(screen_framebuffer(), draw_fade, &alpha);
    }
    if (choice == TITLE_START) {
        sound_chime();
    }
    title_press_start_steady();
    fade_t out = fade_out(TITLE_FADE_OUT_MS);
    sound_music_fade_out(TITLE_FADE_OUT_MS);
    while (!fade_done(&out)) {
        float alpha = fade_alpha(&out);
        title_frame(screen_framebuffer(), draw_fade, &alpha);
    }
    float black = 0.0f;
    title_frame(screen_framebuffer(), draw_fade, &black);
    title_close();
    sound_music_close();
    return choice;
}
