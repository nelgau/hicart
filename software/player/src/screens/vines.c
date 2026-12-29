#include <libdragon.h>

#include "screens/vines.h"
#include "screens/screen.h"
#include "screens/input.h"
#include "screens/fade.h"
#include "core/seed.h"
#include "vines/media.h"
#include "vines/order.h"
#include "vines/player.h"

// See vines.h. The screen directs, the player plays (VINES, "The screen
// directs, the player plays"): the fades and the leaving are the screen's,
// done with the player's two dials, the overlay it draws over each frame
// and the fade of its sound.

#define VINES_FADE_IN_MS    200     // the first Vine's picture, from its frame 0 (its sound starts at full)
#define VINES_LEAVE_MS      300     // B: the picture and the sound fade out together

// Held up or down, the flips repeat, gently (VINES, "Input and the feed":
// "holding repeats at a capped rate"): the first at the push, the next after
// the first wait, then one each interval. Slower than pre-roll on the cart
// (100-480 ms, NOTES), so each Vine is seen going by; hammering can't hurt
// the player (VINES, "Hammering stops being a special case"), so these are
// about feel only.
#define VINES_REPEAT_FIRST_MS   700
#define VINES_REPEAT_EVERY_MS   1000

typedef struct {
    bool first_frame_drawn;
    fade_t fading_in;       // from the first Vine's frame 0
    bool leaving;
    fade_t fading_out;      // from B
    int way;                // the way held last asked: +1 up, -1 down, 0 neither
    uint64_t repeat_at_ms;  // when, still held, it flips again
    int position;           // where the playing Vine is in the lap (the player's event)
} vines_t;

// The lap, kept from one visit to the next (Nelson, 2026-12-28: as the
// title goes on round its scenes): its seed, the launch's (core/seed.h),
// taken the first time the Vines are opened after power-on, and where the
// next visit starts, the Vine after the one playing when Alex left.
// Numbers, not memory: the lap's table is made again from the seed each
// visit, the same lap, and given back each time (VINES, rule 5).
static bool lap_seeded;
static uint32_t lap_seed;
static int lap_next;

// The way Alex is asking to flip: up (+1, the Vine before) or down (-1, the
// next), on the d-pad, C or the stick, whichever he reaches for first
// (Nelson); neither (0) if nothing is held, or both ways are.
static int way_held(void)
{
    joypad_buttons_t held = input_held();
    int stick = input_stick_y();
    bool up = held.d_up || held.c_up || stick > 0;
    bool down = held.d_down || held.c_down || stick < 0;
    if (up == down) {
        return 0;
    }
    return up ? +1 : -1;
}

// A flip each time a way is newly held, then again while it stays held,
// gently. A let go or a change of way starts the wait over; a repeat is
// timed from when it flips, so a gap between askings never makes a burst.
static int flip_asked(vines_t *vines)
{
    int way = way_held();
    uint64_t now = get_ticks_ms();
    if (way != vines->way) {
        vines->way = way;
        vines->repeat_at_ms = now + VINES_REPEAT_FIRST_MS;
        return way;
    }
    if (way != 0 && now >= vines->repeat_at_ms) {
        vines->repeat_at_ms = now + VINES_REPEAT_EVERY_MS;
        return way;
    }
    return 0;
}

// The player's question, every turn (player.h): what next? What was
// pressed says (screens/input.h: each press reported once), and which way
// is held (flip_asked). While leaving, presses aren't asked for (nothing
// pressed changes a leaving), and the answer is to stop once the fade is
// done.
static player_next_t flip_or_leave(void *ctx, player_event_t event)
{
    vines_t *vines = ctx;
    vines->position = event.position;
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
    int flip = flip_asked(vines);
    if (flip < 0) {
        return PLAYER_FLIP_NEXT;
    }
    if (flip > 0) {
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

// One lap for the power-on (VINES, "Ratings, and the order"): the order
// made from the feed's ratings and weights, seeded the first time by the
// launch (core/seed.h), its first Vine one of the best rating. Without the
// launch's seed (no EEPROM, or ares), by the moment Alex pressed Start
// (near enough: the title has just faded out; it's the console's count
// since boot, so a human hand's timing). Each visit after goes on from the Vine after the
// one he left (lap_next, above). The player plays the lap as its feed, each
// flip the next Vine in it, round and round (it wraps: after the lap's last,
// its first). The lap's table is the screen's, given back when the Vines
// are left.
void vines_play(void) {
    if (!lap_seeded) {
        if (!seed_get(&lap_seed))
            lap_seed = (uint32_t)get_ticks();
        lap_seeded = true;
        lap_next = 0;
    }
    uint32_t seed = lap_seed;
    int lap = order_lap(media_feed_ratings, media_feed_count, media_weights);
    const char **clips = malloc(lap * sizeof(clips[0]));
    uint16_t *order = malloc(lap * sizeof(order[0]));
    assertf(clips && order, "the Vines: no memory for a lap of %d", lap);
    order_make(media_feed_ratings, media_feed_count, media_weights, seed, order);
    for (int p = 0; p < lap; p++) {
        clips[p] = media_feed[order[p]];
    }
    free(order);
    int start = lap_next % lap;
    debugf("vines: a lap of %d, seed %08lx, from %s, %d in the lap\n", lap, (unsigned long)seed, clips[start], start);

    vines_t vines = {
        .first_frame_drawn = false,
        .fading_in = fade_none(),
        .leaving = false,
        .fading_out = fade_none(),
        .way = 0,
        .repeat_at_ms = 0,
        .position = start,
    };
    player_parms_t parms = {
        .clips = clips,
        .count = lap,
        .start = start,
        .callback = flip_or_leave,
        .overlay = draw_fades,
        .ctx = &vines,
    };
    player_play(&parms);    // the renderer opens and closes the display
    lap_next = (vines.position + 1) % lap;
    free(clips);
}
