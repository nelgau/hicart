#ifndef __SPEAKER_H
#define __SPEAKER_H

#include <libdragon.h>
#include <wav64.h>

// The speaker: the one mixer channel the playing Vine's sound goes out on,
// and how far that sound has got (DESIGN, "The Vine: the story"). The loop
// owns it; a Vine never knows a channel number.
//
// Step 2: today's behavior. speaker_time is the position the mixer has
// mixed, not yet what's been heard (that's later: the heard clock).

// The mixer channel, for the A/V log (av_log_init), which watches it.
#define SPEAKER_MIXER_CH        0

// Keep the audio buffers full. Only calls the mixer when a buffer is free
// (otherwise it would return at once); returns whether it did.
bool speaker_mix(void);

// Play sound from its start (stopping whatever was playing).
void speaker_play(wav64_t *sound);

// Stop the sound.
void speaker_stop(void);

// How far the playing sound has got, in seconds of the sound, or negative
// if no sound is playing.
double speaker_time(void);

#endif
