#include <stdio.h>
#include <string.h>
#include <malloc.h>
#include <libdragon.h>
#include <video.h>

#include "core/boot.h"
#include "stream/hi_stream.h"
#include "stream/readers.h"
#include "io/card_disk.h"
#include "io/io.h"
#include "sd/sd_card.h"
#include "logging/mem_probe.h"
#include "vines/media.h"

// The two-decoders test (build/hicart-two-decoders.z64, make
// ares-test-two-decoders): two Vines' video decoders open at once, taking
// turns. The check, before flipping exists, that we can decode the pictures
// we want to draw, and what it costs. Prints TD lines, then TWO DECODERS
// PASSED or FAILED, what the card saw, and DONE.
//
// 1. Correctness. Each clip is decoded alone first, recording a hash of
//    every picture (its Y plane). Then two decoders are opened and decoded
//    in turns (a few slices of decode-ahead on each, then a picture from
//    each), for three passes; every picture must hash as it did alone. One of the clips,
//    qmat, is the hard clip with another intra quantization matrix
//    (scripts/make-two-decoders-image.sh): the RSP holds one pair of
//    matrices, so with it in a pair, a decoder using the other's matrices
//    can't go unnoticed. Our own clips all share one pair.
// 2. Memory: heap snapshots (mem_probe) around each open.
// 3. Time: per picture, alone and in turns, without hashing (hashing waits
//    for the RSP after every picture).
// 4. References (video_frame_ref): a referenced picture stays intact while
//    the decoder decodes ahead as far as it can, and across a rewind; its
//    buffer is reused only once the reference is dropped. With every
//    picture held, a take says it needs a picture (VIDEO_NEED_PICTURE).
//
// Same parameters as the player (src/vines/player.c): 4 pictures decoded ahead,
// a 24-slot (96 KB) video stream.

#define TD_HARD             "2016-05-01.ixWOBgjwE76"   // the benchmark clip
#define TD_OTHER            "2015-11-23.izrBBVvWQb5"
#define TD_QMAT             "qmat"      // the hard clip, another intra matrix

// The player's picture baseline is 941 pictures (10 passes of the hard clip
// and the next frame 0) hashing to 1d600477 (NOTES 2026-10-17 midday): the
// hard clip alone must reproduce it, which proves this harness hashes what
// the player hashes.
#define TD_PICS             941
// A pair takes three passes of the hard clip (94 pictures each) and the
// next frame 0: hundreds of turns between the decoders and two rewinds each,
// every picture checked against its clip alone. Ten, like the alone runs,
// made this test most of verify full's time (2026-10-23: about 610 s of
// about 630) for passes four to ten, which only a slow drift over many
// rewinds with two decoders open would need; one decoder over ten passes is
// the playback tests', three decks in turns the flip test's (Nelson: "Is it
// possible to still be confident while shortening the runtime").
#define TD_PAIR_PICS        283
#define TD_TIME_PICS        300
#define TD_WARMUP           16          // pictures before the clock starts
#define TD_AHEAD_ROUNDS     3           // decode-ahead polls of each, per picture

#define TD_BUFFERED_PICS    4
#define TD_VIDEO_SLOTS      24
#define TD_VIDEO_BYTE_RATE  (96 * 1024)

typedef struct {
    const char *clip;
    video_t *video;
    hi_stream_t *stream;    // its video stream
    uint8_t *slots;         // its video stream's cache memory (hi_stream.h)
    uint32_t *hashes;       // one per picture: recorded alone, or checked against
    bool record;
    uint32_t total;         // FNV-1a over every picture's Y plane in order (the player's hash)
    int pics;
    int bad;                // pictures that hash differently than alone
    int first_bad;
    video_frame_t last;     // the last picture taken (next_picture), still held
    bool has_last;
} dec_t;

static uint32_t ref_hard[TD_PICS], ref_other[TD_PICS], ref_qmat[TD_PICS];
static int failures;

static void dec_open(dec_t *d, const char *clip, uint32_t *hashes, bool record) {
    *d = (dec_t){ .clip = clip, .hashes = hashes, .record = record,
                  .total = 2166136261u, .first_bad = -1 };
    char path[96];
    // The patched clip is at the card's top (make-two-decoders-image.sh); the
    // others in the console's region's folder (media.h).
    if (strcmp(clip, TD_QMAT) == 0) {
        snprintf(path, sizeof(path), CARD_DISK_PREFIX "%s.m1v", clip);
    } else {
        snprintf(path, sizeof(path), "%s%s.m1v", media_region_dir(), clip);
    }
    d->slots = memalign(HI_STREAM_SLOTS_ALIGN, HI_STREAM_SLOTS_SIZE(TD_VIDEO_SLOTS));
    assertf(d->slots, "two decoders: out of memory for the slots");
    d->stream = hi_stream_open(path,
        &(hi_stream_parms_t){ .slots = d->slots, .num_slots = TD_VIDEO_SLOTS,
                              .byte_rate = TD_VIDEO_BYTE_RATE });
    video_reader_t r = hi_stream_video_reader(d->stream);
    d->video = video_open_reader(&mpeg1_codec, &r,
        &(video_parms_t){ .buffered_pics = TD_BUFFERED_PICS });
    video_set_loop(d->video, true);
}

static void dec_close(dec_t *d) {
    if (d->has_last) video_frame_unref(&d->last);
    video_close(d->video);
    d->video = NULL;
    hi_stream_close(d->stream);
    d->stream = NULL;
    free(d->slots);
    d->slots = NULL;
}

// The next picture, waiting for the stream's reads to bring the data if needed;
// hashed (and checked), then released.
static void take(dec_t *d, bool hash) {
    video_frame_t f;
    for (;;) {
        video_status_t st = video_take_frame(d->video, &f);
        if (st == VIDEO_FRAME) {
            break;
        }
        assertf(st == VIDEO_NEED_DATA, "TD: %s ended", d->clip);
        io_poll();
    }
    if (hash) {
        rspq_wait();        // the RSP writes the pictures
        const uint8_t *y = UncachedAddr(f.yuv.y.buffer);
        uint32_t h = 2166136261u, t = d->total;
        for (int r = 0; r < f.yuv.y.height; r++) {
            const uint8_t *row = y + r * f.yuv.y.stride;
            for (int c = 0; c < f.yuv.y.width; c++) {
                h = (h ^ row[c]) * 16777619u;
                t = (t ^ row[c]) * 16777619u;
            }
        }
        d->total = t;
        if (d->record) {
            d->hashes[d->pics] = h;
        } else if (h != d->hashes[d->pics]) {
            if (d->first_bad < 0) {
                d->first_bad = d->pics;
            }
            d->bad++;
        }
    }
    video_frame_unref(&f);
    d->pics++;
}

// n pictures from each decoder, in turns. Returns the ticks from picture
// TD_WARMUP to the end (the RSP finished).
static uint32_t run(dec_t **ds, int nd, int n, bool hash) {
    uint32_t t0 = TICKS_READ();
    for (int i = 0; i < n; i++) {
        if (i == TD_WARMUP) {
            rspq_wait();
            t0 = TICKS_READ();
        }
        for (int round = 0; round < TD_AHEAD_ROUNDS; round++) {
            for (int k = 0; k < nd; k++) {
                video_poll(ds[k]->video);
            }
            io_poll();
        }
        for (int k = 0; k < nd; k++) {
            take(ds[k], hash);
        }
    }
    rspq_wait();
    return TICKS_READ() - t0;
}

static void alone(const char *clip, uint32_t *ref, bool probe) {
    dec_t a;
    dec_t *one[] = { &a };
    if (probe) mem_probe("td: none open");
    dec_open(&a, clip, ref, true);
    if (probe) mem_probe("td: one open");
    run(one, 1, TD_PICS, true);
    printf("TD alone %s: %d pictures, hash %08lx\n", clip, a.pics, a.total);
    dec_close(&a);
    if (probe) mem_probe("td: one closed");
}

static void report(const char *who, dec_t *d) {
    if (d->bad) {
        printf("TD   %s %s: %d of %d pictures differ from alone (first: picture %d) FAIL\n",
            who, d->clip, d->bad, d->pics, d->first_bad);
        failures++;
    } else {
        printf("TD   %s %s: %d pictures, all as alone (hash %08lx)\n", who, d->clip, d->pics, d->total);
    }
}

static void pair(const char *ca, uint32_t *ra, const char *cb, uint32_t *rb, bool probe) {
    dec_t a, b;
    dec_t *two[] = { &a, &b };
    if (probe) mem_probe("td: pair, none");
    dec_open(&a, ca, ra, false);
    if (probe) mem_probe("td: pair, A open");
    dec_open(&b, cb, rb, false);
    if (probe) mem_probe("td: pair, B open");
    run(two, 2, TD_PAIR_PICS, true);
    printf("TD pair %s + %s (A opened first):\n", ca, cb);
    report("A", &a);
    report("B", &b);
    dec_close(&b);
    dec_close(&a);
}

// ---------------------------------------------------------------------------
// 4. References

static uint32_t y_hash(const video_frame_t *f) {
    rspq_wait();        // the RSP writes the pictures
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

// The next picture, waiting for the stream's reads if needed. The test holds the
// last picture taken until it takes the next one (then it lets go of it):
// one held picture at a time, besides the ones a test references itself.
static video_frame_t next_picture(dec_t *d) {
    video_frame_t f;
    video_status_t st;
    while ((st = video_take_frame(d->video, &f)) == VIDEO_NEED_DATA) {
        io_poll();
    }
    assertf(st == VIDEO_FRAME, "TD: %s ended", d->clip);
    if (d->has_last) video_frame_unref(&d->last);
    d->last = f;
    d->has_last = true;
    return f;
}

// Decode ahead until the decoder can't (the queue is full or no buffer is
// free), loading as needed: every buffer that can be used is in use.
static void decode_ahead_all(dec_t *d) {
    for (int idle = 0; idle < 64; ) {
        if (video_poll(d->video)) {
            idle = 0;
        } else {
            idle++;
            io_poll();
        }
    }
}

static int refs_failures;      // in the current test (a) or (b)

static void refs_fail(const char *what, int pic) {
    if (refs_failures++ < 4) {
        printf("TD refs: %s (picture %d) FAIL\n", what, pic);
    }
    failures++;
}

// (a) Hold picture HOLD_AT of the hard clip with a reference, keep taking
// pictures and decoding ahead as far as possible for HOLD_FOR more: the held
// picture must hash the same throughout, no other picture may come out in
// its buffer, and every picture must be as alone. Then drop the reference:
// the buffer must be reused within REUSE_WITHIN pictures.
#define HOLD_AT         5
#define HOLD_FOR        40
#define REUSE_WITHIN    16

static void refs_hold(void) {
    refs_failures = 0;
    dec_t d;
    dec_open(&d, TD_HARD, NULL, false);
    int pic = 0;
    video_frame_t f;
    for (; pic <= HOLD_AT; pic++) {
        f = next_picture(&d);
    }
    video_frame_t held = f;
    uint32_t held_hash = y_hash(&held);
    if (held_hash != ref_hard[HOLD_AT]) refs_fail("held picture isn't as alone", HOLD_AT);
    video_frame_ref(&held);

    for (int i = 0; i < HOLD_FOR; i++, pic++) {
        decode_ahead_all(&d);
        f = next_picture(&d);
        if (f.picture_id == held.picture_id) refs_fail("a picture came out in the held buffer", pic);
        if (y_hash(&f) != ref_hard[pic]) refs_fail("picture isn't as alone", pic);
        if (y_hash(&held) != held_hash) refs_fail("held picture changed", pic);
    }
    video_frame_unref(&held);

    int reused_at = -1;
    for (int i = 0; i < REUSE_WITHIN && reused_at < 0; i++, pic++) {
        decode_ahead_all(&d);
        f = next_picture(&d);
        if (y_hash(&f) != ref_hard[pic]) refs_fail("picture isn't as alone", pic);
        if (f.picture_id == held.picture_id) reused_at = pic;
    }
    if (reused_at < 0) refs_fail("released buffer never reused", pic);
    printf("TD refs (a) hold: picture %d held for %d pictures (decoding ahead in full): %s; "
        "its buffer reused at picture %d, %d after release\n",
        HOLD_AT, HOLD_FOR, refs_failures ? "FAILED" : "intact, all as alone",
        reused_at, reused_at - (HOLD_AT + HOLD_FOR));
    dec_close(&d);
}

// (b) A frozen picture across a rewind: hold picture FROZEN_AT, rewind,
// take the new pass's first NEW_PASS pictures (decoding ahead in full each
// time): they must be pass 1's (index 0.., as alone), none in the held
// buffer, and the held picture intact throughout.
#define FROZEN_AT       40
#define NEW_PASS        24

static void refs_rewind(void) {
    refs_failures = 0;
    dec_t d;
    dec_open(&d, TD_HARD, NULL, false);
    video_frame_t f;
    for (int pic = 0; pic <= FROZEN_AT; pic++) {
        f = next_picture(&d);
    }
    decode_ahead_all(&d);       // pictures queued ahead: the rewind drops them
    video_frame_t frozen = f;
    uint32_t frozen_hash = y_hash(&frozen);
    if (frozen_hash != ref_hard[FROZEN_AT]) refs_fail("frozen picture isn't as alone", FROZEN_AT);
    video_frame_ref(&frozen);

    video_rewind(d.video);
    for (int i = 0; i < NEW_PASS; i++) {
        decode_ahead_all(&d);
        f = next_picture(&d);
        if (f.index != i) refs_fail("new pass's picture has the wrong index", i);
        if (f.picture_id == frozen.picture_id) refs_fail("a picture came out in the frozen buffer", i);
        if (y_hash(&f) != ref_hard[i]) refs_fail("new pass's picture isn't pass 1's", i);
        if (y_hash(&frozen) != frozen_hash) refs_fail("frozen picture changed", i);
    }
    video_frame_unref(&frozen);
    printf("TD refs (b) rewind: picture %d frozen across a rewind, then the new pass's first %d "
        "pictures: %s\n", FROZEN_AT, NEW_PASS,
        refs_failures ? "FAILED" : "frozen picture intact; indices 0.., all as pass 1's");
    dec_close(&d);
}

// (c) Every picture held: take pictures one after another, keeping each
// one's reference, until a take finds no picture to decode into. It must say
// so (VIDEO_NEED_PICTURE, not VIDEO_NEED_DATA: the reader has bytes), and
// keep saying so. Then drop the first one held: the decoder decodes into
// it, and the next take goes on, as alone. (Not necessarily in that
// picture: an I or P picture comes out only once the next is decoded.)
#define ASKED_AGAIN     8

static void refs_all_held(void) {
    refs_failures = 0;
    dec_t d;
    dec_open(&d, TD_HARD, NULL, false);
    video_frame_t held[TD_BUFFERED_PICS + 3];
    int n = 0;
    video_status_t st;
    for (;;) {
        video_frame_t f;
        while ((st = video_take_frame(d.video, &f)) == VIDEO_NEED_DATA) {
            io_poll();
        }
        if (st != VIDEO_FRAME) {
            break;
        }
        assertf(n < (int)(sizeof(held) / sizeof(held[0])), "TD refs (c): more pictures than the decoder has");
        if (y_hash(&f) != ref_hard[n]) refs_fail("picture isn't as alone", n);
        held[n++] = f;
    }
    if (st != VIDEO_NEED_PICTURE) refs_fail("with every picture held, the take didn't say it needs one", n);
    for (int i = 0; i < ASKED_AGAIN; i++) {
        io_poll();
        video_frame_t f;
        if (video_take_frame(d.video, &f) != VIDEO_NEED_PICTURE) refs_fail("asked again, the take changed its answer", n);
    }

    video_frame_unref(&held[0]);
    video_frame_t f = next_picture(&d);
    if (y_hash(&f) != ref_hard[n]) refs_fail("picture isn't as alone", n);
    for (int i = 1; i < n; i++) {
        video_frame_unref(&held[i]);
    }
    printf("TD refs (c) every picture held: %d taken and held, then the take needs a picture "
        "(asked %d more times); one dropped, the take goes on: %s\n", n, ASKED_AGAIN,
        refs_failures ? "FAILED" : "as said, all as alone");
    dec_close(&d);
}

static void timed(const char *ca, const char *cb) {
    dec_t a, b;
    dec_t *ds[] = { &a, &b };
    int nd = cb ? 2 : 1;
    dec_open(&a, ca, NULL, false);
    if (cb) dec_open(&b, cb, NULL, false);
    uint32_t ticks = run(ds, nd, TD_TIME_PICS, false);
    int pics = nd * (TD_TIME_PICS - TD_WARMUP);
    printf("TD time %s%s%s: %d pictures in %lu ms, %.2f ms per picture\n",
        ca, cb ? " + " : " alone", cb ? cb : "", pics,
        (unsigned long)(TICKS_TO_US((uint64_t)ticks) / 1000), TICKS_TO_US((uint64_t)ticks) / 1000.0 / pics);
    if (cb) dec_close(&b);
    dec_close(&a);
}

int main(void) {
    boot();
    console_init();
    mem_probe("td: start");

    // 1. Each clip alone, recording every picture.
    alone(TD_HARD, ref_hard, true);
    alone(TD_OTHER, ref_other, false);
    alone(TD_QMAT, ref_qmat, false);

    // 2. Pairs, in turns, checked picture by picture against alone.
    pair(TD_HARD, ref_hard, TD_HARD, ref_hard, true);
    pair(TD_HARD, ref_hard, TD_OTHER, ref_other, false);
    pair(TD_HARD, ref_hard, TD_QMAT, ref_qmat, false);
    pair(TD_QMAT, ref_qmat, TD_HARD, ref_hard, false);

    // 3. Time, without hashing.
    timed(TD_HARD, NULL);
    timed(TD_OTHER, NULL);
    timed(TD_HARD, TD_HARD);
    timed(TD_HARD, TD_OTHER);

    // 4. References.
    refs_hold();
    refs_rewind();
    refs_all_held();

    io_stats_t io = io_stats();
    printf("io: %lu cancels waited for a copy, %lu us in all\n",
        io.cancel_waits, (unsigned long)TICKS_TO_US(io.cancel_wait_ticks));
    mem_probe_print();
    printf("TWO DECODERS %s (%d failures)\n", failures ? "FAILED" : "PASSED", failures);

    sd_report();
    printf("DONE\n");
}
