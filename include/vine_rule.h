#ifndef __VINE_RULE_H
#define __VINE_RULE_H

#include <stdbool.h>

// The rule (DESIGN, "The Vine: the story"): at each moment a new picture
// could go on screen, show the newest picture whose time has come, its time
// measured at the moment it will appear, on the clock of the sound.
//
// Holding (nothing newer has come due: the picture on screen stays) and
// skipping (several came due at once: only the newest is shown, the older
// ones are let go) are what the rule does, not states. Any frame rate on any
// refresh comes out of it: 30 fps on 60 Hz gives 2,2,2..., 24 on 60 gives
// 3,2,3,2, 30 on 50 gives 2,2,1, 25 on 50 gives 2.
//
// Pure: no libdragon, no state, nothing but arithmetic, so it can be tested
// on its own with made-up timings (src/rule_test.c, `make rule-test`).

// Where a picture is: its index in the clip (display order, from 0 at every
// pass of the loop) and which pass it's in, as one bit that flips each time
// the index goes down from one picture to the next (the clip looped).
typedef struct {
    int index;
    int pass;
} rule_picture_t;

// Where the sound is, at the moment a picture drawn now would appear: its
// time in seconds within its loop (what's been heard now, plus the time
// until the picture appears, plus the offset dial; negative before its first
// sample comes out), which pass it's in (one bit that flips each time the
// heard time goes down: the loop wrapped), and the loop's length in seconds.
typedef struct {
    double time;
    int pass;
    double loop;
} rule_sound_t;

// The place of the picture that comes after `before` and has index `index`:
// the same pass, unless the index went down (the clip looped).
rule_picture_t rule_place_after(rule_picture_t before, int index);

// When the picture's time comes, in seconds on the sound's clock. In its own
// pass that's index / fps. The sound and the picture are never more than half
// a loop apart (they're within a few pictures of each other), so when their
// pass bits differ, whichever of the two is earlier in the loop has wrapped
// and is a pass ahead: a picture a pass ahead of the sound comes due a loop
// later, a picture a pass behind it, a loop earlier.
double rule_time(rule_picture_t picture, rule_sound_t sound, double fps);

// Has the picture's time come?
bool rule_due(rule_picture_t picture, rule_sound_t sound, double fps);

#endif
