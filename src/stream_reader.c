#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <libdragon.h>

#include "stream_reader.h"

// See stream_reader.h.

typedef struct {
    hi_stream_t *s;
    uint32_t pos;           // read position
    char name[64];          // for the stats line
} sr_t;

static sr_t *sr_open(const char *name, const hi_stream_parms_t *parms) {
    if (strncmp(name, "sdhi:/", 6) == 0) {
        name += 6;
    }
    sr_t *r = malloc(sizeof(sr_t));
    assertf(r, "out of memory");
    r->s = hi_stream_open(name, parms);
    r->pos = 0;
    snprintf(r->name, sizeof(r->name), "%s", name);
    return r;
}

static void sr_close(void *ctx) {
    sr_t *r = ctx;
    hi_stream_stats_t st = hi_stream_stats(r->s);
    debugf("stream %s: transfers=%lu sectors=%lu blocking=%lu try_misses=%lu extents=%lu trace=%08lx\n",
        r->name, st.transfers, st.sectors, st.blocking, st.try_misses, st.extents, st.trace);
    hi_stream_close(r->s);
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
    ((sr_t *)ctx)->pos = 0;
    return 0;
}

video_reader_t hi_stream_video_reader(const char *name, const hi_stream_parms_t *parms) {
    return (video_reader_t){
        .ctx = sr_open(name, parms),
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
    r->pos = offset;
    return 0;
}

static int sa_read(void *ctx, void *dst, int len) {
    sr_t *r = ctx;
    int n = hi_stream_read(r->s, r->pos, dst, len);
    r->pos += n;
    return n;
}

wav64_reader_t hi_stream_wav64_reader(const char *name, const hi_stream_parms_t *parms) {
    return (wav64_reader_t){
        .ctx = sr_open(name, parms),
        .seek = sa_seek,
        .read = sa_read,
        .close = sr_close,
    };
}
