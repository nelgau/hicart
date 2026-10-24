#ifndef __MEDIA_H
#define __MEDIA_H

#include <yuv.h>

#include "io/card_disk.h"

// Where the Vines live, and which one plays.
//
// The media is on the SD card, for every build: the cart reaches it through
// its MCU (src/sd/sd_cart.c), the emulator builds through a simulated card
// (src/sd/sd_fake.c), both mounted as card:/ (src/io/card_disk.h). rom:/ is
// for the player's own assets.
#define HI_MEDIA_PREFIX CARD_DISK_PREFIX

// What every Vine's video is (scripts/encode-media.sh): 224x224, MPEG-1,
// which libdragon decodes as BT.601 with TV levels. The renderer is opened
// for these, and a Vine asserts that its clip is these when it opens
// (vine.c).
#define HI_MEDIA_WIDTH          224
#define HI_MEDIA_HEIGHT         224
#define HI_MEDIA_COLORSPACE     YUV_BT601_TV

// The clip to play, by name in cards/test/ (without the extension). A build can
// pick another: make -f Makefile.libdragon playback HI_CLIP=<name>. The
// default is the hardest 30 fps clip, the benchmark: at 30 fps every frame
// should be held exactly 2 vblanks, so a frame held 3 is a late frame. The
// baselines in NOTES.md and tests/baselines/ are for the default.
#ifndef HI_CLIP
#define HI_CLIP "2016-05-01.ixWOBgjwE76"
#endif

// The clip's video; its audio is the .wav64 beside it.
#define HI_CLIP_PATH HI_MEDIA_PREFIX HI_CLIP ".m1v"

// The feed: every Vine on the card, in name order (their names start with
// their dates), each its .m1v's path (media.c). For now; later, from a list
// on the card (DESIGN, "The crash cut").
extern const char *const hi_media_feed[];
extern const int hi_media_feed_count;

#endif
