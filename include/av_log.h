#ifndef __AV_LOG_H
#define __AV_LOG_H

#include <libdragon.h>

// A/V offset log: how far each picture is from the sound actually coming
// out when the picture appears (DESIGN item 6, "in the player").
//
// At every vblank, a handler checks which framebuffer the VI will scan out
// next (the one display.c just picked, vi_read(VI_ORIGIN)); when it holds a
// picture that wasn't on screen before, it records the picture's index and
// the audio as the N64 sees it then: the samples the mixer has mixed, and
// what's still waiting in the AI's buffers. Heard = mixed - still queued:
// the sample at the DAC. The offset is heard time minus the picture's time
// (index / fps): negative means the picture leads the sound.
//
// It sees what the console sees. It can't see delay after the DAC: ares's
// own audio output on the host, or a TV's processing.
//
// Recording is a few register reads per vblank; the analysis happens in
// av_log_print_summary(), after playback.

// Start watching: the clip's audio plays on mixer channel ch, its pictures
// at fps, its samples at wave_hz. Call after display_init, audio_init and
// mixer_init.
void av_log_init(int ch, float fps, int wave_hz);

// A picture (frame_idx) was drawn into fb and its show queued.
void av_log_drawn(int frame_idx, const surface_t *fb);

// Bracket the mixer calls that change the channel's position (a
// mixer_try_play with buffers to fill, starting or stopping the channel): a
// vblank that lands in between is skipped rather than counted half-done, and
// av_log_mix_end takes the position the vblank handler uses. A call with
// every buffer already queued mixes nothing and needn't be bracketed (the
// idle spin makes a million of those per run). If a buffer frees up between
// that check and the mixer's own, the position is a buffer stale (16 ms)
// until the next bracketed call.
void av_log_mix_begin(void);
void av_log_mix_end(void);

// Print the offsets: each pass's first picture (the start, then the
// seams), and the rest. Uses printf.
void av_log_print_summary(void);

#endif
