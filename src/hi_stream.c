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

// The file is laid out top-down: where a file is on the card; its cache (the
// run); transfers, which bring units from the card into the run; the loader,
// which decides what to transfer next; and last the stream API itself.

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
// Where the file is on the card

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

// --------------------------------------------------------------------------
// The cache: a watermark
//
// The cache holds one run of units going round the circle, from lo up to
// (not including) hi. Transfers always extend it at hi; to make room they
// drop lo, but only behind the read position. So the questions the loader
// asks all the time are arithmetic: the next unit to load is hi, the runway
// is hi minus the read position. A read outside the run (a seek) starts the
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

// The sequence number of the unit the reader is in.
static uint32_t reader_seq(hi_stream_t *s) {
    return seq_of(s, (s->pos / HI_STREAM_UNIT) % s->units);
}

// If the reader has left the run (it's neither in it nor right at its end:
// a seek), start the run over where the reader is. The loader does this for
// every stream before deciding what to load, and a blocking read before it
// loads: both only when no transfer is under way, so a run never starts
// over under a transfer (see Transfers).
static void follow_reader(hi_stream_t *s) {
    uint32_t q = reader_seq(s);
    if (q > s->hi) {
        s->lo = s->hi = q;
    }
}

// Does the stream want a unit loaded? Not if the whole file is cached, nor
// if the run is full of units the reader hasn't passed yet.
static bool wants(hi_stream_t *s) {
    if (s->hi - s->lo >= s->units) {
        return false;
    }
    return s->hi - s->lo < window(s) || s->lo < reader_seq(s);
}

// Milliseconds of playback cached ahead of the read position.
static uint32_t runway_ms(hi_stream_t *s) {
    uint32_t bytes = (s->hi - reader_seq(s)) * HI_STREAM_UNIT;
    uint32_t in = s->pos % HI_STREAM_UNIT;
    bytes -= in < bytes ? in : bytes;
    return (uint32_t)((uint64_t)bytes * 1000 / s->byte_rate);
}

// Make room in the run for k more units at hi, by dropping units at lo that
// the reader has passed. Returns false, dropping nothing, if that isn't
// enough: the run would be full of units the reader hasn't passed.
static bool make_room(hi_stream_t *s, int k) {
    if (s->hi + k - s->lo <= window(s)) {
        return true;
    }
    uint32_t lo = s->hi + k - window(s);
    if (lo > reader_seq(s)) {
        return false;
    }
    s->lo = lo;
    return true;
}

static void trace_add(hi_stream_t *s, uint32_t a, uint32_t b) {
    uint32_t w[2] = { a, b };
    const uint8_t *p = (const uint8_t *)w;
    for (int i = 0; i < (int)sizeof(w); i++) {
        s->stats.trace = (s->stats.trace ^ p[i]) * 16777619u;
    }
}

// --------------------------------------------------------------------------
// Transfers
//
// A transfer brings a few units from the card to the end of one stream's
// run, in two parts, one after the other:
//
//   1. the card read: the card reads the units' sectors into its SD buffer;
//   2. the copy: a DMA from the SD buffer into the stream's slots, after
//      which the run grows to include them.
//
// Both parts run in the background. There is one transfer at a time: the
// card does one read at a time, its buffer holds only the latest read, and
// the next read can't start until the copy is out of the buffer. The story,
// in the order it happens:
//
//   start_transfer     choose what to bring; start the card read
//   start_copy         the card read is done: make room; start the copy
//   end_copy           the copy is done: the run grows
//
// transfer_step moves it along one part without waiting (the loader);
// hi_loader_finish waits for each part in turn, for whoever can't go on
// without the data (a blocking read; opening or closing a stream). The
// state below is touched only by these functions.
//
// While a transfer is under way, its stream's run doesn't move: the
// transfer is the only thing that changes it (making room at lo, growing it
// at hi), and the run starts over only when no transfer is under way
// (follow_reader). So the units still belong at the run's end when they
// arrive. The reader can move, though: room is made only when the units
// arrive, from where the reader is then.

// What a transfer brings: units [first_seq, first_seq + units) of s's run,
// which are file units [first_unit, first_unit + units), on the card at
// sectors [sector, sector + sectors).
typedef struct {
    hi_stream_t *s;
    uint32_t first_seq;         // the run's hi when the transfer was chosen
    uint32_t first_unit;
    int units;
    uint32_t sector, sectors;
} transfer_t;

static struct {
    enum {
        NO_TRANSFER,
        READING_CARD,           // part 1: the card read is under way
        COPYING,                // part 2: the copy is under way
    } state;
    transfer_t t;
    sd_read_t read;
} transfer;

// What a transfer for s would bring: the units after the end of its run, up
// to max_units, as many as can go in one card read and one DMA. Changes
// nothing. It stops early at the end of the file, at the end of a contiguous
// piece of the file on the card, at the end of the slots (so the DMA is one
// piece), or when there would be no more room: the run would be full of
// units the reader hasn't passed. units is 0 if there's nothing to bring.
static transfer_t choose_transfer(hi_stream_t *s, int max_units) {
    if (max_units > MAX_TRANSFER_UNITS) {
        max_units = MAX_TRANSFER_UNITS;
    }
    uint32_t r = reader_seq(s);
    uint32_t first = s->hi % s->units;
    const extent_t *e = extent_of(s, first * HI_STREAM_UNIT);
    uint32_t extent_end = e->offset + e->count * 512;
    uint32_t slot0 = s->hi % s->num_slots;
    uint32_t lo = s->lo;        // where the run would start, once room is made

    int k = 0;
    uint32_t sectors = 0;
    while (k < max_units) {
        uint32_t q = s->hi + k;
        uint32_t u = first + k;
        if (u >= s->units || u * HI_STREAM_UNIT >= extent_end ||
            slot0 + k >= (uint32_t)s->num_slots || q - lo >= s->units) {
            break;
        }
        if (q - lo >= window(s)) {
            if (lo >= r) {
                break;          // full of units the reader still needs
            }
            lo++;               // room: the unit furthest behind would go
        }
        sectors += unit_sectors(s, u);
        k++;
    }
    return (transfer_t){
        .s = s, .first_seq = s->hi, .first_unit = first, .units = k,
        .sector = e->start + (first * HI_STREAM_UNIT - e->offset) / 512,
        .sectors = sectors,
    };
}

// Start a transfer for s of up to max_units units. Returns how many units it
// brings: 0 if there's nothing to bring (then nothing was started).
static int start_transfer(hi_stream_t *s, int max_units) {
    assertf(transfer.state == NO_TRANSFER, "stream: a transfer is already under way");
    transfer_t t = choose_transfer(s, max_units);
    if (t.units == 0) {
        return 0;
    }
    transfer.t = t;
    sd_read_start(&transfer.read, t.sector, t.sectors);
    transfer.state = READING_CARD;
    return t.units;
}

// Part 2 begins: the card read is done. Make room for the units at the end
// of the run, and start copying them into the slots past its end. The run
// doesn't include them until the copy is done, so nothing reads those slots
// meanwhile (the DMA needs that: sd_read_dma_start). If the reader went back
// since the transfer was chosen (a seek inside the run), there may be no
// room left without dropping what it now needs: then the units are dropped
// instead, and the transfer ends here.
static void start_copy(void) {
    transfer_t *t = &transfer.t;
    hi_stream_t *s = t->s;
    assertf(!transfer.read.error, "stream: SD read of %lu sectors at %lu failed",
        t->sectors, t->sector);
    // Closing a stream finishes its transfer first.
    assertf(s->open, "stream: transfer for a closed stream");
    assertf(s->hi == t->first_seq, "stream: the run moved under a transfer");

    if (make_room(s, t->units)) {
        sd_read_dma_start(&transfer.read, slot_data(s, t->first_seq), 0, t->sectors);
        transfer.state = COPYING;
    } else {
        loader_stats.dropped++;
        transfer.state = NO_TRANSFER;
    }
}

// The copy is done: the run grows to include the units, and the transfer
// is over.
static void end_copy(void) {
    transfer_t *t = &transfer.t;
    hi_stream_t *s = t->s;
    s->hi += t->units;
    s->stats.transfers++;
    s->stats.sectors += t->sectors;
    trace_add(s, t->first_unit, t->units);
    transfer.state = NO_TRANSFER;
}

// Move the transfer under way along one part, if it can go on without
// waiting. Returns true if it did.
static bool transfer_step(void) {
    if (transfer.state == READING_CARD && sd_read_ready(&transfer.read)) {
        start_copy();
        return true;
    } else if (transfer.state == COPYING && sd_read_dma_ready(&transfer.read)) {
        end_copy();
        return true;
    }
    return false;
}

// The same, waiting for each part: when this returns, no transfer is under
// way. For blocking reads, and for opening and closing streams.
void hi_loader_finish(void) {
    if (transfer.state == READING_CARD) {
        sd_read_wait(&transfer.read);       // start_copy checks the error
        start_copy();
    }
    if (transfer.state == COPYING) {
        sd_read_dma_wait(&transfer.read);
        end_copy();
    }
}

bool hi_loader_busy(void) {
    return transfer.state != NO_TRANSFER;
}

static bool transfer_is_for(hi_stream_t *s) {
    return transfer.state != NO_TRANSFER && transfer.t.s == s;
}

// --------------------------------------------------------------------------
// The loader

hi_loader_stats_t hi_loader_stats(void) {
    return loader_stats;
}

// The stream that most needs a unit: the one with the least runway, among
// those that want one. NULL if none does. Each stream's run follows its
// reader first, so a stream that seeked is ranked from where it is now.
static hi_stream_t *neediest_stream(void) {
    hi_stream_t *best = NULL;
    uint32_t best_runway = 0;
    for (int i = 0; i < HI_STREAM_MAX; i++) {
        hi_stream_t *s = &streams[i];
        if (!s->open) {
            continue;
        }
        follow_reader(s);
        if (!wants(s)) {
            continue;
        }
        uint32_t r = runway_ms(s);
        if (!best || r < best_runway) {
            best = s;
            best_runway = r;
        }
    }
    return best;
}

// If a transfer is under way, move it along; otherwise start one for the
// stream that needs it most. Returns true if it did either.
static bool loader_poll(void) {
    if (hi_loader_busy()) {
        return transfer_step();
    } else {
        hi_stream_t *s = neediest_stream();
        return s != NULL && start_transfer(s, PREFETCH_UNITS) > 0;
    }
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

// --------------------------------------------------------------------------
// Opening and closing

hi_stream_t *hi_stream_open(const char *name, const hi_stream_parms_t *parms) {
    // Opening maps the file through FatFs, which reads the card: no transfer
    // may be under way.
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

void hi_stream_close(hi_stream_t *s) {
    if (transfer_is_for(s)) {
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
        // Missing. A transfer under way might be bringing it: finish that
        // first (the card does one read at a time anyway).
        if (hi_loader_busy()) {
            hi_loader_finish();
            continue;
        }
        // Still missing: the unit at offset + done, which is hi once the run
        // follows the reader (it continues up to it, or starts over there).
        // Bring it now, at least the minimum, and enough for the rest of the
        // request if it fits in one transfer.
        follow_reader(s);
        uint32_t last = (offset + len - 1) / HI_STREAM_UNIT;
        int want = last - (offset + done) / HI_STREAM_UNIT + 1;
        if (want < BLOCKING_MIN_UNITS) want = BLOCKING_MIN_UNITS;
        int got = start_transfer(s, want);
        assertf(got > 0, "stream: no room to load at %lu", offset + done);
        hi_loader_finish();
        s->stats.blocking++;
    }
    return done;
}
