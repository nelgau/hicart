#ifndef __FRAME_BUDGET_H
#define __FRAME_BUDGET_H

// Frame budget: where the player loop's CPU time goes, frame by frame, so we
// know how much is left over for the loader and for decoding neighbors.
//
// The loop is always in exactly one phase; frame_budget_enter() switches
// phases and charges the time since the last switch to the old one, so every
// tick lands somewhere. Timing is the CPU counter (TICKS_READ): RSP and RDP
// work runs alongside the CPU and isn't counted, except where the CPU waits
// for it. All analysis happens in frame_budget_print_summary().

typedef enum {
    FB_OTHER,   // the rest of the loop (sync, bookkeeping)
    FB_NEXT,    // video_next_frame: getting the frame to show
    FB_AHEAD,   // video_poll while waiting for a framebuffer: decoding ahead
    FB_IDLE,    // waiting for a framebuffer with nothing to decode or load
    FB_BLIT,    // queueing the YUV blit and showing the framebuffer
    FB_AUDIO,   // mixer_try_play and restarting the audio
    FB_LOAD,    // hi_loader_poll: bringing stream data in from the card
    FB_PHASES
} fb_phase_t;

// Start measuring (in FB_OTHER). Call right before the loop.
void frame_budget_start(void);

// Switch to phase; returns the phase we were in, to come back to it.
fb_phase_t frame_budget_enter(fb_phase_t phase);

// Rename the phase we're in, without charging anything: the time since the
// last switch goes to phase instead. For work that turned out to be no work
// (a poll that found nothing): it's charged to whatever phase we came from.
void frame_budget_relabel(fb_phase_t phase);

// A frame went on screen: close its record (everything since the last one).
void frame_budget_frame(void);

// Print per-frame averages per phase, and how the free time (FB_IDLE) and
// the busy time (everything else) are spread. Uses printf.
void frame_budget_print_summary(void);

#endif
