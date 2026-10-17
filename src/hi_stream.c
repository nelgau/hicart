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

struct hi_stream_s {
    bool open;
    uint32_t size;              // file size in bytes
    uint32_t units;             // units in the file
    extent_t ext[MAX_EXTENTS];
    int num_ext;

    // The cache: one run of units, [lo, hi), counted going round the circle
    // (sequence numbers only grow; unit q of the run is file unit q % units,
    // in slot q % num_slots). hi is the first unit not loaded yet.
    uint8_t *slots;             // num_slots units, contiguous
    int num_slots;
    uint32_t lo, hi;

    uint32_t pos;               // read position: the start of the last read
                                // (consumers may re-read some of what they
                                // just read: wav64's VADPCM reads 576 bytes
                                // and moves on by ~265, so the run keeps
                                // everything from where the last read began)
    uint32_t byte_rate;

    hi_stream_stats_t stats;
};

static hi_stream_t streams[HI_STREAM_MAX];
static hi_loader_stats_t loader_stats;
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
    // Opening maps the file through FatFs, which reads the card: nothing
    // may be in flight.
    hi_loader_finish();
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

    s->slots = pool + idx * HI_STREAM_MAX_UNITS * HI_STREAM_UNIT;

    map_file(s, name);
    return s;
}

static bool in_flight_for(hi_stream_t *s);

void hi_stream_close(hi_stream_t *s) {
    if (in_flight_for(s)) {
        hi_loader_finish();
    }
    s->open = false;
}

uint32_t hi_stream_size(hi_stream_t *s) {
    return s->size;
}

hi_stream_stats_t hi_stream_stats(hi_stream_t *s) {
    return s->stats;
}

// --------------------------------------------------------------------------
// The cache: a watermark
//
// The cache holds one run of units going round the circle, from lo up to
// (not including) hi. Loads always extend it at hi; to make room they drop
// lo, but only behind the read position. So the questions the loader asks
// all the time are arithmetic: the next unit to load is hi, the runway is
// hi minus the read position. A read outside the run (a seek) starts the
// run over at the reader.

// How many units the run may hold: the slots, or the whole file if smaller.
static uint32_t window(hi_stream_t *s) {
    return (uint32_t)s->num_slots < s->units ? (uint32_t)s->num_slots : s->units;
}

// The sequence number, at or after lo, of the file's unit u.
static uint32_t seq_of(hi_stream_t *s, uint32_t u) {
    return s->lo + (u + s->units - s->lo % s->units) % s->units;
}

static uint8_t *slot_data(hi_stream_t *s, uint32_t q) {
    return s->slots + (q % s->num_slots) * HI_STREAM_UNIT;
}

// The read position's sequence number. If the reader is outside the run
// (neither in it nor right at its end), the run starts over where it is.
static uint32_t reader_seq(hi_stream_t *s) {
    uint32_t q = seq_of(s, (s->pos / HI_STREAM_UNIT) % s->units);
    if (q > s->hi) {
        s->lo = s->hi = q;
    }
    return q;
}

// Does the stream want a unit loaded? Not if the whole file is cached, nor
// if the run is full of units the reader hasn't passed yet.
static bool wants(hi_stream_t *s) {
    uint32_t r = reader_seq(s);
    if (s->hi - s->lo >= s->units) {
        return false;
    }
    return s->hi - s->lo < window(s) || s->lo < r;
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

// A transfer: k units at the end of a stream's run, one SD read and one DMA.
typedef struct {
    hi_stream_t *s;
    uint32_t seq;               // the run's hi when it was planned: its first unit
    uint32_t first;             // the first unit's place in the file
    int k;
    uint32_t sector, sectors;
} transfer_t;

// Plan extending the run at hi by up to n units, claiming the room (dropping
// units behind the reader): stops early at the end of the file, the end of a
// contiguous run on the card, the end of the slots (so the DMA is one
// piece), or when the run is full of units the reader hasn't passed. Returns
// the number of units (0: nothing to load).
static int plan(hi_stream_t *s, int n, transfer_t *t) {
    if (n > MAX_TRANSFER_UNITS) {
        n = MAX_TRANSFER_UNITS;
    }
    uint32_t r = reader_seq(s);
    uint32_t first = s->hi % s->units;
    const extent_t *e = extent_of(s, first * HI_STREAM_UNIT);
    uint32_t extent_end = e->offset + e->count * 512;
    uint32_t slot0 = s->hi % s->num_slots;

    int k = 0;
    uint32_t sectors = 0;
    while (k < n) {
        uint32_t q = s->hi + k;
        uint32_t u = first + k;
        if (u >= s->units || u * HI_STREAM_UNIT >= extent_end ||
            slot0 + k >= (uint32_t)s->num_slots || q - s->lo >= s->units) {
            break;
        }
        if (q - s->lo >= window(s)) {
            if (s->lo >= r) {
                break;              // full of units the reader still needs
            }
            s->lo++;                // drop the unit furthest behind
        }
        sectors += unit_sectors(s, u);
        k++;
    }
    if (k == 0) {
        return 0;
    }
    *t = (transfer_t){
        .s = s, .seq = s->hi, .first = first, .k = k,
        .sector = e->start + (first * HI_STREAM_UNIT - e->offset) / 512,
        .sectors = sectors,
    };
    return k;
}

// The card's data is in the SD buffer: DMA it into the run and extend it.
static void land(const transfer_t *t, sd_read_t *rd) {
    hi_stream_t *s = t->s;
    sd_read_dma(rd, slot_data(s, t->seq), 0, t->sectors);
    s->hi += t->k;
    s->stats.transfers++;
    s->stats.sectors += t->sectors;
    trace_add(s, t->first, t->k);
}

// Load synchronously: plan, read, wait, land. For blocking reads, with no
// transfer in flight (see hi_loader_finish). Returns the units loaded.
static int load(hi_stream_t *s, int n) {
    transfer_t t;
    if (!plan(s, n, &t)) {
        return 0;
    }
    sd_read_t rd;
    sd_read_start(&rd, t.sector, t.sectors);
    bool err = sd_read_wait(&rd);
    assertf(!err, "stream: SD read of %lu sectors at %lu failed", t.sectors, t.sector);
    land(&t, &rd);
    return t.k;
}

// Milliseconds of playback cached ahead of the read position.
static uint32_t runway_ms(hi_stream_t *s) {
    uint32_t r = reader_seq(s);
    uint32_t bytes = (s->hi - r) * HI_STREAM_UNIT;
    uint32_t in = s->pos % HI_STREAM_UNIT;
    bytes -= in < bytes ? in : bytes;
    return (uint32_t)((uint64_t)bytes * 1000 / s->byte_rate);
}

// --------------------------------------------------------------------------
// Reading

// Copy what's cached from offset on, stopping at the first unit that isn't.
static int copy_cached(hi_stream_t *s, uint32_t offset, uint8_t *dst, int len) {
    int done = 0;
    while (done < len && offset + done < s->size) {
        uint32_t o = offset + done;
        uint32_t q = seq_of(s, o / HI_STREAM_UNIT);
        if (q >= s->hi) {
            break;
        }
        uint32_t in = o % HI_STREAM_UNIT;
        int n = HI_STREAM_UNIT - in;
        if (n > len - done) n = len - done;
        if (n > (int)(s->size - o)) n = s->size - o;
        memcpy(dst + done, slot_data(s, q) + in, n);
        done += n;
    }
    return done;
}

int hi_stream_try_read(hi_stream_t *s, uint32_t offset, void *dst, int len) {
    if (offset >= s->size || len <= 0) {
        return 0;
    }
    // The reader is here now, even if nothing's cached yet: that's where the
    // loader should bring data.
    s->pos = offset;
    int n = copy_cached(s, offset, dst, len);
    if (n == 0) {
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
    s->pos = offset;
    while (done < len) {
        int n = copy_cached(s, offset + done, d + done, len - done);
        done += n;
        if (done == len) {
            break;
        }
        // Missing. A transfer in flight might be bringing it: land that
        // first (the card does one read at a time anyway).
        if (hi_loader_busy()) {
            hi_loader_finish();
            continue;
        }
        // Still missing: the unit at offset + done, which is hi (the run
        // continues up to it, or starts over at the reader). Load from
        // there, at least the minimum, and enough for the rest of the
        // request if it fits in one transfer.
        reader_seq(s);
        uint32_t last = (offset + len - 1) / HI_STREAM_UNIT;
        int want = last - (offset + done) / HI_STREAM_UNIT + 1;
        if (want < BLOCKING_MIN_UNITS) want = BLOCKING_MIN_UNITS;
        int got = load(s, want);
        assertf(got > 0, "stream: no room to load at %lu", offset + done);
        s->stats.blocking++;
    }
    return done;
}

// --------------------------------------------------------------------------
// The loader

hi_loader_stats_t hi_loader_stats(void) {
    return loader_stats;
}

// One transfer in flight at most: the card does one read at a time, and its
// buffer holds only the latest read.
static struct {
    bool busy;
    transfer_t t;
    sd_read_t rd;
} flight;

bool hi_loader_busy(void) {
    return flight.busy;
}

static bool in_flight_for(hi_stream_t *s) {
    return flight.busy && flight.t.s == s;
}

// The read in flight has finished: land it, unless its stream was closed or
// its run started over (a seek) in the meantime; then the data is dropped.
static void flight_land(void) {
    bool err = sd_read_wait(&flight.rd);
    assertf(!err, "stream: SD read of %lu sectors at %lu failed", flight.t.sectors, flight.t.sector);
    hi_stream_t *s = flight.t.s;
    if (s->open && s->hi == flight.t.seq) {
        land(&flight.t, &flight.rd);
    } else {
        loader_stats.dropped++;
    }
    flight.busy = false;
}

void hi_loader_finish(void) {
    if (flight.busy) {
        flight_land();
    }
}

static bool loader_poll(void) {
    // A transfer in flight: land it once the card is done; until then,
    // there's nothing to do.
    if (flight.busy) {
        if (!sd_read_ready(&flight.rd)) {
            return false;
        }
        flight_land();
        return true;
    }

    hi_stream_t *best = NULL;
    uint32_t best_runway = 0;
    for (int i = 0; i < HI_STREAM_MAX; i++) {
        hi_stream_t *s = &streams[i];
        if (!s->open || !wants(s)) {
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
    // Start the read and return: a later poll lands it.
    if (!plan(best, PREFETCH_UNITS, &flight.t)) {
        return false;
    }
    sd_read_start(&flight.rd, flight.t.sector, flight.t.sectors);
    flight.busy = true;
    return true;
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
