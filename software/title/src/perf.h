// Where each frame's time goes, measured on the console, for the log:
//
//   frames a second;
//   the RDP's busy share: how much of the time it spent drawing pixels;
//   the CPU's time a frame: our code and GL preparing the frame, without
//     the time spent waiting for a framebuffer (or for the frame-rate cap);
//   and that wait.
//
// If the RDP is near 100%, filling pixels is the limit. If the CPU's time
// is near the whole frame, it's the CPU (or GL, or the RSP behind it,
// which the CPU waits for when its queue is full). The RDP's counters mean
// little in an emulator: these are numbers for the cart.
#ifndef PERF_H
#define PERF_H

#include <stdint.h>

void perf_frame_begin(void);
void perf_wait_begin(void);
void perf_wait_end(void);
void perf_frame_end(void);

// Logs a line every `ms` milliseconds; `note` goes at its end.
void perf_report_every(uint32_t ms, const char *note);

// For the experiments (bench.c), which finish each frame before starting
// the next: the time from having a framebuffer to the frame being drawn,
// CPU, RSP and RDP together.
void perf_draw_begin(void);
void perf_draw_end(void);

// Forgets what's been measured so far, and starts again.
void perf_restart(void);

// Logs a line for what's been measured since perf_restart, `label` at its
// start: frames a second, the time to draw a frame, and the RDP's three
// counters, in milliseconds a frame.
void perf_report_now(const char *label);
// The CPU's time moving a wave's vertices (render_t3d.c, wave_move).
void perf_wave(uint64_t ticks, int vertices);

#endif
