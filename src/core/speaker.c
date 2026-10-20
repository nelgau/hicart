#include <libdragon.h>
#include <mixer.h>

#include "core/speaker.h"
#include "logging/av_log.h"

// See speaker.h. Every mixer call that can move the channel's position is
// bracketed for the A/V log (av_log_mix_begin/end).

static wav64_t *playing;        // the audio on the channel (NULL: none)

bool speaker_mix(void) {
    if (audio_get_queued_buffers() >= audio_get_num_buffers()) {
        return false;           // every buffer queued: nothing to mix
    }
    av_log_mix_begin();
    mixer_try_play();
    av_log_mix_end();
    return true;
}

void speaker_play(wav64_t *audio) {
    av_log_mix_begin();
    mixer_ch_stop(SPEAKER_MIXER_CH);
    mixer_ch_play(SPEAKER_MIXER_CH, &audio->wave);
    av_log_mix_end();
    playing = audio;
}

void speaker_stop(void) {
    mixer_ch_stop(SPEAKER_MIXER_CH);
    playing = NULL;
}

wav64_t *speaker_playing(void) {
    return playing;
}

double speaker_mixed(void) {
    if (!playing) {
        return 0;
    }
    return mixer_ch_get_pos(SPEAKER_MIXER_CH) / playing->wave.frequency;
}
