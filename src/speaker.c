#include <libdragon.h>
#include <mixer.h>

#include "speaker.h"
#include "av_log.h"

// See speaker.h. Every mixer call that can move the channel's position is
// bracketed for the A/V log (av_log_mix_begin/end).

// The audio interface's registers (libdragon's audio.c keeps its own
// pointer private).
#define AI_LEN_REG      ((volatile uint32_t *)0xA4500004)   // bytes left in the current buffer
#define AI_STATUS_REG   ((volatile uint32_t *)0xA450000C)
#define MI_INTR_REG     ((volatile uint32_t *)0xA4300008)
#define MI_INTR_AI      (1 << 2)

static wav64_t *playing;        // the sound on the channel (NULL: none)
static double last_mixed;       // the channel's position after the last mix
static bool looped;             // the mixer has gone round the sound's loop at least once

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

void speaker_play(wav64_t *sound) {
    av_log_mix_begin();
    mixer_ch_stop(SPEAKER_MIXER_CH);
    mixer_ch_play(SPEAKER_MIXER_CH, &sound->wave);
    av_log_mix_end();
    playing = sound;
    last_mixed = 0;
    looped = false;
}

void speaker_stop(void) {
    mixer_ch_stop(SPEAKER_MIXER_CH);
    playing = NULL;
}

int speaker_unheard_samples(int queued, uint32_t ai_len_bytes, bool ai_interrupt_pending) {
    int buf_len = audio_get_buffer_length();
    // The buffer playing is counted in queued; so is one finished but not
    // yet processed (its interrupt pending). An AI interrupt is taken within
    // microseconds, so a pending one means the next buffer has only just
    // started: only then is it the finished one's (in ares, about one read
    // in a thousand also shows it pending with the buffer nearly done; that
    // one isn't).
    bool just_switched = ai_interrupt_pending && ai_len_bytes >= (uint32_t)buf_len * 2;
    int playing_or_done = 1 + just_switched;
    if (queued < playing_or_done) {
        return 0;
    }
    return (queued - playing_or_done) * buf_len + ai_len_bytes / 4;
}

double speaker_heard(void) {
    assertf(playing, "speaker: nothing playing");
    // With interrupts off, so the audio interface's handler doesn't move the
    // queue between the reads. Status first: in ares, reading it brings the
    // audio interface up to date with the CPU, so the length read right after
    // is current.
    disable_interrupts();
    (void)*AI_STATUS_REG;
    uint32_t len = *AI_LEN_REG & 0x3FFFF;
    int queued = audio_get_queued_buffers();
    bool pending = *MI_INTR_REG & MI_INTR_AI;
    enable_interrupts();

    // The mixer only moves the position inside speaker_mix, on this thread,
    // so it matches the registers just read.
    float wave_hz = playing->wave.frequency;
    double unheard = speaker_unheard_samples(queued, len, pending) * wave_hz / audio_get_frequency();
    double heard = mixer_ch_get_pos(SPEAKER_MIXER_CH) - unheard;
    if (heard < 0 && looped) {
        heard += playing->wave.loop_len;    // the previous pass's last samples, still coming out
    }
    return heard / wave_hz;
}
