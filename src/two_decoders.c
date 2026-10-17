#include <stdio.h>
#include <string.h>
#include <malloc.h>
#include <libdragon.h>
#include <video.h>

#include "hi_stream.h"
#include "stream_reader.h"
#include "mem_probe.h"
#include "two_decoders.h"

// Two Vines' video decoders open at once, taking turns: the check, before
// flipping exists, that we can decode the pictures we want to draw.
// Built into the two-decoders ROM only (make two-decoders); see
// two_decoders.h.
//
// 1. Correctness. Each clip is decoded alone first, recording a hash of
//    every picture (its Y plane). Then two decoders are opened and decoded
//    in turns (a few slices of decode-ahead on each, then a picture from
//    each); every picture must hash as it did alone. One of the clips,
//    qmat, is the hard clip with another intra quantization matrix
//    (scripts/make-two-decoders-image.sh): the RSP holds one pair of
//    matrices, so with it in a pair, a decoder using the other's matrices
//    can't go unnoticed. Our own clips all share one pair.
// 2. Memory: heap snapshots (mem_probe) around each open.
// 3. Time: per picture, alone and in turns, without hashing (hashing waits
//    for the RSP after every picture).
//
// Same parameters as the player (src/player.c): 4 pictures decoded ahead,
// a 24-slot (96 KB) video stream.

#define TD_HARD             "2016-05-01.ixWOBgjwE76"   // the benchmark clip
#define TD_OTHER            "2015-11-23.izrBBVvWQb5"
#define TD_QMAT             "qmat"      // the hard clip, another intra matrix

// The player's picture baseline is 941 pictures (10 passes of the hard clip
// and the next frame 0) hashing to 1d600477 (NOTES 2026-10-17 midday): the
// hard clip alone must reproduce it, which proves this harness hashes what
// the player hashes.
#define TD_PICS             941
#define TD_TIME_PICS        300
#define TD_WARMUP           16          // pictures before the clock starts
#define TD_AHEAD_ROUNDS     3           // decode-ahead polls of each, per picture

#define TD_BUFFERED_PICS    4
#define TD_VIDEO_SLOTS      24
#define TD_VIDEO_BYTE_RATE  (96 * 1024)

typedef struct {
    const char *clip;
    video_t *video;
    uint8_t *slots;         // its video stream's cache memory (hi_stream.h)
    uint32_t *hashes;       // one per picture: recorded alone, or checked against
    bool record;
    uint32_t total;         // FNV-1a over every picture's Y plane in order (the player's hash)
    int pics;
    int bad;                // pictures that hash differently than alone
    int first_bad;
} dec_t;

static uint32_t ref_hard[TD_PICS], ref_other[TD_PICS], ref_qmat[TD_PICS];
static int failures;

static void dec_open(dec_t *d, const char *clip, uint32_t *hashes, bool record) {
    *d = (dec_t){ .clip = clip, .hashes = hashes, .record = record,
                  .total = 2166136261u, .first_bad = -1 };
    char path[96];
    snprintf(path, sizeof(path), "sdhi:/%s.m1v", clip);
    d->slots = memalign(HI_STREAM_SLOTS_ALIGN, HI_STREAM_SLOTS_SIZE(TD_VIDEO_SLOTS));
    assertf(d->slots, "two decoders: out of memory for the slots");
    video_reader_t r = hi_stream_video_reader(path,
        &(hi_stream_parms_t){ .slots = d->slots, .num_slots = TD_VIDEO_SLOTS,
                              .byte_rate = TD_VIDEO_BYTE_RATE });
    d->video = video_open_reader(&mpeg1_codec, &r,
        &(video_parms_t){ .buffered_pics = TD_BUFFERED_PICS });
    video_set_loop(d->video, true);
}

static void dec_close(dec_t *d) {
    video_close(d->video);      // closes its stream
    d->video = NULL;
    free(d->slots);
    d->slots = NULL;
}

// The next picture, waiting for the loader to bring the data if needed.
static void take(dec_t *d, bool hash) {
    video_frame_t f;
    for (;;) {
        video_status_t st = video_next_frame(d->video, &f);
        if (st == VIDEO_FRAME) {
            break;
        }
        assertf(st == VIDEO_NEED_DATA, "TD: %s ended", d->clip);
        hi_loader_poll();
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
            hi_loader_poll();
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
    run(two, 2, TD_PICS, true);
    printf("TD pair %s + %s (A opened first):\n", ca, cb);
    report("A", &a);
    report("B", &b);
    dec_close(&b);
    dec_close(&a);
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
        (unsigned long)(TICKS_TO_US(ticks) / 1000), TICKS_TO_US(ticks) / 1000.0 / pics);
    if (cb) dec_close(&b);
    dec_close(&a);
}

int hi_two_decoders_test(void) {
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

    hi_loader_stats_t ls = hi_loader_stats();
    printf("TD loader: %lu polls worked, %lu idle, %lu dropped, %lu abandoned\n",
        ls.loaded, ls.idle, ls.dropped, ls.abandoned);
    mem_probe_print();
    printf("TWO DECODERS %s (%d failures)\n", failures ? "FAILED" : "PASSED", failures);
    return failures;
}
