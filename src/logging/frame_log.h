#ifndef __FRAME_LOG_H
#define __FRAME_LOG_H

// Frame-timing log: records what the player did and when, in vblanks, so we
// can see how long each frame stayed on screen. Recording is cheap (one
// struct store); all analysis happens in frame_log_print_summary(), after
// playback.
//
// At 25 fps on a 60 Hz display the ideal is every frame held 2 or 3 vblanks
// (about 60% / 40%). A frame held 4+ is a visible stall.

// Start counting vblanks. Call once, after display_init().
void frame_log_init(void);

// Events, recorded in the order they happen.
void frame_log_show(int frame_idx);                 // frame went on screen
void frame_log_skip(int frame_idx);                 // sync dropped a render
void frame_log_seek(int new_idx, int from_idx);     // sync jumped frames
void frame_log_loop(int from_idx);                  // video wrapped to frame 0

// Print the stalls (frames held 4+ vblanks), the totals and the histogram.
// Uses printf, so call it once a console is up.
void frame_log_print_summary(void);

#endif
