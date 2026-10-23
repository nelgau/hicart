#include <libdragon.h>

#include "screens/vines.h"
#include "screens/input.h"
#include "core/media.h"
#include "core/player.h"

// See vines.h.

// The player's question, every turn (player.h): what next? What was
// pressed says (screens/input.h: each press reported once).
static player_next_t flip_or_leave(void *ctx, player_event_t event)
{
    (void)ctx;
    (void)event;
    joypad_buttons_t pressed = input_pressed();
    if (pressed.b) {
        return PLAYER_LEAVE;
    }
    if (pressed.d_down) {
        return PLAYER_FLIP_NEXT;
    }
    if (pressed.d_up) {
        return PLAYER_FLIP_PREVIOUS;
    }
    return PLAYER_KEEP_PLAYING;
}

// How long the first Vine's picture fades in for (DESIGN, "The front door",
// step 2; its sound starts at full).
#define VINES_FADE_IN_MS    200

// The feed from its first Vine, every time (DESIGN, "The front door: the
// shape", open: from its first Vine, or where Alex left it).
void vines_play(void) {
    player_parms_t parms = {
        .clips = hi_media_feed,
        .count = hi_media_feed_count,
        .start = 0,
        .callback = flip_or_leave,
        .fade_in_ms = VINES_FADE_IN_MS,
    };
    player_play(&parms);
}
