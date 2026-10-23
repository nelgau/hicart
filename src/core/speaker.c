#include <libdragon.h>
#include <mixer.h>

#include "core/speaker.h"
#include "logging/av_log.h"

// See speaker.h. Every mixer call that can move the channel's position is
// bracketed for the A/V log (av_log_mix_begin/end).

static wav64_t *playing;        // the audio on the channel (NULL: none)
static bool started;            // its first sample has been written
static bool faded;              // faded out (speaker_fade_out): what plays starts silent

// TEMP probe (audio latency, not to commit): how close the AI queue comes
// to running dry, and the longest time between two calls, since the queue
// was first full.
static bool probe_full_once;
static int probe_min_queued = 1000;
static uint64_t probe_last_us, probe_max_gap_us;

void speaker_probe_print(const char *where) {
    printf("PROBE %s: queue min %d of %d buffers (%d samples each, %.1f ms each); longest between mixes %.1f ms\n",
        where, probe_min_queued, audio_get_num_buffers(), audio_get_buffer_length(),
        1000.0 * audio_get_buffer_length() / audio_get_frequency(), probe_max_gap_us / 1000.0);
    probe_min_queued = 1000;
    probe_max_gap_us = 0;
}

bool speaker_mix(void) {
    int queued = audio_get_queued_buffers();
    uint64_t now = get_ticks_us();
    if (probe_full_once) {
        if (queued < probe_min_queued) probe_min_queued = queued;
        if (now - probe_last_us > probe_max_gap_us) probe_max_gap_us = now - probe_last_us;
    }
    probe_last_us = now;
    if (queued >= audio_get_num_buffers()) {
        probe_full_once = true;
        return false;           // every buffer queued: nothing to mix
    }
    av_log_mix_begin();
    mixer_try_play();
    av_log_mix_end();
    return true;
}

// The mixer reached the first sample's place (speaker_play): the channel
// starts there. Runs inside the mixing (speaker_mix), once.
static int start_on_this_sample(void *ctx) {
    wav64_t *audio = ctx;
    float volume = faded ? 0.0f : 1.0f;
    mixer_ch_set_vol(SPEAKER_MIXER_CH, volume, volume);
    mixer_ch_play(SPEAKER_MIXER_CH, &audio->wave);
    started = true;
    return 0;
}

void speaker_play(wav64_t *audio, double wait) {
    speaker_stop();
    int64_t samples = (int64_t)(wait * audio_get_frequency() + 0.5);
    mixer_add_event(samples > 0 ? samples : 0, start_on_this_sample, audio);
    playing = audio;
}

void speaker_fade_out(int duration_ms) {
    int samples = duration_ms * audio_get_frequency() / 1000;
    mixer_ch_set_vol_ramp(SPEAKER_MIXER_CH, 0.0f, 0.0f, samples);
    faded = true;
}

void speaker_full_volume(void) {
    faded = false;
}

void speaker_stop(void) {
    if (playing && !started) {
        mixer_remove_event(start_on_this_sample, playing);
    }
    av_log_mix_begin();
    mixer_ch_stop(SPEAKER_MIXER_CH);
    av_log_mix_end();
    playing = NULL;
    started = false;
}

wav64_t *speaker_playing(void) {
    return playing;
}

double speaker_mixed(void) {
    if (!playing || !started) {
        return 0;
    }
    return mixer_ch_get_pos(SPEAKER_MIXER_CH) / playing->wave.frequency;
}
