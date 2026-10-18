#ifndef __SPEAKER_H
#define __SPEAKER_H

#include <libdragon.h>
#include <wav64.h>

// The speaker: the one mixer channel the playing Vine's sound goes out on,
// and how much of that sound has been heard (DESIGN, "The Vine: the story"
// and "the clock"). The loop owns it; a Vine never knows a channel number.
//
// The sound plays once and loops by itself (it's started at frame 0's
// moment, never restarted): the Vine's clock is what the speaker has played,
// and the pictures follow it.

// The mixer channel, for the A/V log (av_log_init), which watches it.
#define SPEAKER_MIXER_CH        0

// Keep the audio buffers full. Only calls the mixer when a buffer is free
// (otherwise it would return at once); returns whether it did.
bool speaker_mix(void);

// Play sound from its start. It should loop by itself (the Vine sets that
// up: wav64_set_loop), and keeps playing until speaker_stop.
void speaker_play(wav64_t *sound);

// Stop the sound.
void speaker_stop(void);

// How much of the playing sound has been heard: its time in seconds within
// its loop, of the sample coming out of the audio interface now (what the
// mixer has mixed, minus what's still waiting in the audio interface's
// buffers). Negative before the sound's first sample comes out (the buffers
// mixed before it are still playing). Only while a sound is playing.
double speaker_heard(void);

// Samples (at the audio interface's rate) handed to the audio interface but
// not played yet: the rest of the buffer playing now and the buffers queued
// behind it. From the audio interface as read with interrupts off: the
// buffers queued (audio_get_queued_buffers, which counts the one playing),
// the bytes left in the one playing (its length register), and whether its
// interrupt is pending (a buffer that finished while interrupts were off is
// still counted as queued). Shared with the A/V log, which reads the same
// registers at each vblank. NOTES, 2026-10-17 afternoon, "the clock,
// measured and read", 2.
int speaker_unheard_samples(int queued, uint32_t ai_len_bytes, bool ai_interrupt_pending);

#endif
