#include <libdragon.h>

#include <video.h>
#include <yuv.h>
#include <display.h>
#include <vi.h>
#include <mixer.h>
#include <rdpq.h>

#include "core/boot.h"
#include "io/card_disk.h"
#include "logging/mem_probe.h"

// See boot.h.

// The audio interface's output rate. The Vines' audio is VADPCM, which the
// mixer resamples from each clip's own rate; Opus would need 48 kHz.
#define AUDIO_HZ 32000.0f

// Audio buffers in the audio interface's queue, mixed ahead of what's heard.
#define AUDIO_BUFFERS 4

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

    rdpq_init();
    yuv_init();
    joypad_init();

    audio_init(AUDIO_HZ, AUDIO_BUFFERS);
    mixer_init(MIXER_CHANNELS);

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
