#include <libdragon.h>

#include "logging/frame_hash.h"

// See frame_hash.h.

#ifdef HI_FRAME_HASH

// Frames taken and not hashed yet, oldest first. Each waits for draw
// `after`: the first draw queued after it was taken. A frame holds one of
// its decoder's buffers while it waits, so there are never many.
#define WAITING_MAX     8

static struct {
    video_frame_t frame;
    uint32_t after;
    int run;                                // the run it belongs to
} waiting[WAITING_MAX];
static int num_waiting;

static uint32_t last_queued;                // the last draw queued for the RDP

// A run: the frames taken from the open, or from a rewind, to the next
// rewind or the end. Frames are hashed in the order they were taken, so a
// run is done when the first frame of the next one is hashed.
static int taking_run;                      // the run frames are taken into now
static int hashing_run;                     // the run being hashed
static uint32_t hash = 2166136261u;         // FNV-1a over the run's frames' Y planes
static int count;                           // the run's frames hashed so far

void frame_hash_taken(const video_frame_t *frame) {
    assertf(num_waiting < WAITING_MAX, "frame hash: more than %d frames waiting", WAITING_MAX);
    video_frame_ref(frame);
    waiting[num_waiting++] = (typeof(waiting[0])){ *frame, last_queued + 1, taking_run };
}

void frame_hash_rewound(void) {
    taking_run++;
}

// The run being hashed is done: print it, and start on the next.
static void finish_run(void) {
    debugf("frames: %d hash=%08lx\n", count, hash);
    hash = 2166136261u;
    count = 0;
    hashing_run++;
}

void frame_hash_draw_queued(uint32_t draw_no) {
    last_queued = draw_no;
}

// Hash the oldest waiting frame and let it go. Its pixels are read
// uncached: the RSP wrote them to memory, and the data cache may still hold
// lines of whatever this buffer held the last time it was read.
static void hash_oldest(void) {
    while (waiting[0].run != hashing_run) {
        finish_run();
    }
    const surface_t *y = &waiting[0].frame.yuv.y;
    const uint8_t *row = (const uint8_t *)UncachedAddr(y->buffer);
    for (int r = 0; r < y->height; r++, row += y->stride) {
        for (int c = 0; c < y->width; c++) {
            hash = (hash ^ row[c]) * 16777619u;
        }
    }
    count++;
    video_frame_unref(&waiting[0].frame);
    num_waiting--;
    for (int i = 0; i < num_waiting; i++) {
        waiting[i] = waiting[i + 1];
    }
}

void frame_hash_draws_finished(uint32_t draw_no) {
    while (num_waiting > 0 && (int32_t)(draw_no - waiting[0].after) >= 0) {
        hash_oldest();
    }
}

void frame_hash_finish(void) {
    while (num_waiting > 0) {
        hash_oldest();
    }
    while (hashing_run <= taking_run) {
        finish_run();
    }
}

#endif
