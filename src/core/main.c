#include <libdragon.h>

#include "core/boot.h"
#include "core/media.h"
#include "core/player.h"

// Home Invader: bring the console up, then play. For now that's one clip,
// forever; the carousel of Vines comes later (DESIGN, "The Vine: the story").
// The test ROMs have mains of their own, in tests/.
int main(void)
{
    boot();
    boot_display();
    hi_video_play(HI_CLIP_PATH, PLAYER_FOREVER);
}
