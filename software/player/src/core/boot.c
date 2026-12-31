#include <libdragon.h>

#include <video.h>
#include <display.h>
#include <vi.h>
#include <mixer.h>
#include <rdpq.h>

#include "core/boot.h"
#include "core/seed.h"
#include "vines/media.h"
#include "vines/speaker.h"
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

#ifdef HI_RI_AUTO
// An experiment (NOTES, "the RI's current is the difference"), not the
// fix: the RI's drive current switched to the automatic mode, as
// Nintendo's IPL3 leaves it, before anything moves much data through
// RDRAM. libdragon's IPL3 sets it by hand, at 0x20; the -09 console's RAM
// flips bits under the RDP at that setting and not at this one. The same
// steps as the IPLs: the value, a wait, the load.
static void ri_current_auto(void) {
    volatile uint32_t *ri_config = (volatile uint32_t *)0xA4700004;
    volatile uint32_t *ri_current_load = (volatile uint32_t *)0xA4700008;
    disable_interrupts();
    *ri_config = 0x40;
    wait_ticks(TICKS_FROM_US(1000));
    *ri_current_load = 0;
    wait_ticks(TICKS_FROM_US(100));
    enable_interrupts();
}
#endif

void boot(void) {
#ifdef HI_RI_AUTO
    ri_current_auto();
#endif
    debug_init_emulog();
    debug_init_usblog();
#ifdef HI_RI_AUTO
    debugf("boot: the RI's current set to automatic (HI_RI_AUTO), RI_CONFIG reads %08lx\n",
        *(volatile uint32_t *)0xA4700004);
#endif
    mem_probe("boot");

    dfs_init(DFS_DEFAULT_LOCATION);
    // The card is sealed in the cart: without it there's nothing to play.
    bool card_up = card_disk_mount();
    assertf(card_up, "boot: the SD card didn't come up");
    // The feed, from the card's list (VINES, "The feed: a list on the card").
    media_feed_load();
    // The launch's seed, from the cart's MCU, once (core/seed.h).
    seed_ask();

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
    mem_probe("subsystems");

    tv_type_t tv = get_tv_type();
    debugf("TV: %s, %.3f Hz\n", tv == TV_PAL ? "PAL" : tv == TV_MPAL ? "MPAL" : "NTSC",
        vi_get_refresh_rate());
}
