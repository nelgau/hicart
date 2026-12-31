#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <libdragon.h>

#include "stream/readers.h"

// See readers.h.

typedef struct {
    stream_t *s;
    uint32_t pos;           // read position
} sr_t;

static sr_t *sr_new(stream_t *s) {
    sr_t *r = malloc(sizeof(sr_t));
    assertf(r, "out of memory");
    r->s = s;
    r->pos = 0;
    return r;
}

// The reader moves to offset, and its stream with it: a stream's run follows
// its reader the moment it moves (stream.c, move_reader), so a rewind or a
// seek starts the stream's read on the bytes there now, not at the next read. A seek
// lands inside the file: stream_seek asserts it.
static void sr_move(sr_t *r, uint32_t offset) {
    r->pos = offset;
    stream_seek(r->s, offset);
}

// The reader is done (video_close, wav64_close): print the stream's stats.
// The stream stays open: it's its opener's to close.
static void sr_close(void *ctx) {
    sr_t *r = ctx;
    stream_stats_t st = stream_stats(r->s);
    debugf("stream %s: transfers=%lu sectors=%lu blocking=%lu try_misses=%lu extents=%lu trace=%08lx\n",
        stream_name(r->s), st.transfers, st.sectors, st.blocking, st.try_misses, st.extents, st.trace);
    free(r);
}

// ---------------------------------------------------------------------------
// video_reader_t

static int sv_read(void *ctx, void *dst, int len) {
    sr_t *r = ctx;
    if (r->pos >= stream_size(r->s)) {
        return VIDEO_READ_END;
    }
    // At most the rest of the current unit: one transfer per call.
    int room = STREAM_UNIT - r->pos % STREAM_UNIT;
    if (len > room) {
        len = room;
    }
    int n = stream_read(r->s, r->pos, dst, len);
    r->pos += n;
    return n;
}

static int sv_try_read(void *ctx, void *dst, int len) {
    sr_t *r = ctx;
    if (r->pos >= stream_size(r->s)) {
        return VIDEO_READ_END;
    }
    int n = stream_try_read(r->s, r->pos, dst, len);
    r->pos += n;
    return n;
}

static int sv_rewind(void *ctx) {
    sr_move(ctx, 0);
    return 0;
}

video_reader_t readers_video(stream_t *s) {
    return (video_reader_t){
        .ctx = sr_new(s),
        .read = sv_read,
        .try_read = sv_try_read,
        .rewind = sv_rewind,
        .close = sr_close,
    };
}

// ---------------------------------------------------------------------------
// wav64_reader_t

// wav64 ignores what a seek returns, so a seek outside the file can't be
// reported: the stream's assert stops it instead.
static int sa_seek(void *ctx, uint32_t offset) {
    sr_move(ctx, offset);
    return 0;
}

static int sa_read(void *ctx, void *dst, int len) {
    sr_t *r = ctx;
    int n = stream_read(r->s, r->pos, dst, len);
    r->pos += n;
    return n;
}

wav64_reader_t readers_wav64(stream_t *s) {
    return (wav64_reader_t){
        .ctx = sr_new(s),
        .seek = sa_seek,
        .read = sa_read,
        .close = sr_close,
    };
}
