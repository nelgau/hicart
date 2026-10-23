#include <libdragon.h>

#include "screens/vines.h"
#include "screens/input.h"
#include "core/fade.h"
#include "core/media.h"
#include "core/player.h"

// See vines.h. The screen directs, the player plays (DESIGN, "The screen
// directs, the player plays"): the fades and the leaving are the screen's,
// done with the player's two dials, the overlay it draws over each frame
// and the fade of its sound.

#define VINES_FADE_IN_MS    200     // the first Vine's picture, from its frame 0 (its sound starts at full)
#define VINES_LEAVE_MS      300     // B: the picture and the sound fade out together

typedef struct {
    bool first_frame_seen;
    fade_t fading_in;       // from the first Vine's frame 0
    bool leaving;
    fade_t fading_out;      // from B
} vines_t;

// The player's question, every turn (player.h): what next? What was
// pressed says (screens/input.h: each press reported once). The fade in
// starts at the first new frame the player reports, just before it's drawn.
// While leaving, presses aren't asked for (nothing pressed changes a
// leaving), and the answer is to stop once the fade is done.
static player_next_t flip_or_leave(void *ctx, player_event_t event)
{
    vines_t *vines = ctx;
    bool new_frame = event.kinds & PLAYER_NEW_FRAME;
    if (new_frame && !vines->first_frame_seen) {
        vines->fading_in = fade_in(VINES_FADE_IN_MS);
        vines->first_frame_seen = true;
    }

    if (vines->leaving) {
        if (fade_done(&vines->fading_out)) {
            return PLAYER_STOP;
        }
        return PLAYER_KEEP_PLAYING;
    }

    joypad_buttons_t pressed = input_pressed();
    if (pressed.b) {
        vines->fading_out = fade_out(VINES_LEAVE_MS);
        player_fade_sound_out(VINES_LEAVE_MS);
        vines->leaving = true;
        return PLAYER_KEEP_PLAYING;
    }
    if (pressed.d_down) {
        return PLAYER_FLIP_NEXT;
    }
    if (pressed.d_up) {
        return PLAYER_FLIP_PREVIOUS;
    }
    return PLAYER_KEEP_PLAYING;
}

// Over each frame: the black of the fades. They're kept apart, so a leaving
// before the fade in has finished darkens from wherever the picture had got
// to: its alpha is the one's times the other's.
static void draw_fades(void *ctx)
{
    vines_t *vines = ctx;
    fade_cover(fade_alpha(&vines->fading_in) * fade_alpha(&vines->fading_out));
}

// The feed from its first Vine, every time (DESIGN, "The front door: the
// shape", open: from its first Vine, or where Alex left it).
void vines_play(void) {
    vines_t vines = {
        .first_frame_seen = false,
        .fading_in = fade_none(),
        .leaving = false,
        .fading_out = fade_none(),
    };
    player_parms_t parms = {
        .clips = hi_media_feed,
        .count = hi_media_feed_count,
        .start = 0,
        .callback = flip_or_leave,
        .overlay = draw_fades,
        .ctx = &vines,
    };
    player_play(&parms);
}
