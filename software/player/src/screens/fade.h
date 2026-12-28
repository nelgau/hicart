#ifndef __FADE_H
#define __FADE_H

#include <stdbool.h>
#include <stdint.h>

// Fades (VINES, "The front door", step 2): a picture's alpha over time,
// from 0 (black) to 1 (all of it), and the black drawn over a frame to give
// it that alpha. The screens fade this way: over their own frames; the
// Vines screen over the Vines', in the overlay the player calls (VINES,
// "The screen directs, the player plays"); and the title screen over the
// title's, in the overlay title_frame calls (title/title.h). Neither world
// knows what a fade is: it's the screens' (until 12-28 in core/, as the
// title drew it itself).

typedef struct {
    uint64_t started_ms;    // get_ticks_ms when the fade began
    int duration_ms;
    bool out;               // out: alpha from 1 to 0; in: from 0 to 1
} fade_t;

// A fade that's over: alpha 1, from now on.
fade_t fade_none(void);

// A fade beginning now.
fade_t fade_in(int duration_ms);
fade_t fade_out(int duration_ms);

// The picture's alpha now: 0 is black, 1 is all of it.
float fade_alpha(const fade_t *fade);

// Whether the fade has finished.
bool fade_done(const fade_t *fade);

// Black over what's been drawn so far in the attached framebuffer, giving
// it this alpha. At 1, nothing is drawn.
void fade_cover(float alpha);

#endif
