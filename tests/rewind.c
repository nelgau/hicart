#include <stdio.h>
#include <string.h>
#include <libdragon.h>

#include "core/boot.h"
#include "core/media.h"
#include "core/player.h"
#include "logging/frame_log.h"
#include "logging/av_log.h"
#include "logging/mem_probe.h"

// The rewind test (build/hicart-rewind.z64 in ares, built with the frame
// hash): the clip played, started over, and played again, the way the
// player starts a Vine over (PLAYER_RESTART, player.h). Three runs of the
// clip from its start:
//
//   1. a whole pass, then a restart as the next pass begins;
//   2. part of a pass, then a restart in the middle of the clip, where the
//      decoder and both streams are far from the start;
//   3. a whole pass again, then a stop as the next pass begins.
//
// What shows that starting over works: the frame hash prints a line per run
// (frame_hash.h), and runs 1 and 3 take the same frames; memory is the same
// across each restart (the REWIND lines); and the frame log holds no frame 3
// vblanks or more (the frame on screen while the Vine starts over is counted
// apart, "restart: ...").

// Where run 2 starts over: the middle of the hard clip's ~94 frames.
#define RESTART_MID_FRAME   47

#define RESTARTS            2

typedef struct {
    int run;                // the run playing: 1, 2 or 3
    int passes_begun;       // passes begun in this run (a run's first frame begins one)
    bool restarting;        // a restart was asked for; the next run hasn't begun

    // Memory when each restart was asked for, and when the next run's first
    // frame came due. Starting over allocates and frees nothing.
    heap_stats_t before[RESTARTS], after[RESTARTS];
} rewind_test_t;

static void print_memory(int restart, const heap_stats_t *before, const heap_stats_t *after)
{
    bool same = before->used == after->used && before->free == after->free &&
        before->fragmented == after->fragmented;
    printf("REWIND memory across restart %d: used %d KB, free %d KB, top chunk %d KB: %s\n",
        restart, after->used / 1024, after->free / 1024, (after->free - after->fragmented) / 1024,
        same ? "the same" : "DIFFERENT");
}

// The test's answer to the player's question (player.h), asked every turn:
// only the new frames count.
static player_next_t three_runs(void *ctx, player_event_t event)
{
    rewind_test_t *test = ctx;
    if (!(event.kinds & PLAYER_NEW_FRAME)) {
        return PLAYER_KEEP_PLAYING;
    }
    bool pass_began = event.kinds & PLAYER_PASS_BEGAN;

    // The first frame after a restart begins the next run.
    if (test->restarting) {
        assertf(pass_began && event.frame_index == 0,
            "rewind test: run %d began at f%d, not at a pass's first frame", test->run + 1, event.frame_index);
        sys_get_heap_stats(&test->after[test->run - 1]);
        test->run++;
        test->passes_begun = 1;
        test->restarting = false;
        return PLAYER_KEEP_PLAYING;
    }

    if (pass_began) {
        test->passes_begun++;
    }
    bool whole_pass_played = pass_began && test->passes_begun == 2;
    bool mid_clip = test->run == 2 && event.frame_index >= RESTART_MID_FRAME;

    if (test->run == 3 && whole_pass_played) {
        return PLAYER_STOP;
    }
    if ((test->run == 1 && whole_pass_played) || mid_clip) {
        sys_get_heap_stats(&test->before[test->run - 1]);
        test->restarting = true;
        return PLAYER_RESTART;
    }
    return PLAYER_KEEP_PLAYING;
}

int main(void)
{
    boot();
    boot_display();
    frame_log_init();

    rewind_test_t test = { .run = 1 };
    // The clip plays where it is in the feed, its neighbors getting ready
    // meanwhile, as the product plays it.
    int start = 0;
    while (start < hi_media_feed_count && strcmp(hi_media_feed[start], HI_CLIP_PATH) != 0) {
        start++;
    }
    assertf(start < hi_media_feed_count, "rewind: %s isn't in the feed", HI_CLIP_PATH);
    player_parms_t parms = {
        .clips = hi_media_feed,
        .count = hi_media_feed_count,
        .start = start,
        .callback = three_runs,
        .ctx = &test,
    };
    player_play(&parms);

    display_close();
    console_init();

    frame_log_print_summary();
    av_log_print_summary();
    mem_probe_print();
    for (int i = 0; i < RESTARTS && i < test.run - 1; i++) {
        print_memory(i + 1, &test.before[i], &test.after[i]);
    }
    printf("REWIND runs played: %d\n", test.run);
    printf("DONE\n");
}
