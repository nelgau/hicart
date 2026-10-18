#include <stdio.h>
#include <libdragon.h>

#include <n64sys.h>
#include <video.h>
#include <video_sync.h>
#include <yuv.h>
#include <display.h>
#include <vi.h>
#include <wav64.h>
#include <mixer.h>
#include <graphics.h>
#include <rdpq.h>
#include <rdpq_attach.h>

#include "sd/sdhi.h"
#include "logging/frame_log.h"
#include "logging/av_log.h"
#include "logging/frame_budget.h"
#include "sd/hi_stream.h"
#include "core/player.h"
#include "logging/mem_probe.h"

#ifdef HI_FAKE_SD
#include "sd/sd_fake.h"
#endif

#ifdef HI_STREAM_TEST
#include "tests/stream_test.h"
#endif

#ifdef HI_TWO_DECODERS
#include "tests/two_decoders.h"
#endif

#ifdef HI_SYNC_TEST
#include "tests/sync_test.h"
#endif

// Where the media lives: on the SD card, for every build. The cart build
// reaches the card through the MCU; the fake-SD emulator build (-DHI_FAKE_SD)
// through a simulated card (src/sd/sd_fake.c). rom:/ is for the player's own
// assets.
#define HI_MEDIA_PREFIX "sdhi:/"

// The clip to play, by name in sdcard/ (without the extension). The build
// can pick another: make -f Makefile.libdragon fake HI_CLIP=<name>. The
// default is the hardest 30 fps clip, the benchmark: at 30 fps every frame
// should be held exactly 2 vblanks, so a frame held 3 is a late frame. The
// baselines in NOTES.md are for the default.
#ifndef HI_CLIP
#define HI_CLIP "2016-05-01.ixWOBgjwE76"
#endif

// Maximum target audio frequency.
//
// Needs to be 48 kHz if Opus audio compression is used.
// In this example, we are using VADPCM audio compression
// which means we can use the real frequency of the audio track.
#define AUDIO_HZ 32000.0f

int main(void)
{
    debug_init_emulog();
    debug_init_usblog();
    mem_probe("boot");

#ifdef HI_SYNC_TEST
    {
        // The sync-test ROM: the Vine's sync, which picks the frame on
        // screen, through made-up timings (tests/sync_test.c). Nothing else
        // needed.
        console_init();
        hi_sync_test();
        printf("DONE\n");
        return 0;
    }
#endif

    dfs_init(DFS_DEFAULT_LOCATION);
    sdhi_init();

    rdpq_init();
    yuv_init();
    joypad_init();

    audio_init(AUDIO_HZ, 4);
    mixer_init(8);

#ifdef HI_STREAM_TEST
    {
        // The stream-test ROM: check streams against FatFs instead of playing.
        console_init();
        const char *names[] = {
            "2013-06-21.huXPjbKqlra.m1v",
            "2013-06-21.huXPjbKqlra.wav64",
            "frag.bin",     // in 4 pieces on the card (make-stream-test-image.sh)
        };
        hi_stream_selftest(names, 3);
        sd_fake_report();
        printf("DONE\n");
        return 0;
    }
#endif

    video_register_codec(&mpeg1_codec);
    video_register_codec(&h264_codec);
    mem_probe("subsystems");

#ifdef HI_TWO_DECODERS
    {
        // The two-decoders ROM: two video decoders taking turns, checked
        // against each decoded alone, instead of playing.
        console_init();
        hi_two_decoders_test();
        sd_fake_report();
        printf("DONE\n");
        return 0;
    }
#endif

    display_init(RESOLUTION_320x240, DEPTH_32_BPP, 2, GAMMA_NONE, FILTERS_RESAMPLE);
    mem_probe("display");
    // Which console this is, so every log says (Alex's is PAL).
    tv_type_t tv = get_tv_type();
    debugf("TV: %s, %.3f Hz\n", tv == TV_PAL ? "PAL" : tv == TV_MPAL ? "MPAL" : "NTSC",
        vi_get_refresh_rate());

    frame_log_init();

    hi_video_play(HI_MEDIA_PREFIX HI_CLIP ".m1v");

    display_close();

    console_init();

    frame_log_print_summary();
    av_log_print_summary();
    frame_budget_print_summary();
    {
        hi_loader_stats_t ls = hi_loader_stats();
        printf("loader: %lu polls worked, %lu us each, %.2f ms total | %lu polls idle, %lu us each, %.2f ms total | %lu dropped, %lu abandoned\n",
            ls.loaded, ls.loaded ? (unsigned long)TICKS_TO_US(ls.loaded_ticks / ls.loaded) : 0UL, TICKS_TO_US(ls.loaded_ticks) / 1000.0,
            ls.idle, ls.idle ? (unsigned long)TICKS_TO_US(ls.idle_ticks / ls.idle) : 0UL, TICKS_TO_US(ls.idle_ticks) / 1000.0,
            ls.dropped, ls.abandoned);
    }
    mem_probe_print();

#ifdef HI_FAKE_SD
    sd_fake_report();
#endif

    // End marker for scripts/ares-test.sh: everything above is the summary.
    printf("DONE\n");
}
