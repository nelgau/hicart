#include <libdragon.h>

#include "core/boot.h"
#include "core/media.h"
#include "core/player.h"

// Home Invader: bring the console up, then play. For now that's one clip,
// forever; the carousel of Vines comes later (DESIGN, "The Vine: the story").
// The test ROMs have mains of their own, in tests/.

// The player's question, at least once a vblank (player.h): what next? The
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
    player_play(HI_CLIP_PATH, keep_playing, NULL);
}
