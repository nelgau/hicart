#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <libdragon.h>

#include "sd/stream_reader.h"

// See stream_reader.h.

typedef struct {
    hi_stream_t *s;
    uint32_t pos;           // read position
} sr_t;

static sr_t *sr_new(hi_stream_t *s) {
    sr_t *r = malloc(sizeof(sr_t));
    assertf(r, "out of memory");
    r->s = s;
    r->pos = 0;
    return r;
}

// The reader moves to offset, and its stream with it: a stream's run follows
// its reader the moment it moves (hi_stream.c, move_reader), so a rewind or a
// seek starts the loader on the bytes there now, not at the next read. At the
// very end there's nothing to bring (a read there returns nothing, and leaves
// the stream where it is), so the stream stays.
static void sr_move(sr_t *r, uint32_t offset) {
    r->pos = offset;
    if (offset < hi_stream_size(r->s)) {
        hi_stream_seek(r->s, offset);
    }
}

// The reader is done (video_close, wav64_close): print the stream's stats.
// The stream stays open: it's its opener's to close.
static void sr_close(void *ctx) {
    sr_t *r = ctx;
    hi_stream_stats_t st = hi_stream_stats(r->s);
    debugf("stream %s: transfers=%lu sectors=%lu blocking=%lu try_misses=%lu extents=%lu trace=%08lx\n",
        hi_stream_name(r->s), st.transfers, st.sectors, st.blocking, st.try_misses, st.extents, st.trace);
    free(r);
}

// ---------------------------------------------------------------------------
// video_reader_t

static int sv_read(void *ctx, void *dst, int len) {
    sr_t *r = ctx;
    if (r->pos >= hi_stream_size(r->s)) {
        return VIDEO_READ_END;
    }
    // At most the rest of the current unit: one transfer per call.
    int room = HI_STREAM_UNIT - r->pos % HI_STREAM_UNIT;
    if (len > room) {
        len = room;
    }
    int n = hi_stream_read(r->s, r->pos, dst, len);
    r->pos += n;
    return n;
}

static int sv_try_read(void *ctx, void *dst, int len) {
    sr_t *r = ctx;
    if (r->pos >= hi_stream_size(r->s)) {
        return VIDEO_READ_END;
    }
    int n = hi_stream_try_read(r->s, r->pos, dst, len);
    r->pos += n;
    return n;
}

static int sv_rewind(void *ctx) {
    sr_move(ctx, 0);
    return 0;
}

video_reader_t hi_stream_video_reader(hi_stream_t *s) {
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

static int sa_seek(void *ctx, uint32_t offset) {
    sr_t *r = ctx;
    if (offset > hi_stream_size(r->s)) {
        return -1;
    }
    sr_move(r, offset);
    return 0;
}

static int sa_read(void *ctx, void *dst, int len) {
    sr_t *r = ctx;
    int n = hi_stream_read(r->s, r->pos, dst, len);
    r->pos += n;
    return n;
}

wav64_reader_t hi_stream_wav64_reader(hi_stream_t *s) {
    return (wav64_reader_t){
        .ctx = sr_new(s),
        .seek = sa_seek,
        .read = sa_read,
        .close = sr_close,
    };
}
