#ifndef __FRAME_BUDGET_H
#define __FRAME_BUDGET_H

#include <stdbool.h>

// Frame budget: where the player loop's CPU time goes, frame by frame, so we
// know how much is left over for the loader and for decoding neighbors.
//
// The loop reports each step right after it: the time since the step before
// goes to that step's phase, so every tick lands somewhere. A step that
// found nothing to do (a poll with no work) isn't that phase's time: it goes
// to the loop's background, which is FB_OTHER, or FB_IDLE from the moment
// the loop runs out of work until the next frame is drawn. Timing is the CPU
// counter (TICKS_READ): RSP and RDP work runs alongside the CPU and isn't
// counted, except where the CPU waits for it. All analysis happens in
// frame_budget_print_summary().

typedef enum {
    FB_OTHER,   // the rest of the loop
    FB_NEXT,    // vine_advance: is a newer frame due?
    FB_AHEAD,   // vine_work: decoding ahead (after releasing what the RDP drew)
    FB_IDLE,    // free time: nothing to decode or load, until the next draw
    FB_BLIT,    // renderer_draw: queueing the frame's blit
    FB_AUDIO,   // speaker_mix: mixing the audio
    FB_LOAD,    // hi_loader_poll: bringing stream data in from the card
    FB_PHASES
} fb_phase_t;

// Start measuring, with FB_OTHER as the background. Call right before the
// loop.
void frame_budget_start(void);

// A step of the loop has just finished. The time since the last step goes
// to phase if the step worked, to the background if it found nothing to do.
void frame_budget_step(fb_phase_t phase, bool worked);

// The loop has run out of work: the background is FB_IDLE until the next
// frame is drawn.
void frame_budget_idle(void);

// A frame was just drawn: the time since the last step goes to FB_BLIT, the
// background is FB_OTHER again, and the frame's record closes.
void frame_budget_drawn(void);

// Print per-frame averages per phase, and how the free time (FB_IDLE) and
// the busy time (everything else) are spread. Uses printf.
void frame_budget_print_summary(void);

#endif
