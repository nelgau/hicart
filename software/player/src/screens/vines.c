#include <libdragon.h>

#include "screens/vines.h"
#include "screens/input.h"
#include "core/fade.h"
#include "core/media.h"
#include "core/order.h"
#include "core/player.h"

// See vines.h. The screen directs, the player plays (DESIGN, "The screen
// directs, the player plays"): the fades and the leaving are the screen's,
// done with the player's two dials, the overlay it draws over each frame
// and the fade of its sound.

#define VINES_FADE_IN_MS    200     // the first Vine's picture, from its frame 0 (its sound starts at full)
#define VINES_LEAVE_MS      300     // B: the picture and the sound fade out together

typedef struct {
    bool first_frame_drawn;
    fade_t fading_in;       // from the first Vine's frame 0
    bool leaving;
    fade_t fading_out;      // from B
} vines_t;

// The player's question, every turn (player.h): what next? What was
// pressed says (screens/input.h: each press reported once). While leaving,
// presses aren't asked for (nothing pressed changes a leaving), and the
// answer is to stop once the fade is done.
static player_next_t flip_or_leave(void *ctx, player_event_t event)
{
    vines_t *vines = ctx;
    (void)event;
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

// Over each frame: the black of the fades. The fade in starts with the first
// frame drawn: its first call is over the first Vine's frame 0, which is
// drawn black. The fades are kept apart, so a leaving before the fade in
// has finished darkens from wherever the picture had got to: its alpha is
// the one's times the other's.
static void draw_fades(void *ctx)
{
    vines_t *vines = ctx;
    if (!vines->first_frame_drawn) {
        vines->fading_in = fade_in(VINES_FADE_IN_MS);
        vines->first_frame_drawn = true;
    }
    fade_cover(fade_alpha(&vines->fading_in) * fade_alpha(&vines->fading_out));
}

// A new lap each time (DESIGN, "Ratings, and the order"): the order made
// from the feed's ratings and weights, seeded from the moment Alex pressed
// Start (near enough: the title has just faded out; it's the console's
// count since boot, so a human hand's timing), starting on a Vine of the
// best rating. The player plays the lap as its feed, each flip the next
// Vine in it, round and round (it wraps: after the lap's last, its first).
// The lap's table is the screen's, given back when the Vines are left.
void vines_play(void) {
    uint32_t seed = (uint32_t)get_ticks();
    int lap = order_lap(hi_media_feed_ratings, hi_media_feed_count, hi_media_weights);
    const char **clips = malloc(lap * sizeof(clips[0]));
    uint16_t *order = malloc(lap * sizeof(order[0]));
    assertf(clips && order, "the Vines: no memory for a lap of %d", lap);
    order_make(hi_media_feed_ratings, hi_media_feed_count, hi_media_weights, seed, order);
    for (int p = 0; p < lap; p++) {
        clips[p] = hi_media_feed[order[p]];
    }
    free(order);
    debugf("vines: a lap of %d, seed %08lx, from %s\n", lap, (unsigned long)seed, clips[0]);

    vines_t vines = {
        .first_frame_drawn = false,
        .fading_in = fade_none(),
        .leaving = false,
        .fading_out = fade_none(),
    };
    player_parms_t parms = {
        .clips = clips,
        .count = lap,
        .start = 0,
        .callback = flip_or_leave,
        .overlay = draw_fades,
        .ctx = &vines,
    };
    player_play(&parms);
    free(clips);
}
