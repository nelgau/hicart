#ifndef __FADE_H
#define __FADE_H

#include <stdbool.h>
#include <stdint.h>

// Fades (DESIGN, "The front door", step 2): how much of a picture shows
// over time, and the black drawn over a frame so that much of it shows.
// The screens and the renderer fade the same way.

typedef struct {
    uint64_t started_ms;    // get_ticks_ms when the fade began
    int duration_ms;
    bool out;               // out: from all shown to black; in: from black to all shown
} fade_t;

// A fade that's over: all shown, from now on.
fade_t fade_none(void);

// A fade beginning now.
fade_t fade_in(int duration_ms);
fade_t fade_out(int duration_ms);

// How much shows now: 0 is black, 1 is all of it.
float fade_shown(const fade_t *fade);

// Whether the fade has finished.
bool fade_done(const fade_t *fade);

// Black over what's been drawn so far in the attached framebuffer, so that
// shown of it shows. All shown (1 or more), nothing is drawn.
void fade_cover(float shown);

#endif
