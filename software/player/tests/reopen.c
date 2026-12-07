#include <libdragon.h>

#include "core/boot.h"
#include "core/media.h"
#include "core/renderer.h"
#include "core/speaker.h"
#include "core/vine.h"
#include "io/io.h"
#include "logging/mem_probe.h"

// The reopen test (build/hicart-reopen.z64, make ares-test-reopen): a deck
// takes another clip at once while the RDP still holds a frame of the one
// before (DESIGN, "Decks own the memory", the steps: 3). The pictures are
// the deck's, so closing the first clip frees nothing: the held picture is
// busy, the next clip decodes into the others, and the held one is free
// again once the renderer lets go. Prints REOPEN lines, then REOPEN TEST
// PASSED or FAILED, and DONE, on the debug output. (Lines starting
// "reopen:" are the numbers behind them: how many frames, which, how many
// bytes. They move with timing and layout; the REOPEN lines don't.)
//
// Three runs, in one deck:
//
//   1. The hard clip alone, a whole pass: each frame drawn is hashed (its Y
//      plane), by its index. Closed the usual way: the renderer's frames
//      released first.
//   2. The cut. Another clip, until a frame well into it is due. That frame
//      is drawn, and right after (the RDP drawing it, the renderer holding
//      it), the clip is closed and the hard clip opened in the same deck, at
//      once. While the frame is held, the hard clip warms and decodes ahead
//      as far as it can, and the held picture's bytes stay as they were.
//      Then the renderer lets go, and the hard clip plays a whole pass, each
//      frame drawn hashing as it did in run 1.
//   3. The cut again.
//
// And the heap (used, free, its top chunk): the same at the hard clip's
// first frame in runs 2 and 3, and after runs 1, 2 and 3 (DESIGN, rule 5:
// enter, leave, enter). What a clip allocates at open (its decoder's and its
// audio's small allocations, its bitstream buffer) leaves no holes. Not
// against the heap before run 1: the mixer makes the speaker's channel
// buffer when the channel first plays, during the first clip, and keeps it
// (NOTES, 2026-10-20 late night, "the reopen test").
//
// The loop is the player's (src/core/player.c), without its logs: the
// world, then the outputs, then spare time; here in pieces, so a run can
// stop between them.

#define REOPEN_HARD     "2016-05-01.ixWOBgjwE76"   // the benchmark clip
#define REOPEN_OTHER    "2015-11-23.izrBBVvWQb5"
#define REOPEN_HARD_FRAMES  94      // the hard clip's frames
#define REOPEN_CUT_FRAME    45      // where a cut leaves the other clip: well into it

static int failures;

// A clip's path, by its name: in the console's region's folder (media.h).
static const char *clip(const char *name) {
    int i = media_feed_find(name);
    assertf(i >= 0, "reopen: %s isn't in the feed", name);
    return hi_media_feed[i];
}

static void fail(const char *what) {
    debugf("REOPEN FAIL: %s\n", what);
    failures++;
}

// FNV-1a over a frame's Y plane, once the RSP has finished writing it.
static uint32_t y_hash(const video_frame_t *f) {
    rspq_wait();
    const uint8_t *y = UncachedAddr(f->yuv.y.buffer);
    uint32_t h = 2166136261u;
    for (int r = 0; r < f->yuv.y.height; r++) {
        const uint8_t *row = y + r * f->yuv.y.stride;
        for (int c = 0; c < f->yuv.y.width; c++) {
            h = (h ^ row[c]) * 16777619u;
        }
    }
    return h;
}

static void print_heap(const char *when, const heap_stats_t *s, const heap_stats_t *before) {
    debugf("reopen: memory %s: used %d, free %d, fragmented %d bytes (before: %d, %d, %d)\n",
        when, s->used, s->free, s->fragmented, before->used, before->free, before->fragmented);
    debugf("REOPEN memory %s: %s\n", when, mem_heap_same(s, before) ? "the same" : "DIFFERENT");
}

// --------------------------------------------------------------------------
// The loop, in pieces

// The world: is a newer frame due? (vine_advance, with the three facts read
// together, before a framebuffer is obtained.)
static bool frame_due(vine_t *v) {
    double mixed = speaker_mixed();
    double audio_latency = audio_get_output_latency();
    double video_latency = display_get_output_latency();
    return vine_advance(v, mixed, audio_latency, video_latency);
}

// Spare time: the frames the RDP has finished released (unless the run is
// holding them), a step of the I/O, the Vine's step. Did anything happen?
static bool spare_time(vine_t *v, bool release) {
    if (release) {
        renderer_release_drawn();
    }
    bool loaded = io_poll();
    bool worked = vine_work(v);
    return loaded || worked;
}

// The current frame drawn, in a free framebuffer (spare time until one is).
static void draw(vine_t *v) {
    while (!renderer_try_draw(vine_current_frame(v), NULL, NULL)) {     // nothing over it
        spare_time(v, true);
    }
}

// The audio: the speaker follows the Vine, and the buffers are kept full.
static void follow_speaker(vine_t *v) {
    bool playing = vine_state(v) == VINE_PLAYING;
    if (playing && speaker_playing() != vine_audio(v)) {
        speaker_play(vine_audio(v), vine_audio_wait(v, audio_get_output_latency(),
            display_get_output_latency(), 1.0 / display_get_refresh_rate()));
    } else if (!playing && speaker_playing() != NULL) {
        speaker_stop();
    }
    speaker_mix();
}

// --------------------------------------------------------------------------
// The hard clip, a whole pass

static uint32_t hard_hashes[REOPEN_HARD_FRAMES];
static bool hard_seen[REOPEN_HARD_FRAMES];

// The hard clip, open and active in v, plays from its start until its next
// pass begins. Each frame drawn is hashed: recorded (run 1), or checked
// against what was recorded. memory: the heap when the first frame is due.
static void play_hard_pass(vine_t *v, int run, bool record, heap_stats_t *memory) {
    int drawn = 0, checked = 0, differ = 0;
    for (;;) {
        if (frame_due(v)) {
            const video_frame_t *f = vine_current_frame(v);
            if (drawn > 0 && vine_current_begins_pass(v)) {
                break;
            }
            if (drawn == 0) {
                sys_get_heap_stats(memory);
            }
            assertf(f->index >= 0 && f->index < REOPEN_HARD_FRAMES, "reopen: the hard clip's f%d", f->index);
            uint32_t h = y_hash(f);
            if (record) {
                hard_hashes[f->index] = h;
                hard_seen[f->index] = true;
            } else if (hard_seen[f->index]) {
                checked++;
                differ += h != hard_hashes[f->index];
            }
            draw(v);
            drawn++;
        }
        follow_speaker(v);
        spare_time(v, true);
    }
    if (record) {
        debugf("reopen: run %d: %d frames drawn\n", run, drawn);
        debugf("REOPEN run %d: the hard clip alone, a pass played\n", run);
    } else {
        debugf("reopen: run %d: %d frames drawn, %d checked against run 1, %d differ\n",
            run, drawn, checked, differ);
        bool same = checked >= REOPEN_HARD_FRAMES / 2 && differ == 0;
        debugf("REOPEN run %d: the hard clip after the cut, a pass played: %s\n",
            run, same ? "its frames as in run 1" : "its frames NOT as in run 1");
        if (!same) fail("the hard clip's frames after the cut");
    }
}

// Close the Vine the usual way: the audio stopped, the RDP idle and every
// frame lent to it released, then the clip closed.
static void close_released(vine_t *v) {
    speaker_stop();
    rspq_wait();
    renderer_release_drawn();
    vine_close(v);
}

// The cut, in the deck v plays from: the other clip plays until a frame
// well into it is due; that frame is drawn, and at once (the RDP drawing
// it) the clip is closed and the hard clip opened in the same deck. The held
// frame is the renderer's now: a copy of its description, to look at its
// bytes. Then the hard clip plays a pass, checked. first_frame: the heap at
// the hard clip's first frame.
static void cut_to_hard(vine_t *v, vine_deck_t *deck, int run, heap_stats_t *first_frame) {
    vine_open(v, deck, clip(REOPEN_OTHER));
    vine_set_active(v, true);
    for (;;) {
        if (frame_due(v)) {
            if (vine_current_frame(v)->index >= REOPEN_CUT_FRAME) {
                break;
            }
            draw(v);
        }
        follow_speaker(v);
        spare_time(v, true);
    }
    video_frame_t held = *vine_current_frame(v);
    uint32_t held_hash = y_hash(&held);
    draw(v);
    speaker_stop();
    vine_close(v);
    vine_open(v, deck, clip(REOPEN_HARD));
    debugf("reopen: run %d: the other clip cut at f%d\n", run, held.index);
    debugf("REOPEN run %d: the other clip cut, its frame drawn and held; the hard clip opened at once\n", run);

    // While it's held: the hard clip warms, opens its codecs and decodes
    // ahead as far as it can (not active yet: it doesn't start), until
    // nothing has happened for a while (the card's reads included). Nothing
    // releases the frame meanwhile; the speaker mixes silence.
    uint32_t opened = TICKS_READ(), last_work = opened;
    while (vine_state(v) != VINE_OPEN || TICKS_SINCE(last_work) < TICKS_FROM_MS(200)) {
        assertf(TICKS_SINCE(opened) < TICKS_FROM_MS(5000),
            "reopen: the hard clip didn't open and settle in 5 s while the frame was held");
        follow_speaker(v);
        if (spare_time(v, false)) {
            last_work = TICKS_READ();
        }
    }
    bool intact = y_hash(&held) == held_hash;
    debugf("REOPEN run %d, while held: the hard clip open and decoded ahead; the held picture %s\n",
        run, intact ? "intact" : "CHANGED");
    if (!intact) fail("the held picture changed while it was held");

    // The renderer lets go (the RDP finished long ago); the hard clip plays.
    rspq_wait();
    renderer_release_drawn();
    vine_set_active(v, true);
    play_hard_pass(v, run, false, first_frame);
    close_released(v);
}

// --------------------------------------------------------------------------

int main(void)
{
    boot();
    boot_display();
    renderer_open(HI_MEDIA_WIDTH, HI_MEDIA_HEIGHT, &HI_MEDIA_COLORSPACE);

    vine_deck_t deck;
    vine_deck_alloc(&deck);
    heap_stats_t made, first_frame[3], after[3];
    sys_get_heap_stats(&made);

    vine_t vine;
    vine_open(&vine, &deck, clip(REOPEN_HARD));
    vine_set_active(&vine, true);
    play_hard_pass(&vine, 1, true, &first_frame[0]);
    close_released(&vine);
    sys_get_heap_stats(&after[0]);

    cut_to_hard(&vine, &deck, 2, &first_frame[1]);
    sys_get_heap_stats(&after[1]);
    cut_to_hard(&vine, &deck, 3, &first_frame[2]);
    sys_get_heap_stats(&after[2]);

    vine_deck_free(&deck);
    renderer_close();

    debugf("reopen: memory with the deck made: used %d, free %d, fragmented %d bytes\n",
        made.used, made.free, made.fragmented);
    print_heap("at run 3's first frame, against run 2's", &first_frame[2], &first_frame[1]);
    print_heap("after run 2, against run 1", &after[1], &after[0]);
    print_heap("after run 3, against run 2", &after[2], &after[1]);
    if (!mem_heap_same(&first_frame[2], &first_frame[1]) || !mem_heap_same(&after[1], &after[0]) ||
        !mem_heap_same(&after[2], &after[1])) {
        fail("the heap isn't the same");
    }
    debugf("REOPEN TEST %s\n", failures ? "FAILED" : "PASSED");
    debugf("DONE\n");
}
