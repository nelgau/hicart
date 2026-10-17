#include <stdio.h>
#include <malloc.h>
#include <libdragon.h>
#include <fatfs/ff.h>

#include "hi_stream.h"
#include "sd_card.h"
#include "sdhi.h"

// See hi_stream.h for the model. Sizes (DESIGN.md "Stream"):
#define UNIT_SECTORS            (HI_STREAM_UNIT / 512)
#define PREFETCH_UNITS          1       // units per prefetch transfer (8 sectors)
#define BLOCKING_MIN_UNITS      1       // units per blocking transfer, at least
#define MAX_TRANSFER_UNITS      (SD_BUFFER_SECTORS / UNIT_SECTORS)
#define MAX_EXTENTS             32      // contiguous runs per file

#define DEFAULT_UNITS           16
#define DEFAULT_BYTE_RATE       (64 * 1024)

// A contiguous run of the file on the card.
typedef struct {
    uint32_t offset;            // file offset of its first byte (cluster aligned)
    uint32_t start;             // card sector holding that byte
    uint32_t count;             // sectors in the run
} extent_t;

#define SLOT_EMPTY              (-1)
#define SLOT_CLAIMED            (-2)    // being loaded (inside load())

typedef struct {
    uint8_t *data;              // HI_STREAM_UNIT bytes, cache-line aligned
    int32_t unit;               // which unit of the file it holds, or SLOT_*
} slot_t;

struct hi_stream_s {
    bool open;
    uint32_t size;              // file size in bytes
    uint32_t units;             // units in the file
    extent_t ext[MAX_EXTENTS];
    int num_ext;

    slot_t slots[HI_STREAM_MAX_UNITS];
    int num_slots;

    uint32_t pos;               // read position: the start of the last read
                                // (consumers may re-read some of what they
                                // just read: wav64's VADPCM reads 576 bytes
                                // and moves on by ~265, so the window starts
                                // where the last read did)
    uint32_t byte_rate;

    hi_stream_stats_t stats;
};

static hi_stream_t streams[HI_STREAM_MAX];
static uint8_t *pool;           // HI_STREAM_MAX * HI_STREAM_MAX_UNITS units, allocated once

// --------------------------------------------------------------------------
// Opening: where the file is on the card

static void add_extent(hi_stream_t *s, uint32_t offset, uint32_t start, uint32_t count) {
    if (s->num_ext > 0) {
        extent_t *e = &s->ext[s->num_ext - 1];
        if (e->start + e->count == start) {
            e->count += count;
            return;
        }
    }
    assertf(s->num_ext < MAX_EXTENTS, "stream: file in more than %d pieces", MAX_EXTENTS);
    s->ext[s->num_ext++] = (extent_t){ offset, start, count };
}

// Walk the file's cluster chain once, through FatFs, and keep it as a list of
// contiguous runs. After this, finding a sector is arithmetic: no FatFs in
// the data path.
static void map_file(hi_stream_t *s, const char *name) {
    char path[128];
    int n = snprintf(path, sizeof(path), "%d:/%s", sdhi_volume(), name);
    assertf(n > 0 && n < (int)sizeof(path), "stream: name too long: %s", name);

    FIL fil;
    FRESULT res = f_open(&fil, path, FA_READ);
    assertf(res == FR_OK, "stream: can't open %s (FatFs error %d)", name, res);

    s->size = f_size(&fil);
    s->units = (s->size + HI_STREAM_UNIT - 1) / HI_STREAM_UNIT;

    FATFS *fs = fil.obj.fs;
    uint32_t cluster_bytes = fs->csize * 512;
    assertf(cluster_bytes % HI_STREAM_UNIT == 0,
        "stream: %lu-byte clusters aren't a multiple of %d", cluster_bytes, HI_STREAM_UNIT);

    for (uint32_t off = 0; off < s->size; off += cluster_bytes) {
        // Seeking inside the cluster (not to its first byte) makes FatFs
        // follow the chain to it: fil.clust is then the cluster holding off.
        res = f_lseek(&fil, off + 1);
        assertf(res == FR_OK, "stream: seek in %s failed (FatFs error %d)", name, res);
        uint32_t sector = fs->database + (fil.clust - 2) * fs->csize;
        add_extent(s, off, sector, fs->csize);
    }
    f_close(&fil);
    s->stats.extents = s->num_ext;
}

hi_stream_t *hi_stream_open(const char *name, const hi_stream_parms_t *parms) {
    if (!pool) {
        pool = memalign(16, HI_STREAM_MAX * HI_STREAM_MAX_UNITS * HI_STREAM_UNIT);
        assertf(pool, "stream: out of memory for the cache");
    }

    int idx = 0;
    while (idx < HI_STREAM_MAX && streams[idx].open) {
        idx++;
    }
    assertf(idx < HI_STREAM_MAX, "stream: more than %d open", HI_STREAM_MAX);

    hi_stream_t *s = &streams[idx];
    *s = (hi_stream_t){0};
    s->open = true;
    s->num_slots = parms && parms->units > 0 ? parms->units : DEFAULT_UNITS;
    assertf(s->num_slots <= HI_STREAM_MAX_UNITS, "stream: %d units (max %d)",
        s->num_slots, HI_STREAM_MAX_UNITS);
    s->byte_rate = parms && parms->byte_rate > 0 ? parms->byte_rate : DEFAULT_BYTE_RATE;
    s->stats.trace = 2166136261u;

    uint8_t *mine = pool + idx * HI_STREAM_MAX_UNITS * HI_STREAM_UNIT;
    for (int i = 0; i < s->num_slots; i++) {
        s->slots[i] = (slot_t){ mine + i * HI_STREAM_UNIT, SLOT_EMPTY };
    }

    map_file(s, name);
    return s;
}

void hi_stream_close(hi_stream_t *s) {
    s->open = false;
}

uint32_t hi_stream_size(hi_stream_t *s) {
    return s->size;
}

hi_stream_stats_t hi_stream_stats(hi_stream_t *s) {
    return s->stats;
}

// --------------------------------------------------------------------------
// The cache

static slot_t *find(hi_stream_t *s, uint32_t unit) {
    for (int i = 0; i < s->num_slots; i++) {
        if (s->slots[i].unit == (int32_t)unit) {
            return &s->slots[i];
        }
    }
    return NULL;
}

// How far unit is ahead of the read position, going around the circle.
static uint32_t ahead(hi_stream_t *s, uint32_t unit) {
    uint32_t pos_unit = (s->pos / HI_STREAM_UNIT) % s->units;
    return (unit + s->units - pos_unit) % s->units;
}

// The units the cache is trying to hold: from the read position on, as many
// as there are slots (or the whole file, if it's smaller).
static uint32_t window(hi_stream_t *s) {
    return (uint32_t)s->num_slots < s->units ? (uint32_t)s->num_slots : s->units;
}

// A slot to load into: an empty one, else the one holding the unit furthest
// behind the read position, as long as that unit is outside the window.
// NULL if every slot holds a unit the cache still wants.
static slot_t *victim(hi_stream_t *s) {
    slot_t *best = NULL;
    uint32_t best_ahead = 0;
    for (int i = 0; i < s->num_slots; i++) {
        slot_t *sl = &s->slots[i];
        if (sl->unit == SLOT_EMPTY) {
            return sl;
        }
        if (sl->unit == SLOT_CLAIMED) {
            continue;
        }
        uint32_t a = ahead(s, sl->unit);
        if (a >= window(s) && (!best || a < best_ahead)) {
            // Outside the window, the smallest "ahead" is furthest behind.
            best = sl;
            best_ahead = a;
        }
    }
    return best;
}

static const extent_t *extent_of(hi_stream_t *s, uint32_t offset) {
    for (int i = s->num_ext - 1; i >= 0; i--) {
        if (s->ext[i].offset <= offset) {
            return &s->ext[i];
        }
    }
    assertf(0, "stream: offset %lu not mapped", offset);
    return NULL;
}

static uint32_t unit_sectors(hi_stream_t *s, uint32_t unit) {
    uint32_t start = unit * HI_STREAM_UNIT;
    uint32_t len = s->size - start < HI_STREAM_UNIT ? s->size - start : HI_STREAM_UNIT;
    return (len + 511) / 512;
}

static void trace_add(hi_stream_t *s, uint32_t a, uint32_t b) {
    uint32_t w[2] = { a, b };
    const uint8_t *p = (const uint8_t *)w;
    for (int i = 0; i < (int)sizeof(w); i++) {
        s->stats.trace = (s->stats.trace ^ p[i]) * 16777619u;
    }
}

// Load units [unit, unit + n) with one SD read, at most: stops early at the
// end of the file, the end of a contiguous run on the card, a unit already
// cached, or when no slot is free. Returns the number of units loaded.
static int load(hi_stream_t *s, uint32_t unit, int n) {
    if (n > MAX_TRANSFER_UNITS) {
        n = MAX_TRANSFER_UNITS;
    }
    const extent_t *e = extent_of(s, unit * HI_STREAM_UNIT);
    uint32_t extent_end = e->offset + e->count * 512;

    slot_t *dst[MAX_TRANSFER_UNITS];
    int k = 0;
    uint32_t sectors = 0;
    while (k < n) {
        uint32_t u = unit + k;
        if (u >= s->units || u * HI_STREAM_UNIT >= extent_end || find(s, u)) {
            break;
        }
        slot_t *sl = victim(s);
        if (!sl) {
            break;
        }
        sl->unit = SLOT_CLAIMED;    // not a victim again in this loop
        dst[k++] = sl;
        sectors += unit_sectors(s, u);
    }
    if (k == 0) {
        return 0;
    }

    uint32_t sector = e->start + (unit * HI_STREAM_UNIT - e->offset) / 512;
    sd_read_t r;
    sd_read_start(&r, sector, sectors);
    bool err = sd_read_wait(&r);
    assertf(!err, "stream: SD read of %lu sectors at %lu failed", sectors, sector);

    uint32_t first = 0;
    for (int i = 0; i < k; i++) {
        uint32_t ns = unit_sectors(s, unit + i);
        sd_read_dma(&r, dst[i]->data, first, ns);
        dst[i]->unit = unit + i;
        first += ns;
    }

    s->stats.transfers++;
    s->stats.sectors += sectors;
    trace_add(s, unit, k);
    return k;
}

// The first unit in the window that isn't cached, or -1 if none.
static int32_t first_missing(hi_stream_t *s) {
    uint32_t pos_unit = (s->pos / HI_STREAM_UNIT) % s->units;
    for (uint32_t i = 0; i < window(s); i++) {
        uint32_t u = (pos_unit + i) % s->units;
        if (!find(s, u)) {
            return u;
        }
    }
    return -1;
}

// Milliseconds of playback cached contiguously ahead of the read position.
static uint32_t runway_ms(hi_stream_t *s) {
    uint32_t pos_unit = (s->pos / HI_STREAM_UNIT) % s->units;
    uint32_t bytes = 0;
    for (uint32_t i = 0; i < window(s); i++) {
        if (!find(s, (pos_unit + i) % s->units)) {
            break;
        }
        bytes += HI_STREAM_UNIT;
    }
    bytes -= s->pos % HI_STREAM_UNIT < bytes ? s->pos % HI_STREAM_UNIT : bytes;
    return (uint32_t)((uint64_t)bytes * 1000 / s->byte_rate);
}

// --------------------------------------------------------------------------
// Reading

static int copy_cached(hi_stream_t *s, uint32_t offset, uint8_t *dst, int len) {
    int done = 0;
    while (done < len && offset + done < s->size) {
        uint32_t o = offset + done;
        slot_t *sl = find(s, o / HI_STREAM_UNIT);
        if (!sl) {
            break;
        }
        uint32_t in = o % HI_STREAM_UNIT;
        int n = HI_STREAM_UNIT - in;
        if (n > len - done) n = len - done;
        if (n > (int)(s->size - o)) n = s->size - o;
        memcpy(dst + done, sl->data + in, n);
        done += n;
    }
    if (done > 0) {
        s->pos = offset;
    }
    return done;
}

int hi_stream_try_read(hi_stream_t *s, uint32_t offset, void *dst, int len) {
    int n = copy_cached(s, offset, dst, len);
    if (n == 0 && offset < s->size && len > 0) {
        s->stats.try_misses++;
    }
    return n;
}

int hi_stream_read(hi_stream_t *s, uint32_t offset, void *dst, int len) {
    uint8_t *d = dst;
    int done = 0;
    if (offset >= s->size) {
        return 0;
    }
    if (len > (int)(s->size - offset)) {
        len = s->size - offset;
    }
    // The read position moves to the request first, so the load below picks
    // victims relative to it.
    s->pos = offset;
    while (done < len) {
        int n = copy_cached(s, offset + done, d + done, len - done);
        done += n;
        if (done == len) {
            break;
        }
        // Missing: load from here, at least the minimum, and enough for the
        // rest of the request if it fits in one transfer.
        uint32_t unit = (offset + done) / HI_STREAM_UNIT;
        uint32_t last = (offset + len - 1) / HI_STREAM_UNIT;
        int want = last - unit + 1;
        if (want < BLOCKING_MIN_UNITS) want = BLOCKING_MIN_UNITS;
        int got = load(s, unit, want);
        assertf(got > 0, "stream: no room to load unit %lu", unit);
        s->stats.blocking++;
    }
    return done;
}

static hi_loader_stats_t loader_stats;

hi_loader_stats_t hi_loader_stats(void) {
    return loader_stats;
}

static bool loader_poll(void) {
    hi_stream_t *best = NULL;
    uint32_t best_runway = 0;
    for (int i = 0; i < HI_STREAM_MAX; i++) {
        hi_stream_t *s = &streams[i];
        if (!s->open || first_missing(s) < 0 || !victim(s)) {
            continue;
        }
        uint32_t r = runway_ms(s);
        if (!best || r < best_runway) {
            best = s;
            best_runway = r;
        }
    }
    if (!best) {
        return false;
    }
    return load(best, first_missing(best), PREFETCH_UNITS) > 0;
}

bool hi_loader_poll(void) {
    uint32_t t0 = TICKS_READ();
    bool loaded = loader_poll();
    uint32_t dt = TICKS_READ() - t0;
    if (loaded) {
        loader_stats.loaded++;
        loader_stats.loaded_ticks += dt;
    } else {
        loader_stats.idle++;
        loader_stats.idle_ticks += dt;
    }
    return loaded;
}
