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

// What every Vine's video is (cards/scripts/encode-media.sh): 224x224, MPEG-1,
// which libdragon decodes as BT.601 with TV levels. The renderer is opened
// for these, and a Vine asserts that its clip is these when it opens
// (vine.c).
#define HI_MEDIA_WIDTH          224
#define HI_MEDIA_HEIGHT         224
#define HI_MEDIA_COLORSPACE     YUV_BT601_TV

// The clip to play, by name in cards/fixtures/test/ (without the extension). A build can
// pick another: make -f Makefile.libdragon playback HI_CLIP=<name>. The
// default is the hardest 30 fps clip, the benchmark: at 30 fps every frame
// should be held exactly 2 vblanks, so a frame held 3 is a late frame. The
// baselines in NOTES.md and tests/baselines/ are for the default.
#ifndef HI_CLIP
#define HI_CLIP "2016-05-01.ixWOBgjwE76"
#endif

// The clip's video; its audio is the .wav64 beside it.
#define HI_CLIP_PATH HI_MEDIA_PREFIX HI_CLIP ".m1v"

// The feed: the Vines the card's list names, in its order, each its .m1v's
// path (DESIGN, "The feed: a list on the card"). Filled once, at boot, by
// media_feed_load, and kept as long as the cart runs.
extern const char *const *hi_media_feed;
extern int hi_media_feed_count;

// The card's list: a clip's name per line (its files' name without the
// extension), written by the pipeline (cards/scripts/encode-media.sh).
#define HI_MEDIA_FEED_LIST HI_MEDIA_PREFIX "feed.txt"

// Read the card's list into the feed. Once, at boot, after the card is
// mounted. Asserts if there's no list, or it names fewer than three Vines
// (the decks are a conveyor of three).
void media_feed_load(void);

#endif
