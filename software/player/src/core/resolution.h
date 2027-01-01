#ifndef __RESOLUTION_H
#define __RESOLUTION_H

#include <libdragon.h>

// The resolution every screen's display opens with: 320 by 240
// (RESOLUTION_320x240), and nothing else, unless HI_PAL_AREA is built in.
//
// HI_PAL_AREA=1 (an experiment, Makefile.libdragon): on a PAL console, the
// picture letterboxed into Nintendo's PAL area. On PAL our colors come out
// washed out where Super Mario 64's don't, in the same console, through the
// same adapter; every VI timing register libdragon sets for PAL matches
// the ones in Super Mario 64's osViModePalLan1 (the sm64 decompilation, EU
// build), and the scope agrees (sync, burst start and length, the same).
// What differs is the picture's height: Nintendo's runs from half-line 95
// to 569, libdragon's from 45 to 621. This is the test of whether that's
// what drains the color.
//
// display_init letterboxes to the resolution's aspect ratio
// (vi_calc_borders): on PAL's 640 by 576 area, 1.6203 leaves 102 half-lines
// of border, 51 above and 51 below, so the picture runs from 96 to 570,
// a half-line below Nintendo's (borders come in pairs). The width is left
// as it is, 128 to 768, Nintendo's too.
static inline resolution_t hi_resolution(void) {
    resolution_t res = RESOLUTION_320x240;
#ifdef HI_PAL_AREA
    if (get_tv_type() == TV_PAL) {
        res.aspect_ratio = 1.6203f;
    }
#endif
    return res;
}

// The gamma every screen's display opens with: none, unless HI_GAMMA is
// built in. HI_GAMMA=1 (an experiment, Makefile.libdragon): the VI's gamma
// correction and its dither on, as Super Mario 64 runs it (its VI_CTRL,
// 0x311e, has both bits), the last register where it differs from ours on
// PAL.
#ifdef HI_GAMMA
#define HI_DISPLAY_GAMMA GAMMA_CORRECT_DITHER
#else
#define HI_DISPLAY_GAMMA GAMMA_NONE
#endif

#endif
