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
// The sound loops by itself (speaker.h), so heard time is taken within the
// loop, and an offset is the picture's distance from the sound the short
// way round the loop: a picture at the end of a pass and the sound just past
// the wrap are a few milliseconds apart, not a loop.
//
// Recording is a few register reads per vblank; the analysis happens in
// av_log_print_summary(), after playback.

// Start watching: the clip's audio plays on mixer channel ch, its pictures
// at fps, its samples at wave_hz, looping every loop_samples. Call after
// display_init, audio_init and mixer_init.
void av_log_init(int ch, float fps, int wave_hz, int loop_samples);

// A picture (frame_idx) was drawn into fb and its show queued.
void av_log_drawn(int frame_idx, const surface_t *fb);

// Bracket every mixer call that can change the channel's position
// (mixer_try_play, starting or stopping the channel): a vblank that lands in
// between is skipped rather than counted half-done, and av_log_mix_end takes
// the position the vblank handler uses. The player only calls mixer_try_play
// when a buffer is free (otherwise it would return at once), so every call
// that mixes is bracketed and idle spinning costs nothing here.
void av_log_mix_begin(void);
void av_log_mix_end(void);

// Print the offsets: each pass's first picture (the start, then the
// seams), and the rest; then how long pictures stayed on screen (the first
// ones, the last of each pass, and all). Uses printf.
void av_log_print_summary(void);

#endif
