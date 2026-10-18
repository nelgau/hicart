#include <libdragon.h>
#include <mixer.h>

#include "speaker.h"
#include "av_log.h"

// See speaker.h. Every mixer call that can move the channel's position is
// bracketed for the A/V log (av_log_mix_begin/end).

static wav64_t *playing;        // the audio on the channel (NULL: none)
static double last_mixed;       // the channel's position after the last mix
static bool looped;             // the mixer has gone round the audio's loop at least once

bool speaker_mix(void) {
    if (audio_get_queued_buffers() >= audio_get_num_buffers()) {
        return false;           // every buffer queued: nothing to mix
    }
    av_log_mix_begin();
    mixer_try_play();
    av_log_mix_end();
    if (playing) {
        // One mix fills at most the free buffers (a few hundred ms), far less
        // than a loop: the position going down means it went round.
        double mixed = mixer_ch_get_pos(SPEAKER_MIXER_CH);
        if (mixed < last_mixed) {
            looped = true;
        }
        last_mixed = mixed;
    }
    return true;
}

void speaker_play(wav64_t *audio) {
    av_log_mix_begin();
    mixer_ch_stop(SPEAKER_MIXER_CH);
    mixer_ch_play(SPEAKER_MIXER_CH, &audio->wave);
    av_log_mix_end();
    playing = audio;
    last_mixed = 0;
    looped = false;
}

void speaker_stop(void) {
    mixer_ch_stop(SPEAKER_MIXER_CH);
    playing = NULL;
}

double speaker_heard(void) {
    assertf(playing, "speaker: nothing playing");
    // The mixer only moves the position inside speaker_mix, on this thread,
    // so it matches what the audio interface hasn't played yet, read now.
    float wave_hz = playing->wave.frequency;
    double unheard = audio_get_unplayed_samples() * wave_hz / audio_get_frequency();
    double heard = mixer_ch_get_pos(SPEAKER_MIXER_CH) - unheard;
    if (heard < 0 && looped) {
        heard += playing->wave.loop_len;    // the previous pass's last samples, still coming out
    }
    return heard / wave_hz;
}
