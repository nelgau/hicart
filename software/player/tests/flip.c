#include <stdio.h>
#include <libdragon.h>

#include "core/boot.h"
#include "core/media.h"
#include "core/player.h"
#include "logging/frame_log.h"
#include "logging/av_log.h"
#include "logging/mem_probe.h"
#include "alloc_count.h"

// The flip test (build/hicart-flip.z64, make ares-test-flip): the crash cut
// (DESIGN, "The crash cut"), played by a script instead of a thumb. The feed
// is every Vine on the card, from the first; each Vine plays FLIP_AT frames,
// then the script presses: back once, round the feed's start to its last
// Vine, and next again, round its end to the first; next twice more, back
// once; then a burst, three presses on three turns in a row (hammering: the
// last lands on a Vine that only began loading at the press before); then
// next once more, and that Vine plays FLIP_AT frames and the test stops.
//
// What shows that flipping works: after each press the next new frame is
// the new Vine's frame 0, at its position (a press in the burst is followed
// by the next press instead); the time from each press to that frame 0 (the
// "flip:" lines: timing, not facts); the heap asked for the same at every
// press from the same Vine (its decks hold the same three Vines then: it
// and its neighbors; Vines differ in what their audio allocates, so presses
// from different Vines can't be compared): what's asked, counted by
// tests/alloc_count.h, not the allocator's totals, which move by a few
// bytes with where it puts the same blocks (11-03; the totals are printed
// beside, as a record); and the frame log's holds (the frame on screen
// across a flip is counted apart, as a restart).
// Prints FLIP lines, then FLIP TEST PASSED or FAILED, the logs' summaries,
// and DONE.

#define FLIP_AT         20          // frames each Vine plays before the press
#define FLIP_SLOW_MS    1000        // a flip slower than this fails

typedef struct {
    player_next_t press;
    bool at_once;           // on the turn after the press before, not after FLIP_AT frames
} press_t;

static const press_t script[] = {
    { PLAYER_FLIP_PREVIOUS, false },    // round the start: to the last
    { PLAYER_FLIP_NEXT, false },        // round the end: to the first
    { PLAYER_FLIP_NEXT, false },
    { PLAYER_FLIP_NEXT, false },
    { PLAYER_FLIP_PREVIOUS, false },
    { PLAYER_FLIP_NEXT, false },        // the burst: three presses on three turns
    { PLAYER_FLIP_NEXT, true },
    { PLAYER_FLIP_NEXT, true },
    { PLAYER_FLIP_NEXT, false },
};
#define SCRIPT_PRESSES  ((int)(sizeof(script) / sizeof(script[0])))
#define FLIPS_MAX       32

typedef struct {
    int presses;            // presses so far
    int from[FLIPS_MAX];    // where each was pressed
    int to[FLIPS_MAX];      // where each went
    bool superseded[FLIPS_MAX];     // another press came before its frame 0
    bool frame0_first[FLIPS_MAX];   // its next new frame was frame 0 there
    uint32_t pressed_at[FLIPS_MAX];
    uint32_t frame0_ms[FLIPS_MAX];
    heap_stats_t memory[FLIPS_MAX]; // the allocator's totals when each press came: a record
    alloc_count_t asked[FLIPS_MAX]; // what was asked of the heap then: what's compared
    bool waiting;           // the last press's frame 0 hasn't come yet
    int frames;             // new frames of the playing Vine since its frame 0
} flip_test_t;

static player_next_t press(flip_test_t *t, player_next_t answer, int from) {
    assertf(t->presses < FLIPS_MAX, "flip test: more than %d presses", FLIPS_MAX);
    int i = t->presses++;
    if (t->waiting) {
        t->superseded[i - 1] = true;
    }
    t->from[i] = from;
    int n = hi_media_feed_count;
    t->to[i] = ((answer == PLAYER_FLIP_NEXT ? from + 1 : from - 1) + n) % n;     // the feed wraps
    t->pressed_at[i] = TICKS_READ();
    sys_get_heap_stats(&t->memory[i]);
    alloc_count_now(&t->asked[i]);
    t->waiting = true;
    t->frames = 0;
    return answer;
}

// The test's answer to the player's question (player.h), asked every turn.
static player_next_t follow_script(void *ctx, player_event_t event)
{
    flip_test_t *t = ctx;
    bool new_frame = event.kinds & PLAYER_NEW_FRAME;

    // The first new frame after a press: the new Vine's frame 0, there.
    if (t->waiting && new_frame) {
        int i = t->presses - 1;
        t->frame0_first[i] = event.frame_index == 0 && event.position == t->to[i];
        t->frame0_ms[i] = TICKS_TO_MS(TICKS_SINCE(t->pressed_at[i]));
        t->waiting = false;
    }

    // A press in a burst comes on the very next turn.
    if (t->presses > 0 && t->presses < SCRIPT_PRESSES && script[t->presses].at_once) {
        return press(t, script[t->presses].press, event.position);
    }

    if (!new_frame) {
        return PLAYER_KEEP_PLAYING;
    }
    t->frames++;
    if (t->frames < FLIP_AT) {
        return PLAYER_KEEP_PLAYING;
    }
    if (t->presses < SCRIPT_PRESSES) {
        return press(t, script[t->presses].press, event.position);
    }
    return PLAYER_STOP;     // the last Vine has played its frames
}

int main(void)
{
    boot();
    boot_display();
    frame_log_init();

    flip_test_t test = {0};
    player_parms_t parms = {
        .clips = hi_media_feed,
        .count = hi_media_feed_count,
        .start = 0,
        .callback = follow_script,
        .ctx = &test,
    };
    player_play(&parms);

    display_close();
    console_init();

    frame_log_print_summary();
    av_log_print_summary();
    mem_probe_print();

    int failures = 0;
    for (int i = 0; i < test.presses; i++) {
        if (test.superseded[i]) {
            printf("flip: %d: to %d, pressed again before its frame 0\n", i + 1, test.to[i]);
            printf("FLIP %d: to %d, superseded by the next press\n", i + 1, test.to[i]);
            continue;
        }
        bool slow = test.frame0_ms[i] > FLIP_SLOW_MS;
        printf("flip: %d: to %d, frame 0 %lu ms after the press\n", i + 1, test.to[i],
            (unsigned long)test.frame0_ms[i]);
        printf("FLIP %d: to %d, its frame 0 next: %s\n", i + 1, test.to[i],
            !test.frame0_first[i] ? "NO" : slow ? "yes, but SLOW" : "yes");
        failures += !test.frame0_first[i] || slow;
    }

    // The heap at each press from a Vine pressed from before, against the
    // first press from it. Only settled presses: not one a turn after the
    // press before (the burst), whose decks were still changing.
    bool same = true;
    int compared = 0;
    for (int i = 1; i < test.presses; i++) {
        if (test.superseded[i - 1]) {
            continue;
        }
        for (int j = 0; j < i; j++) {
            if (test.from[j] != test.from[i] || (j > 0 && test.superseded[j - 1])) {
                continue;
            }
            compared++;
            bool this_same = alloc_count_same(&test.asked[i], &test.asked[j]);
            same &= this_same;
            printf("FLIP heap asked at press %d (from %d): %d blocks, %d bytes; at press %d: %d, %d; %s\n",
                i + 1, test.from[i], test.asked[i].count, test.asked[i].bytes, j + 1,
                test.asked[j].count, test.asked[j].bytes, this_same ? "the same" : "DIFFERENT");
            printf("flip: memory at press %d (from %d): used %d, free %d, fragmented %d bytes; "
                "at press %d: %d, %d, %d\n", i + 1, test.from[i], test.memory[i].used,
                test.memory[i].free, test.memory[i].fragmented, j + 1, test.memory[j].used,
                test.memory[j].free, test.memory[j].fragmented);
            break;
        }
    }
    printf("FLIP heap asked at the presses from the same Vine (%d pairs): %s\n",
        compared, compared > 0 && same ? "the same" : "DIFFERENT");
    failures += !(compared > 0 && same);

    printf("FLIP presses: %d\n", test.presses);
    printf("FLIP TEST %s\n", failures ? "FAILED" : "PASSED");
    printf("DONE\n");
}
