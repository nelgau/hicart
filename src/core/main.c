#include <libdragon.h>

#include "core/boot.h"
#include "core/media.h"
#include "core/player.h"

// Home Invader: bring the console up, then play the feed, from its first
// Vine, flipping through it with the d-pad: down to the next Vine, up to the
// one before (DESIGN, "The crash cut": one press, one flip). The feed wraps
// around (player.h).
// The test ROMs have mains of their own, in tests/.

// The player's question, every turn (player.h): what next? The controller
// says: a press is reported once, at the first poll after it (joypad_poll),
// however often it's polled.
static player_next_t flip_on_press(void *ctx, player_event_t event)
{
    (void)ctx;
    (void)event;
    joypad_poll();
    joypad_buttons_t pressed = joypad_get_buttons_pressed(JOYPAD_PORT_1);
    if (pressed.d_down) {
        return PLAYER_FLIP_NEXT;
    }
    if (pressed.d_up) {
        return PLAYER_FLIP_PREVIOUS;
    }
    return PLAYER_KEEP_PLAYING;
}

int main(void)
{
    boot();
    boot_display();
    player_play(hi_media_feed, hi_media_feed_count, 0, flip_on_press, NULL);
}
