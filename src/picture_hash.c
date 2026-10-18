#include <libdragon.h>

#include "picture_hash.h"

// See picture_hash.h.

#ifdef HI_PICTURE_HASH

// Pictures taken and not hashed yet, oldest first. Each waits for frame
// `after`: the first frame queued after it was taken. A picture holds one
// of its decoder's buffers while it waits, so there are never many.
#define WAITING_MAX     8

static struct {
    video_frame_t picture;
    uint32_t after;
} waiting[WAITING_MAX];
static int num_waiting;

static uint32_t last_queued;                // the last frame queued for the RDP
static uint32_t hash = 2166136261u;         // FNV-1a over every picture's Y plane
static int count;

void picture_hash_taken(const video_frame_t *picture) {
    assertf(num_waiting < WAITING_MAX, "picture hash: more than %d pictures waiting", WAITING_MAX);
    video_frame_ref(picture);
    waiting[num_waiting++] = (typeof(waiting[0])){ *picture, last_queued + 1 };
}

void picture_hash_frame_queued(uint32_t frame_no) {
    last_queued = frame_no;
}

// Hash the oldest waiting picture and let it go. Its pixels are read
// uncached: the RSP wrote them to memory, and the data cache may still hold
// lines of whatever this buffer held the last time it was read.
static void hash_oldest(void) {
    const surface_t *y = &waiting[0].picture.yuv.y;
    const uint8_t *row = (const uint8_t *)UncachedAddr(y->buffer);
    for (int r = 0; r < y->height; r++, row += y->stride) {
        for (int c = 0; c < y->width; c++) {
            hash = (hash ^ row[c]) * 16777619u;
        }
    }
    count++;
    video_frame_unref(&waiting[0].picture);
    num_waiting--;
    for (int i = 0; i < num_waiting; i++) {
        waiting[i] = waiting[i + 1];
    }
}

void picture_hash_frames_drawn(uint32_t frame_no) {
    while (num_waiting > 0 && (int32_t)(frame_no - waiting[0].after) >= 0) {
        hash_oldest();
    }
}

void picture_hash_finish(void) {
    while (num_waiting > 0) {
        hash_oldest();
    }
    debugf("pictures: %d hash=%08lx\n", count, hash);
}

#endif
