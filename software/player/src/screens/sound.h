#ifndef __SOUND_H
#define __SOUND_H

// The screens' sounds (VINES, "The front door", step 3): two effects on
// one mixer channel, the title's music on another, the egg's song on a pair
// of its own. The Vines keep channel 0 (vines/speaker.h). A sound keeps
// playing after the screen that played it returns: every screen's loop
// keeps the mixer fed (screens/screen.h), so its tail plays out under
// whichever screen is running.
//
// No channel ever changes its format: the egg's song is stereo, the title's
// music mono, and a channel moving between them has its buffers freed and
// made again, in the middle of the heap (NOTES, "the heap across the egg").

#define SOUND_EFFECTS_CH    1
#define SOUND_MUSIC_CH      2
#define SOUND_EGG_CH        4   // and 5: stereo VADPCM plays on two channels

// Load the effects, once (screens_init): whole and decoded in memory, so
// nothing reads the ROM while they play on into the Vines (the card's
// reads are the PI's). And reserve the music's and the egg's mixer
// channels: their buffers made now, for good (VINES, rule 5), not the
// first time each plays. The effects, whole in memory, need none.
void sound_init(void);

// The effects: the logo's blip, START's chime.
void sound_blip(void);
void sound_chime(void);

// The title's music: opened, and played from silence, rising to full over
// fade_in_ms; it loops by itself. It streams from the ROM, so it's only
// played while the title is up.
void sound_music_fade_in(int fade_in_ms);

// Fade the music out to silence over fade_out_ms; it plays on, silent,
// until sound_music_close.
void sound_music_fade_out(int fade_out_ms);

// Stop the music and close it: its memory back, before the Vines open.
void sound_music_close(void);

// A length in milliseconds as a number of the mixer's output samples, which
// is what its volume ramps count in: the music's fades, and the egg's song's.
// (The Vines' speaker has its own, vines/speaker.c: the screens use the
// Vines' machinery, never the other way round.)
int sound_output_samples(int ms);

#endif
