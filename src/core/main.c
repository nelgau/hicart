#include <libdragon.h>

#include "core/boot.h"
#include "core/media.h"
#include "core/player.h"

// Home Invader: bring the console up, then play the feed, from its first
// Vine (DESIGN, "The crash cut"). For now that one plays forever; flipping
// comes next.
// The test ROMs have mains of their own, in tests/.

// The player's question, every turn (player.h): what next? The
// product keeps playing, always. When there's a controller to read, this is
// where its buttons are read.
static player_next_t keep_playing(void *ctx, player_event_t event)
{
    (void)ctx;
    (void)event;
    return PLAYER_KEEP_PLAYING;
}

int main(void)
{
    boot();
    boot_display();
    player_play(hi_media_feed, hi_media_feed_count, 0, keep_playing, NULL);
}
