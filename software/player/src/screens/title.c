#include <libdragon.h>

#include "screens/title.h"
#include "screens/egg.h"
#include "screens/screen.h"
#include "screens/sound.h"
#include "screens/input.h"
#include "core/fade.h"

// See title.h.

// The title screen, drawn by the art step (art/title/title.py; 11-03): the
// room and the logo, one picture (CI8, the whole screen), and PRESS START
// apart, since it blinks, put back where it was drawn: its top row, and
// centred across.
#define TITLE_ROOM          "rom:/title-room.sprite"
#define TITLE_PRESS_START   "rom:/title-press-start.sprite"
#define PRESS_START_Y       202     // art/title/title.py's PRESS_START_Y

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

typedef struct {
    sprite_t *room;
    sprite_t *press_start;
} title_art_t;

// Loaded once, at boot, and kept, like the sounds (screens_init): 77 KB and
// 1 KB. Loaded at each title and freed after, they left a hole: the mixer
// keeps the channel buffers it makes the first time each channel plays
// (the music, then the chime), and those landed above the pictures, so the
// Vines found 78 KB less in one piece and ran out (11-03, the front door
// test: "Out of memory" opening the first deck).
static title_art_t art;

void title_init(void) {
    art.room = sprite_load(TITLE_ROOM);
    art.press_start = sprite_load(TITLE_PRESS_START);
}

// One frame of the title, with this alpha (core/fade.h). The room covers
// the whole screen, so nothing is cleared first; PRESS START's see-through
// pixels are skipped (alpha compare).
static void draw_title(const title_art_t *art, float alpha, bool lit) {
    surface_t *fb = screen_framebuffer();
    rdpq_attach(fb, NULL);
    rdpq_set_mode_standard();
    rdpq_sprite_blit(art->room, 0, 0, NULL);        // sets its palette (TLUT) too
    if (lit) {
        rdpq_mode_tlut(TLUT_NONE);
        rdpq_mode_alphacompare(1);
        rdpq_sprite_blit(art->press_start, (display_get_width() - art->press_start->width) / 2, PRESS_START_Y,
                         NULL);
    }
    fade_cover(alpha);
    rdpq_detach_show();
}

// Fades in with its music, then waits for START, or L and R held together
// on a card with the egg; then, for START, the chime; and the picture
// (PRESS START lit, no longer blinking) and the music fade out together,
// one last frame of black, and the music closed: a screen returns on
// black, and only the chime's tail carries over (VINES, "The front door:
// the shape").
title_choice_t title_play(void) {
    screen_open();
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
        draw_title(&art, fade_alpha(&in), press_start_lit(came_up_at));
    }
    // From here on, PRESS START stays lit: still blinking, it could flash
    // off and on again as it faded (Nelson).
    if (choice == TITLE_START) {
        sound_chime();
    }
    fade_t out = fade_out(TITLE_FADE_OUT_MS);
    sound_music_fade_out(TITLE_FADE_OUT_MS);
    while (!fade_done(&out)) {
        draw_title(&art, fade_alpha(&out), true);
    }
    draw_title(&art, 0.0f, false);
    screen_close();
    sound_music_close();
    return choice;
}
