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

// A channel's buffers, made now and kept (mixer_ch_reserve), sized for the
// largest waveform it will play: one like the file at like_path.
static void reserve_channel(int ch, const char *like_path) {
    wav64_t *like = wav64_load(like_path, NULL);
    mixer_ch_reserve(ch, &like->wave);
    wav64_close(like);
}

void sound_init(void) {
    wav64_loadparms_t whole = { .streaming_mode = WAV64_STREAMING_NONE };
    blip = wav64_load("rom:/blip.wav64", &whole);
    chime = wav64_load("rom:/chime.wav64", &whole);

    reserve_channel(SOUND_MUSIC_CH, "rom:/title-loop.wav64");     // mono, 32 kHz
    reserve_channel(SOUND_EGG_CH, "rom:/reserve-stereo.wav64");   // stereo, 32 kHz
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
