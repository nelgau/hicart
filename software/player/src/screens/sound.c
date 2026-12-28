#include <libdragon.h>
#include <wav64.h>
#include <mixer.h>

#include "screens/sound.h"

// See sound.h. The files are the cart's own (filesystem/, made from
// assets/sounds/ by the build).

static wav64_t *blip;
static wav64_t *chime;
static wav64_t *music;      // NULL while the title isn't up

// A length in milliseconds as a number of the mixer's output samples, which
// is what its volume ramps count in.
static int output_samples(int ms) {
    return ms * audio_get_frequency() / 1000;
}

void sound_init(void) {
    wav64_loadparms_t whole = { .streaming_mode = WAV64_STREAMING_NONE };
    blip = wav64_load("rom:/blip.wav64", &whole);
    chime = wav64_load("rom:/chime.wav64", &whole);

    mixer_ch_reserve_vadpcm(SOUND_MUSIC_CH, 1);   // the title's music: mono
    mixer_ch_reserve_vadpcm(SOUND_EGG_CH, 2);     // the egg's song: stereo (and SOUND_EGG_CH + 1)
    // The blip and the chime, held whole: only their decoder's state, made
    // now rather than the first time each plays, in the middle of a screen
    // (NOTES, 2026-12-27, "What the screens left behind").
    mixer_ch_reserve_vadpcm_resident(SOUND_EFFECTS_CH);
}

void sound_blip(void) {
    wav64_play(blip, SOUND_EFFECTS_CH);
}

void sound_chime(void) {
    wav64_play(chime, SOUND_EFFECTS_CH);
}

void sound_music_fade_in(int fade_in_ms) {
    music = wav64_load("rom:/title-loop.wav64", NULL);
    mixer_ch_set_vol(SOUND_MUSIC_CH, 0.0f, 0.0f);
    wav64_play(music, SOUND_MUSIC_CH);
    mixer_ch_set_vol_ramp(SOUND_MUSIC_CH, 1.0f, 1.0f, output_samples(fade_in_ms));
}

void sound_music_fade_out(int fade_out_ms) {
    mixer_ch_set_vol_ramp(SOUND_MUSIC_CH, 0.0f, 0.0f, output_samples(fade_out_ms));
}

// wav64_close stops the channel it plays on, then frees it.
void sound_music_close(void) {
    wav64_close(music);
    music = NULL;
}
