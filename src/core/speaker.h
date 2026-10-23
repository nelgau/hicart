#ifndef __SPEAKER_H
#define __SPEAKER_H

#include <libdragon.h>
#include <wav64.h>

// The speaker: the one mixer channel the playing Vine's audio goes out on,
// and how far the mixer has written that audio (DESIGN, "The Vine: the
// story" and "the clock"). The loop owns it; a Vine never knows a channel
// number.
//
// The audio plays once and loops by itself (it's started at frame 0's
// moment, never restarted): the Vine's clock is that audio as heard, and
// the frames follow it. The speaker reports the mixed position as it is;
// how long until a sample mixed now is heard is libdragon's
// audio_get_output_latency, and the Vine's sync puts the two together.

// The mixer channel, for the A/V log (av_log_init), which watches it.
#define SPEAKER_MIXER_CH        0

// Keep the audio buffers full. Only calls the mixer when a buffer is free
// (otherwise it would return at once); returns whether it did.
bool speaker_mix(void);

// Play audio from its start, its first sample written wait seconds after
// where the mixer writes now: on that exact sample (the mixer starts the
// channel there, mixer_add_event, at most a sample late). It should loop by
// itself (the Vine sets that up: wav64_set_loop), and keeps playing until
// speaker_stop.
void speaker_play(wav64_t *audio, double wait);

// Fade the playing audio out to silence over duration_ms (DESIGN, "The
// front door", step 2: leaving the Vines); it keeps playing, silent, until
// speaker_stop. speaker_play starts the next audio at full volume.
void speaker_fade_out(int duration_ms);

// Stop the audio.
void speaker_stop(void);

// The audio playing, or NULL if none is.
wav64_t *speaker_playing(void);

// Where the mixer has written the playing audio up to: seconds within its
// loop (the channel's position over the audio's sample rate). It only moves
// in speaker_mix, and goes back when the mixer wraps the loop. 0 when
// nothing is playing, and before the first sample is written (the loop
// reads it every turn; a Vine that isn't playing ignores it).
double speaker_mixed(void);

#endif
