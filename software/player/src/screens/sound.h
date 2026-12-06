#ifndef __SOUND_H
#define __SOUND_H

// The screens' sounds (DESIGN, "The front door", step 3): two effects on
// one mixer channel, the title's music on another. The Vines keep channel
// 0 (core/speaker.h). A sound keeps playing after the screen that played it
// returns: every screen's loop keeps the mixer fed (screens/screen.h), so
// its tail plays out under whichever screen is running.

#define SOUND_EFFECTS_CH    1
#define SOUND_MUSIC_CH      2

// Load the effects, once (screens_init): whole and decoded in memory, so
// nothing reads the ROM while they play on into the Vines (the card's
// reads are the PI's).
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

#endif
