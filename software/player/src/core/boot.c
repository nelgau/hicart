#include <libdragon.h>

#include <video.h>
#include <display.h>
#include <vi.h>
#include <mixer.h>
#include <rdpq.h>

#include "core/boot.h"
#include "core/media.h"
#include "core/speaker.h"
#include "io/card_disk.h"
#include "logging/mem_probe.h"

// See boot.h.

// The audio interface's output rate. The Vines' audio is VADPCM, which the
// mixer resamples from each clip's own rate; Opus would need 48 kHz.
#define AUDIO_HZ 32000.0f

// The audio queue: how far ahead of what's heard the mixer writes, and so
// the wait for a Vine's first sound, and its first frame with it (VINES,
// "The audio queue"). libdragon gives whole buffers of 512 samples, 16 ms
// each: 80 ms is 5 of them.
#define AUDIO_QUEUE_MS 80

// Mixer channels; the player uses one (speaker.h).
#define MIXER_CHANNELS 8

// newlib's float printing (printf's %f), made now. newlib works in big
// numbers of its own ("Bigints") and keeps two things for good, made the
// first time a float needs them: a free list of Bigints, one list per
// size, and a chain of powers of five, which grows as bigger ones are
// needed. So the first time a log line needs more than any line before
// it, newlib makes it then, wherever the heap has room, and never gives
// it back. The Vines' logs print floats of every size, and a run's
// timings decided which line first needed more: a block kept for good,
// made inside a screen (VINES, rule 5; NOTES, 2026-12-27, "What the
// screens left behind").
//
// So both are made now. Printing the largest double and the smallest, to
// three places, grows the chain of powers of five as far as any double
// can need. Then the lists are filled through newlib's own functions for
// them: FLOAT_EACH of every size up to FLOAT_SIZES, made and handed
// straight back, since one float can need several at once. Tested by
// printing 20,000 random floats, 0.0001 to 100 billion, in the player's
// formats (%.0f to %.3f, %+.1f), right after boot: nothing was made. Either
// half alone wasn't enough.
struct _reent;
struct _Bigint;
struct _Bigint *_Balloc(struct _reent *r, int k);       // a Bigint of 2^k words
void _Bfree(struct _reent *r, struct _Bigint *v);       // back onto its list

#define FLOAT_SIZES 5       // k from 0 to 4: up to 16 words, 512 bits
#define FLOAT_EACH  8

static void make_float_printing(void) {
    char text[400];
    snprintf(text, sizeof text, "%.3f %.3f", 1.7976931348623157e308, 2.2250738585072014e-308);

    struct _Bigint *made[FLOAT_SIZES][FLOAT_EACH];
    for (int k = 0; k < FLOAT_SIZES; k++) {
        for (int i = 0; i < FLOAT_EACH; i++) {
            made[k][i] = _Balloc(_REENT, k);
            assertf(made[k][i], "boot: no memory for newlib's float printing");
        }
    }
    for (int k = 0; k < FLOAT_SIZES; k++) {
        for (int i = 0; i < FLOAT_EACH; i++) {
            _Bfree(_REENT, made[k][i]);
        }
    }
}

void boot(void) {
    debug_init_emulog();
    debug_init_usblog();
    mem_probe("boot");

    dfs_init(DFS_DEFAULT_LOCATION);
    // The card is sealed in the cart: without it there's nothing to play.
    bool card_up = card_disk_mount();
    assertf(card_up, "boot: the SD card didn't come up");
    // The feed, from the card's list (VINES, "The feed: a list on the card").
    media_feed_load();

    rdpq_init();
    // Not YUV: the renderer opens it and closes it with the Vines
    // (renderer_open), so its buffer goes with them (NOTES, 2026-12-27,
    // "What the screens left behind").
    joypad_init();

    audio_init(AUDIO_HZ, AUDIO_INIT_LATENCY_MS(AUDIO_QUEUE_MS));
    mixer_init(MIXER_CHANNELS);
    // libdragon rounds the queue it's asked for to whole buffers, and the
    // mixer reslices them (VINES, "The audio queue": asking for 64 ms gets
    // 80). Checked here, so a rounding can't change it unseen.
    int queue_samples = audio_get_num_buffers() * audio_get_buffer_length();
    int queue_ms = (queue_samples * 1000 + audio_get_frequency() / 2) / audio_get_frequency();
    assertf(queue_ms == AUDIO_QUEUE_MS, "boot: the audio queue is %d ms (%d buffers of %d samples), not %d",
        queue_ms, audio_get_num_buffers(), audio_get_buffer_length(), AUDIO_QUEUE_MS);

    // The Vines' mixer channel: its buffers made now and kept, not the first
    // time a Vine plays, wherever the heap has room then (VINES, rule 5;
    // NOTES, "the heap across the egg"). The Vines' sound is mono VADPCM
    // (cards/scripts/vine-sound.py), at up to the output's 32 kHz. The
    // screens' channels are reserved in sound_init.
    mixer_ch_reserve_vadpcm(SPEAKER_MIXER_CH, 1);

    video_register_codec(&mpeg1_codec);
    video_register_codec(&h264_codec);
    make_float_printing();
    mem_probe("subsystems");

    tv_type_t tv = get_tv_type();
    debugf("TV: %s, %.3f Hz\n", tv == TV_PAL ? "PAL" : tv == TV_MPAL ? "MPAL" : "NTSC",
        vi_get_refresh_rate());
}

void boot_display(void) {
    // The same display the Vines' screen opens (screens/screen.c,
    // screen_open). Two framebuffers: the renderer asserts it
    // (renderer_open).
    display_init(RESOLUTION_320x240, DEPTH_32_BPP, 2, GAMMA_NONE, FILTERS_RESAMPLE);
    mem_probe("display");
}
