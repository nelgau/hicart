#include <stdio.h>
#include <libdragon.h>

#include "core/boot.h"
#include "core/media.h"
#include "core/player.h"
#include "sd/hi_stream.h"
#include "sd/sd_card.h"
#include "logging/frame_log.h"
#include "logging/av_log.h"
#include "logging/frame_budget.h"
#include "logging/mem_probe.h"

// The playback test (build/hicart-playback.z64 in ares, scripts/ares-test.sh;
// build/hicart-playback-cart.z64 on the cart): play the clip HI_PASSES
// times, the way the product plays it, then print what the logs collected:
// the frame log, the A/V log, the frame budget, the loader, memory, and what
// the card saw. DONE marks the end of the summary for ares-test.sh.

// How many times to play the clip. A build can pick another:
// make -f Makefile.libdragon playback HI_PASSES=<n>. The baselines in
// NOTES.md are for 10; make verify-smoke plays 2 (tests/baselines/).
#ifndef HI_PASSES
#define HI_PASSES 10
#endif

int main(void)
{
    boot();
    boot_display();
    frame_log_init();

    hi_video_play(HI_CLIP_PATH, HI_PASSES);

    display_close();
    console_init();

    frame_log_print_summary();
    av_log_print_summary();
    frame_budget_print_summary();
    hi_loader_stats_t ls = hi_loader_stats();
    printf("loader: %lu polls worked, %lu us each, %.2f ms total | %lu polls idle, %lu us each, %.2f ms total | %lu dropped, %lu abandoned\n",
        ls.loaded, ls.loaded ? (unsigned long)TICKS_TO_US(ls.loaded_ticks / ls.loaded) : 0UL, TICKS_TO_US(ls.loaded_ticks) / 1000.0,
        ls.idle, ls.idle ? (unsigned long)TICKS_TO_US(ls.idle_ticks / ls.idle) : 0UL, TICKS_TO_US(ls.idle_ticks) / 1000.0,
        ls.dropped, ls.abandoned);
    mem_probe_print();
    sd_report();

    printf("DONE\n");
}
