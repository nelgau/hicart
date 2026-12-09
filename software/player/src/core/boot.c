#include <libdragon.h>

#include <video.h>
#include <yuv.h>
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
// the wait for a Vine's first sound, and its first frame with it (DESIGN,
// "The audio queue"). libdragon gives whole buffers of 512 samples, 16 ms
// each: 80 ms is 5 of them.
#define AUDIO_QUEUE_MS 80

// Mixer channels; the player uses one (speaker.h).
#define MIXER_CHANNELS 8

void boot(void) {
    debug_init_emulog();
    debug_init_usblog();
    mem_probe("boot");

    dfs_init(DFS_DEFAULT_LOCATION);
    // The card is sealed in the cart: without it there's nothing to play.
    bool card_up = card_disk_mount();
    assertf(card_up, "boot: the SD card didn't come up");
    // The feed, from the card's list (DESIGN, "The feed: a list on the card").
    media_feed_load();

    rdpq_init();
    yuv_init();
    joypad_init();

    audio_init(AUDIO_HZ, AUDIO_INIT_LATENCY_MS(AUDIO_QUEUE_MS));
    mixer_init(MIXER_CHANNELS);
    // libdragon rounds the queue it's asked for to whole buffers, and the
    // mixer reslices them (DESIGN, "The audio queue": asking for 64 ms gets
    // 80). Checked here, so a rounding can't change it unseen.
    int queue_samples = audio_get_num_buffers() * audio_get_buffer_length();
    int queue_ms = (queue_samples * 1000 + audio_get_frequency() / 2) / audio_get_frequency();
    assertf(queue_ms == AUDIO_QUEUE_MS, "boot: the audio queue is %d ms (%d buffers of %d samples), not %d",
        queue_ms, audio_get_num_buffers(), audio_get_buffer_length(), AUDIO_QUEUE_MS);

    // The Vines' mixer channel: its buffers made now and kept, not the first
    // time a Vine plays, wherever the heap has room then (DESIGN, rule 5;
    // NOTES, "the heap across the egg"). Sized for the Vines' sound, mono
    // VADPCM that doesn't loop, by a file in that shape: the chime. (Its rate
    // doesn't matter: the mixer sizes a channel's buffers by the channel's
    // limit, the output's 32 kHz. A looping file would need 16 bytes more.)
    // The screens' channels are reserved in sound_init.
    wav64_t *like = wav64_load("rom:/chime.wav64", NULL);
    mixer_ch_reserve(SPEAKER_MIXER_CH, &like->wave);
    wav64_close(like);

    video_register_codec(&mpeg1_codec);
    video_register_codec(&h264_codec);
    mem_probe("subsystems");
}

void boot_display(void) {
    // Two framebuffers: the renderer asserts it (renderer_open).
    display_init(RESOLUTION_320x240, DEPTH_32_BPP, 2, GAMMA_NONE, FILTERS_RESAMPLE);
    mem_probe("display");

    tv_type_t tv = get_tv_type();
    debugf("TV: %s, %.3f Hz\n", tv == TV_PAL ? "PAL" : tv == TV_MPAL ? "MPAL" : "NTSC",
        vi_get_refresh_rate());
}
