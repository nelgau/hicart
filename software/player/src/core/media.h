#ifndef __MEDIA_H
#define __MEDIA_H

#include <stdint.h>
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

// Where the Vines are on the card (DESIGN, "The feed: a list on the card";
// 11-02, NOTES, "The cards from the masters"): the list, card:/vines/feed.txt,
// and each Vine's files (.m1v, .wav64, .seek) in the folder of the console's
// region, card:/vines/pal/ (25 fps) or card:/vines/ntsc/ (30 fps), the same
// names in each. The folder is the console's, at boot: get_tv_type(), PAL to
// pal/, NTSC and MPAL (60 Hz, like NTSC) to ntsc/.
#define HI_MEDIA_VINES HI_MEDIA_PREFIX "vines/"

// The folder of the console's region's Vines: "card:/vines/pal/" or
// "card:/vines/ntsc/".
const char *media_region_dir(void);

// The clip to play, by name on the test card (without the extension). A build can
// pick another: make -f Makefile.libdragon playback HI_CLIP=<name>. The
// default is the hardest 30 fps clip, the benchmark: at 30 fps every frame
// should be held exactly 2 vblanks, so a frame held 3 is a late frame. The
// baselines in NOTES.md and tests/baselines/ are for the default.
#ifndef HI_CLIP
#define HI_CLIP "2016-05-01.ixWOBgjwE76"
#endif


// The feed: the Vines the card's list names, in its order, each its .m1v's
// path (DESIGN, "The feed: a list on the card"), and its rating, 1 to 5;
// and the weights, how many times a lap a Vine of each rating comes up
// (DESIGN, "Ratings, and the order"; core/order.h). Filled once, at boot,
// by media_feed_load, and kept as long as the cart runs.
extern const char *const *hi_media_feed;
extern const uint8_t *hi_media_feed_ratings;
extern int hi_media_feed_count;
extern int hi_media_weights[5];

// The card's list: "weights" and the five weights on its first line, then a
// line a Vine, its name (its files' name without the extension) and its
// rating, written by the cards step (cards/scripts/card-feed.py).
#define HI_MEDIA_FEED_LIST HI_MEDIA_VINES "feed.txt"

// Where in the feed the clip with this name is (its files' name without the
// extension, as the list has it), or -1 if the feed hasn't it.
int media_feed_find(const char *name);

// Read the card's list into the feed. Once, at boot, after the card is
// mounted. Asserts if there's no list, or it isn't one exactly (media.c
// says what one is), or it names fewer than three Vines (the decks are a
// conveyor of three), or its lap is too long for the order.
void media_feed_load(void);

#endif
