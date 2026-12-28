#ifndef __FRAME_LOG_H
#define __FRAME_LOG_H

// Frame-timing log: records what the player did and when, in vblanks, so we
// can see how long each frame stayed on screen. Recording is cheap (one
// struct store); all analysis happens in frame_log_print_summary(), after
// playback.
//
// At 25 fps on a 60 Hz display the ideal is every frame held 2 or 3 vblanks
// (about 60% / 40%). A frame held 4+ is a visible stall.

// Start counting vblanks. Call once, before or after display_init: the
// handler is kept either way (libdragon's vi_init leaves the vblank
// handlers alone), and it counts while a display is open, the VI's
// interrupt on (in the tests, while the Vines' renderer is open).
void frame_log_init(void);

// The player started opening a clip, and later finished its pre-roll. When
// the clip's first frame is drawn (frame_log_show), one line says how long
// each took from the open: "pre-roll: ready X ms after open, frame 0 drawn
// Y ms after open".
void frame_log_opening(void);
void frame_log_ready(void);

// Events, recorded in the order they happen.
void frame_log_show(int frame_idx);                 // frame went on screen
void frame_log_skip(int frame_idx);                 // sync dropped a render
void frame_log_seek(int new_idx, int from_idx);     // sync jumped frames
void frame_log_loop(int from_idx);                  // video wrapped to frame 0
void frame_log_restart(void);                       // the Vine started over (player.h)

// Print the stalls (frames held 4+ vblanks), the totals and the histogram.
// The frame on screen while the Vine started over (stopped, rewound and
// pre-rolled) isn't in the histogram: its time includes the start-over. It
// gets a line of its own, "restart: ...". Uses printf, so call it once a
// console is up.
void frame_log_print_summary(void);

#endif
