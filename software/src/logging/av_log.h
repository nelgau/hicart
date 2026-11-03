#ifndef __AV_LOG_H
#define __AV_LOG_H

#include <libdragon.h>

// A/V offset log: how far each frame is from the audio actually coming
// out when the frame appears (DESIGN item 6, "in the player").
//
// At every vblank, a handler checks which framebuffer the VI will scan out
// next (the one display.c just picked, vi_read(VI_ORIGIN)); when it holds a
// frame that wasn't on screen before, it records the frame's index and
// the audio as the N64 sees it then: the samples the mixer has mixed, and
// the audio output's latency (audio_get_output_latency). Heard = mixed -
// latency x the audio's rate: the sample at the DAC. The offset is heard
// time minus the frame's time (index / fps): negative means the frame
// leads the audio.
//
// It sees what the console sees. It can't see delay after the DAC: ares's
// own audio output on the host, or a TV's processing.
//
// The audio loops by itself (speaker.h), so heard time is taken within the
// loop, and an offset is the frame's distance from the audio the short
// way round the loop: a frame at the end of a pass and the audio just past
// the wrap are a few milliseconds apart, not a loop.
//
// Recording is a few register reads per vblank; the analysis happens in
// av_log_print_summary(), after playback.

// Start watching mixer channel ch, where the clip's audio plays. Call after
// display_init, audio_init and mixer_init.
void av_log_init(int ch);

// Stop watching: the vblank handler av_log_init installed is removed (the
// VI takes only four; DESIGN, "The front door: the shape": the player is
// entered again and again). What was recorded stays, for the summary.
void av_log_close(void);

// The clip whose audio starts now: its frames at fps, its samples at wave_hz,
// looping every loop_samples (for av_log_print_summary). Each time it starts,
// at its open and after a restart: the same numbers.
void av_log_clip(float fps, int wave_hz, int loop_samples);

// A frame (frame_idx) was drawn into fb and its show queued.
void av_log_drawn(int frame_idx, const surface_t *fb);

// Bracket every mixer call that can change the channel's position
// (mixer_try_play, starting or stopping the channel): a vblank that lands in
// between is skipped rather than counted half-done, and av_log_mix_end takes
// the position the vblank handler uses. The player only calls mixer_try_play
// when a buffer is free (otherwise it would return at once), so every call
// that mixes is bracketed and idle spinning costs nothing here.
void av_log_mix_begin(void);
void av_log_mix_end(void);

// The Vine started over (player.h): its audio stopped and played again from
// the start. The next frame drawn begins a new run: the heard clock's
// self-check doesn't step across it, and the frame on screen meanwhile isn't
// counted in how long frames stayed up.
void av_log_restart(void);

// Print the offsets: each pass's first frame (the start, then the
// seams), and the rest; then how long frames stayed on screen (the first
// ones, the last of each pass, and all). Uses printf.
void av_log_print_summary(void);

#endif
