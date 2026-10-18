#include <libdragon.h>
#include <mixer.h>

#include "speaker.h"
#include "av_log.h"

// See speaker.h. Every mixer call that can move the channel's position is
// bracketed for the A/V log (av_log_mix_begin/end).

static wav64_t *playing;        // the sound on the channel (NULL: none yet)

bool speaker_mix(void) {
    if (audio_get_queued_buffers() >= audio_get_num_buffers()) {
        return false;           // every buffer queued: nothing to mix
    }
    av_log_mix_begin();
    mixer_try_play();
    av_log_mix_end();
    return true;
}

void speaker_play(wav64_t *sound) {
    av_log_mix_begin();
    mixer_ch_stop(SPEAKER_MIXER_CH);
    mixer_ch_play(SPEAKER_MIXER_CH, &sound->wave);
    av_log_mix_end();
    playing = sound;
}

void speaker_stop(void) {
    mixer_ch_stop(SPEAKER_MIXER_CH);
    playing = NULL;
}

double speaker_time(void) {
    if (!playing || !mixer_ch_playing(SPEAKER_MIXER_CH)) {
        return -1;
    }
    return mixer_ch_get_pos(SPEAKER_MIXER_CH) / (double)playing->wave.frequency;
}
