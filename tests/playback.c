#include <stdio.h>
#include <string.h>
#include <libdragon.h>

#include "core/boot.h"
#include "core/media.h"
#include "core/player.h"
#include "stream/hi_stream.h"
#include "io/io.h"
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

// The test's answer to the player's question (player.h), asked every turn:
// only the new frames count. Keep
// playing until HI_PASSES passes have played, then stop as the next one
// begins, before its first frame is drawn. At each pass after
// the first, the frame log marks the loop (after the frame before, the last
// of the pass that ended) and memory is checked.
typedef struct {
    int passes_begun;       // passes begun so far
    int index_before;       // the frame before this one
} playback_t;

static player_next_t play_the_passes(void *ctx, player_event_t event)
{
    playback_t *playback = ctx;
    if (!(event.kinds & PLAYER_NEW_FRAME)) {
        return PLAYER_KEEP_PLAYING;
    }

    if (event.kinds & PLAYER_PASS_BEGAN) {
        if (playback->passes_begun > 0) {
            frame_log_loop(playback->index_before);
            mem_probe("playing");
        }
        if (playback->passes_begun == HI_PASSES) {
            return PLAYER_STOP;
        }
        playback->passes_begun++;
    }

    playback->index_before = event.frame_index;
    return PLAYER_KEEP_PLAYING;
}

int main(void)
{
    boot();
    boot_display();
    frame_log_init();

    playback_t playback = { .passes_begun = 0, .index_before = 0 };
    // The clip plays where it is in the feed, as the product would play it:
    // its neighbors in their decks, getting ready meanwhile.
    int start = 0;
    while (start < hi_media_feed_count && strcmp(hi_media_feed[start], HI_CLIP_PATH) != 0) {
        start++;
    }
    assertf(start < hi_media_feed_count, "playback: %s isn't in the feed", HI_CLIP_PATH);
    player_parms_t parms = {
        .clips = hi_media_feed,
        .count = hi_media_feed_count,
        .start = start,
        .callback = play_the_passes,
        .ctx = &playback,
    };
    player_play(&parms);

    display_close();
    console_init();

    frame_log_print_summary();
    av_log_print_summary();
    frame_budget_print_summary();
    io_stats_t io = io_stats();
    printf("io: %lu cancels waited for a copy, %lu us in all\n",
        io.cancel_waits, (unsigned long)TICKS_TO_US(io.cancel_wait_ticks));
    mem_probe_print();
    sd_report();

    printf("DONE\n");
}
