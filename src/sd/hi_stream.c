#include <stdio.h>
#include <string.h>
#include <libdragon.h>
#include <fatfs/ff.h>

#include "sd/hi_stream.h"
#include "sd/sd_card.h"
#include "sd/sdhi.h"

// See hi_stream.h for the model. Sizes (DESIGN.md "Stream"):
#define UNIT_SECTORS            (HI_STREAM_UNIT / 512)
#define PREFETCH_UNITS          1       // units per prefetch transfer (8 sectors)
#define BLOCKING_MIN_UNITS      1       // units per blocking transfer, at least
#define MAX_TRANSFER_UNITS      (SD_BUFFER_SECTORS / UNIT_SECTORS)
#define MAX_EXTENTS             32      // contiguous runs per file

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
    char name[48];              // the file, for logs
    uint32_t size;              // file size in bytes
    uint32_t file_units;        // units in the file
    extent_t ext[MAX_EXTENTS];
    int num_ext;

    // The cache (see "The cache" below): the slots, and the run of the file
    // they hold.
    uint8_t *slots;             // num_slots units, contiguous (the opener's memory)
    uint32_t num_slots;
    struct {
        uint32_t first_unit;    // the file unit it starts at       (U)
        uint32_t first_slot;    // the slot holding that unit       (S)
        uint32_t length;        // how many units it holds          (N)
    } run;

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
    s->file_units = (s->size + HI_STREAM_UNIT - 1) / HI_STREAM_UNIT;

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

// The piece of the file on the card that holds file unit u. Extents are
// whole clusters, and a cluster is a whole number of units, so a unit is
// never split between two extents.
static const extent_t *extent_of(hi_stream_t *s, uint32_t u) {
    uint32_t offset = u * HI_STREAM_UNIT;
    for (int i = s->num_ext - 1; i >= 0; i--) {
        if (s->ext[i].offset <= offset) {
            return &s->ext[i];
        }
    }
    assertf(0, "stream: offset %lu not mapped", offset);
    return NULL;
}

// The card sector where file unit u begins.
static uint32_t sector_of(hi_stream_t *s, uint32_t u) {
    const extent_t *e = extent_of(s, u);
    return e->start + (u * HI_STREAM_UNIT - e->offset) / 512;
}

// How many units from u to the end of the piece of the file on the card
// that holds it.
static uint32_t units_to_extent_end(hi_stream_t *s, uint32_t u) {
    const extent_t *e = extent_of(s, u);
    return (e->offset + e->count * 512) / HI_STREAM_UNIT - u;
}

// How many sectors hold n units from u: n whole units, except that the
// file's last unit is usually shorter.
static uint32_t sectors_of(hi_stream_t *s, uint32_t u, uint32_t n) {
    uint32_t start = u * HI_STREAM_UNIT;
    uint32_t end = (u + n) * HI_STREAM_UNIT;
    if (end > s->size) {
        end = s->size;
    }
    return (end - start + 511) / 512;
}

// --------------------------------------------------------------------------
// The cache
//
// A stream caches one run of the file: a window of consecutive units,
// run.length long, starting at file unit run.first_unit. The run goes round
// the file, which is a circle: after its last unit comes unit 0 again. So a
// run near the end of a looping clip holds the end and the start together
// (units 8, 9, 0, 1 of a 10-unit file), and when the clip loops, the reader
// just reads on.
//
// The run sits in the slots, which are a circle too, of a different size.
// The run's first unit is in slot run.first_slot, and each unit after it in
// the next slot, going round. So a unit's slot is first_slot plus how far
// the unit is from first_unit; not the unit's own number modulo num_slots,
// which would collide where the run crosses the end of the file: with 4
// slots, units 8, 9, 0, 1 would land in slots 0, 1, 0, 1, and unit 0 would
// overwrite unit 8.
//
// So everything is measured as "how far forward from the run's first unit",
// going round the file (units_forward). The state is three numbers, each in
// a known range: first_unit < file_units, first_slot < num_slots, length <=
// window. Nothing grows without bound. Three things change them:
//
//   - a transfer ends: the run grows at its end (length += n);
//   - room is made for a transfer: units the reader has passed are dropped
//     from the run's front (first_unit and first_slot move forward, length
//     shrinks by as much);
//   - the reader moves outside the run (a seek): the run starts over, empty,
//     at the reader, right then (move_reader, under Reading).
//
// So the reader is always in the run or right at its end: 0 <= its distance
// from first_unit <= length. A seek starts the run over at the reader the
// moment it happens (distance 0, length 0); growing the run only moves its
// end away from the reader; and room is made only from units the reader has
// passed (room()), so its distance shrinks by exactly as much as the length.
// reader_distance checks it.
//
// (In our notes: U is first_unit, S is first_slot, N is length.)

// How many units the run may hold: the slots, or the whole file if smaller.
static uint32_t window(hi_stream_t *s) {
    return s->num_slots < s->file_units ? s->num_slots : s->file_units;
}

// How many units forward from file unit a to file unit b, going round the
// file: 0 .. file_units - 1.
static uint32_t units_forward(hi_stream_t *s, uint32_t a, uint32_t b) {
    return b >= a ? b - a : b + s->file_units - a;
}

// The file unit right after the run's end, where the next transfer's units
// go, and the slot it goes in.
static uint32_t end_unit(hi_stream_t *s) {
    return (s->run.first_unit + s->run.length) % s->file_units;
}

static uint32_t end_slot(hi_stream_t *s) {
    return (s->run.first_slot + s->run.length) % s->num_slots;
}

static uint8_t *slot_data(hi_stream_t *s, uint32_t slot) {
    return s->slots + slot * HI_STREAM_UNIT;
}

// The file unit the reader is in, and how far into the run that is: less
// than the length if it's in the run, equal if it's right at its end. Never
// more (see above).
static uint32_t reader_unit(hi_stream_t *s) {
    return s->pos / HI_STREAM_UNIT;
}

static uint32_t reader_distance(hi_stream_t *s) {
    uint32_t d = units_forward(s, s->run.first_unit, reader_unit(s));
    assertf(d <= s->run.length, "stream: the reader is outside the run (%lu > %lu)",
        d, s->run.length);
    return d;
}

// Start the run over, empty, at file unit u. An empty run can sit anywhere in
// the slots; it starts at slot 0, so the first transfer isn't cut short at
// the slots' end.
static void start_run_over(hi_stream_t *s, uint32_t u) {
    s->run.first_unit = u;
    s->run.first_slot = 0;
    s->run.length = 0;
}

// How many more units the run can take at its end. It holds at most window
// units and may drop the ones the reader has passed, so: the window, minus
// the units from the reader to the run's end. When the whole file fits in the
// slots nothing ever needs to go: then it's just the units not cached yet.
static uint32_t room(hi_stream_t *s) {
    if (window(s) == s->file_units) {
        return s->file_units - s->run.length;
    }
    return window(s) - s->run.length + reader_distance(s);
}

// Make room for n more units at the run's end, dropping as many units from
// its front as that takes (all of them behind the reader, by room()).
// Returns false, dropping nothing, if there isn't room.
static bool make_room(hi_stream_t *s, uint32_t n) {
    if (n > room(s)) {
        return false;
    }
    uint32_t len = s->run.length;
    uint32_t drop = len + n > window(s) ? len + n - window(s) : 0;
    s->run.first_unit = (s->run.first_unit + drop) % s->file_units;
    s->run.first_slot = (s->run.first_slot + drop) % s->num_slots;
    s->run.length = len - drop;
    return true;
}

// Bytes cached from the read position on, to the run's end: whole units
// after the reader's, and the rest of the reader's own. The file's last unit
// is usually shorter than a unit.
static uint32_t cached_ahead(hi_stream_t *s) {
    uint32_t bytes = 0;
    uint32_t u = reader_unit(s);
    for (uint32_t d = reader_distance(s); d < s->run.length; d++) {
        uint32_t start = u * HI_STREAM_UNIT;
        bytes += s->size - start < HI_STREAM_UNIT ? s->size - start : HI_STREAM_UNIT;
        u = (u + 1) % s->file_units;
    }
    uint32_t in = s->pos % HI_STREAM_UNIT;
    return bytes > in ? bytes - in : 0;
}

// Milliseconds of playback cached ahead of the read position. For a reader
// in the run, or right at its end.
static uint32_t runway_ms(hi_stream_t *s) {
    uint32_t bytes = (s->run.length - reader_distance(s)) * HI_STREAM_UNIT;
    uint32_t in = s->pos % HI_STREAM_UNIT;
    bytes -= in < bytes ? in : bytes;
    return (uint32_t)((uint64_t)bytes * 1000 / s->byte_rate);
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
// transfer's state is touched only by these functions, and by
// abandon_transfer_for.
//
// The reader can move while a transfer is under way. Inside the run, that
// only matters for room, which is made when the units arrive, from where the
// reader is then. Outside the run (a seek), the run starts over at the
// reader and the transfer is abandoned: its units belong to the old run, so
// they're thrown away when it's done (abandon_transfer_for). Otherwise the
// transfer is the only thing that changes its stream's run (making room at
// the front, growing it at the end), so its units still belong at the run's
// end when they arrive.

// The transfer: there is only ever one, under way or not.
static struct {
    enum {
        NO_TRANSFER,
        READING_CARD,           // part 1: the card read is under way
        COPYING,                // part 2: the copy is under way
    } state;
    hi_stream_t *stream;        // whose run it brings units to
    uint32_t first_unit;        // the file units it brings:
    uint32_t num_units;         //   [first_unit, first_unit + num_units)
    uint32_t first_sector;      // where they are on the card:
    uint32_t num_sectors;       //   [first_sector, first_sector + num_sectors)
    bool abandoned;             // its stream's run started over meanwhile:
                                //   its units are thrown away
    sd_read_t read;
} transfer;

static uint32_t min_u32(uint32_t a, uint32_t b) {
    return a < b ? a : b;
}

// How many units a transfer for s would bring from the end of its run, up to
// max_units: as many as one card read and one DMA can take. Changes nothing.
// 0 if there's nothing to bring.
static uint32_t choose_transfer(hi_stream_t *s, uint32_t max_units) {
    uint32_t u = end_unit(s);
    uint32_t n = min_u32(max_units, MAX_TRANSFER_UNITS);
    n = min_u32(n, s->file_units - u);              // the end of the file
    n = min_u32(n, units_to_extent_end(s, u));      // the end of this piece on the card
    n = min_u32(n, s->num_slots - end_slot(s));     // the end of the slots (one DMA)
    n = min_u32(n, room(s));                        // the room in the run
    return n;
}

// Start a transfer for s of up to max_units units. Returns how many units it
// brings: 0 if there's nothing to bring (then nothing was started).
static uint32_t start_transfer(hi_stream_t *s, uint32_t max_units) {
    assertf(transfer.state == NO_TRANSFER, "stream: a transfer is already under way");
    uint32_t n = choose_transfer(s, max_units);
    if (n == 0) {
        return 0;
    }
    uint32_t u = end_unit(s);
    transfer.stream = s;
    transfer.first_unit = u;
    transfer.num_units = n;
    transfer.first_sector = sector_of(s, u);
    transfer.num_sectors = sectors_of(s, u, n);
    transfer.abandoned = false;
    sd_read_start(&transfer.read, transfer.first_sector, transfer.num_sectors);
    transfer.state = READING_CARD;
    return n;
}

// Part 2 begins: the card read is done. Make room for the units at the end
// of the run, and start copying them into the slots past its end. The run
// doesn't include them until the copy is done, so nothing reads those slots
// meanwhile (the DMA needs that: sd_read_dma_start). If the reader went back
// since the transfer was chosen (a seek inside the run), there may be no
// room left without dropping what it now needs: then the units are dropped
// instead, and the transfer ends here. If the transfer was abandoned (a
// seek outside the run), there's nothing to copy: it ends here too.
static void start_copy(void) {
    hi_stream_t *s = transfer.stream;
    assertf(!transfer.read.error, "stream: SD read of %lu sectors at %lu failed",
        transfer.num_sectors, transfer.first_sector);
    // Closing a stream finishes its transfer first.
    assertf(s->open, "stream: transfer for a closed stream");
    if (transfer.abandoned) {
        transfer.state = NO_TRANSFER;
        return;
    }
    // Not abandoned: the run hasn't started over, and only this transfer
    // changes it, so its end is still where the units go.
    assertf(end_unit(s) == transfer.first_unit, "stream: the run moved under a transfer");

    if (make_room(s, transfer.num_units)) {
        // Making room moved the run's front, not its end: end_slot is where
        // the units go, as when the transfer was chosen.
        sd_read_dma_start(&transfer.read, slot_data(s, end_slot(s)), 0, transfer.num_sectors);
        transfer.state = COPYING;
    } else {
        loader_stats.dropped++;
        transfer.state = NO_TRANSFER;
    }
}

// The copy is done: the run grows to include the units, and the transfer
// is over. Unless it was abandoned while copying: then the units sit in
// slots no run includes, and are simply forgotten.
static void end_copy(void) {
    hi_stream_t *s = transfer.stream;
    if (transfer.abandoned) {
        transfer.state = NO_TRANSFER;
        return;
    }
    s->run.length += transfer.num_units;
    s->stats.transfers++;
    s->stats.sectors += transfer.num_sectors;
    trace_add(s, transfer.first_unit, transfer.num_units);
    transfer.state = NO_TRANSFER;
}

// Move the transfer under way along one part, if it can go on without
// waiting. Returns true if it did.
static bool transfer_step(void) {
    switch (transfer.state) {
    case NO_TRANSFER:
        return false;
    case READING_CARD:
        if (!sd_read_ready(&transfer.read)) {
            return false;
        }
        start_copy();
        return true;
    case COPYING:
        if (!sd_read_dma_ready(&transfer.read)) {
            return false;
        }
        end_copy();
        return true;
    }
    return false;
}

// The same, waiting for each part: when this returns, no transfer is under
// way. For blocking reads, and for opening and closing streams.
void hi_loader_finish(void) {
    while (transfer.state != NO_TRANSFER) {
        switch (transfer.state) {
        case READING_CARD:
            sd_read_wait(&transfer.read);   // start_copy checks the error
            start_copy();
            break;
        case COPYING:
            sd_read_dma_wait(&transfer.read);
            end_copy();
            break;
        case NO_TRANSFER:
            break;
        }
    }
}

bool hi_loader_busy(void) {
    return transfer.state != NO_TRANSFER;
}

static bool transfer_is_for(hi_stream_t *s) {
    return transfer.state != NO_TRANSFER && transfer.stream == s;
}

// s's run is starting over (a seek: move_reader). If the transfer under way
// brings units to s, they belong to the old run: abandon it. Neither part
// can be called back, so it goes on, but its units are thrown away: if the
// card is still reading, no copy is started; if the copy is under way, it
// finishes into slots past the old run's end, and the run doesn't grow.
//
// That stray copy may land in slots the new run will use (it starts at slot
// 0). It's safe: the new run is empty, and it can't grow until this
// transfer is over, because there is one transfer at a time. So the stray
// copy never lands on data the new run holds, and the next copy into those
// slots starts after it's done.
static void abandon_transfer_for(hi_stream_t *s) {
    if (transfer_is_for(s) && !transfer.abandoned) {
        transfer.abandoned = true;
        loader_stats.abandoned++;
    }
}

// --------------------------------------------------------------------------
// The loader

hi_loader_stats_t hi_loader_stats(void) {
    return loader_stats;
}

// The stream that most needs a unit: the one with the least runway, among
// those with room for one. NULL if none has. Changes nothing.
static hi_stream_t *neediest_stream(void) {
    hi_stream_t *best = NULL;
    uint32_t best_runway = 0;
    for (int i = 0; i < HI_STREAM_MAX; i++) {
        hi_stream_t *s = &streams[i];
        if (!s->open || room(s) == 0) {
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
    assertf(parms && parms->slots && parms->num_slots > 0,
        "stream: %s opened without cache memory", name);
    assertf(((uintptr_t)parms->slots & (HI_STREAM_SLOTS_ALIGN - 1)) == 0,
        "stream: cache memory %p isn't %d-byte aligned", parms->slots, HI_STREAM_SLOTS_ALIGN);

    int idx = 0;
    while (idx < HI_STREAM_MAX && streams[idx].open) {
        idx++;
    }
    assertf(idx < HI_STREAM_MAX, "stream: more than %d open", HI_STREAM_MAX);

    hi_stream_t *s = &streams[idx];
    *s = (hi_stream_t){0};
    s->open = true;
    s->slots = parms->slots;
    s->num_slots = parms->num_slots;
    s->byte_rate = parms->byte_rate > 0 ? parms->byte_rate : DEFAULT_BYTE_RATE;
    s->stats.trace = 2166136261u;

    if (strncmp(name, "sdhi:/", 6) == 0) {
        name += 6;
    }
    snprintf(s->name, sizeof(s->name), "%s", name);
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

const char *hi_stream_name(hi_stream_t *s) {
    return s->name;
}

uint32_t hi_stream_cached_ahead(hi_stream_t *s) {
    return cached_ahead(s);
}

hi_stream_stats_t hi_stream_stats(hi_stream_t *s) {
    return s->stats;
}

// --------------------------------------------------------------------------
// Reading

// The reader moves to offset: every read starts here. If that's outside the
// run (neither in it nor right at its end: a seek), the run starts over,
// empty, at the reader, and a transfer under way for the old run is
// abandoned. So the run always follows its reader, the moment it moves.
static void move_reader(hi_stream_t *s, uint32_t offset) {
    s->pos = offset;
    uint32_t u = reader_unit(s);
    if (units_forward(s, s->run.first_unit, u) > s->run.length) {
        abandon_transfer_for(s);
        start_run_over(s, u);
    }
}

// Copy what's cached from offset on, stopping at the first unit that isn't.
static int copy_cached(hi_stream_t *s, uint32_t offset, uint8_t *dst, int len) {
    int done = 0;
    while (done < len && offset + done < s->size) {
        uint32_t o = offset + done;
        uint32_t d = units_forward(s, s->run.first_unit, o / HI_STREAM_UNIT);
        if (d >= s->run.length) {
            break;
        }
        uint32_t slot = (s->run.first_slot + d) % s->num_slots;
        uint32_t in = o % HI_STREAM_UNIT;
        int n = HI_STREAM_UNIT - in;
        if (n > len - done) n = len - done;
        if (n > (int)(s->size - o)) n = s->size - o;
        memcpy(dst + done, slot_data(s, slot) + in, n);
        done += n;
    }
    return done;
}

uint32_t hi_stream_read_position(hi_stream_t *s) {
    return s->pos;
}

void hi_stream_seek(hi_stream_t *s, uint32_t offset) {
    assertf(offset < s->size, "stream: seek to %lu, past the end of %s (%lu bytes)",
        offset, s->name, s->size);
    move_reader(s, offset);
}

int hi_stream_try_read(hi_stream_t *s, uint32_t offset, void *dst, int len) {
    if (offset >= s->size || len <= 0) {
        return 0;
    }
    // The reader is here now, even if nothing's cached yet: that's where the
    // loader should bring data.
    move_reader(s, offset);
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
    move_reader(s, offset);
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
        // Still missing: the unit at offset + done. The reader is in the run
        // or right at its end, and what's cached from it on has been copied,
        // so that unit is the run's end. Bring it now, at least the minimum,
        // and enough for the rest of the request if it fits in one transfer.
        assertf(end_unit(s) == (offset + done) / HI_STREAM_UNIT,
            "stream: missing unit %lu isn't the run's end %lu", (offset + done) / HI_STREAM_UNIT, end_unit(s));
        uint32_t last = (offset + len - 1) / HI_STREAM_UNIT;
        uint32_t want = last - (offset + done) / HI_STREAM_UNIT + 1;
        if (want < BLOCKING_MIN_UNITS) want = BLOCKING_MIN_UNITS;
        uint32_t got = start_transfer(s, want);
        assertf(got > 0, "stream: no room to load at %lu", offset + done);
        hi_loader_finish();
        s->stats.blocking++;
    }
    return done;
}
