#include <stdio.h>
#include <string.h>
#include <libdragon.h>

#include "stream/hi_stream.h"
#include "io/io.h"
#include "io/file.h"
#include "sd/sd_card.h"

// See hi_stream.h for the model. Sizes (VINES.md "Stream"):
#define UNIT_SECTORS            (HI_STREAM_UNIT / 512)
#define PREFETCH_UNITS          1       // units per prefetch read (8 sectors)
#define BLOCKING_MIN_UNITS      1       // units per blocking read, at least
#define MAX_TRANSFER_UNITS      (SD_BUFFER_SECTORS / UNIT_SECTORS)

#define DEFAULT_BYTE_RATE       (64 * 1024)

// The file is laid out top-down: where a file's pieces end; its cache (the
// run); keys, which order reads; the read, which brings units of the file
// into the run (a read through the door to the files: io/file.h); and last
// the stream API itself.

struct hi_stream_s {
    bool open;
    bool active;                // its Vine is the active one (hi_stream_set_active):
                                // its reads go before those of a stream whose Vine isn't
    char name[128];             // the file's path, card:/ and all: its find
                                // reads it, and so do the logs
    uint32_t size;              // file size in bytes
    uint32_t file_units;        // units in the file
    file_t file;                // the open file (io/file.h)
    file_open_t find;           // finding it, at the open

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

    // Its read, at most one (see "The read"): the units it brings to the
    // run's end, and the door's read that brings them.
    struct {
        uint32_t first_unit;
        uint32_t num_units;
        file_read_t file_read;
    } read;

    hi_stream_stats_t stats;
};

static hi_stream_t streams[HI_STREAM_MAX];

// --------------------------------------------------------------------------
// Where the file's pieces end

// How many units from u to the end of the piece of the file that holds it
// (io/file.h: on the card a run of clusters, in the ROM the whole file).
// Every piece but the last ends on a unit (checked at the open, find_done),
// so a unit is never split between two pieces; the last piece's units are
// the rest of the file's, its last unit perhaps short.
static uint32_t units_to_piece_end(hi_stream_t *s, uint32_t u) {
    uint32_t end = file_piece_end(&s->file, u * HI_STREAM_UNIT);
    uint32_t piece_end_unit = end >= s->size ? s->file_units : end / HI_STREAM_UNIT;
    return piece_end_unit - u;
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
//   - a read is submitted: room is made for its units, by dropping units the
//     reader has passed from the run's front (first_unit and first_slot move
//     forward, length shrinks by as much), and the slots past the run's end
//     are reserved for them (see "The read");
//   - a read is done: the run grows at its end (length += n);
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

// The file unit right after the run's end, where the next read's units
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
// the slots; it starts at slot 0, so the first read isn't cut short at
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

// Playback cached ahead of the read position, in ticks of the CPU's clock
// (TICKS_PER_SECOND). For a reader in the run, or right at its end.
static uint64_t runway_ticks(hi_stream_t *s) {
    uint32_t bytes = (s->run.length - reader_distance(s)) * HI_STREAM_UNIT;
    uint32_t in = s->pos % HI_STREAM_UNIT;
    bytes -= in < bytes ? in : bytes;
    return (uint64_t)bytes * TICKS_PER_SECOND / s->byte_rate;
}

// When the reader runs out of what's cached, reading on at the stream's
// rate: now plus the runway, on get_ticks()'s clock, which is 64 bits and
// never wraps (the CPU's 32-bit counter wraps about every 91 s, and a
// wrapped time would sort wrong).
static uint64_t runs_out_at(hi_stream_t *s) {
    return get_ticks() + runway_ticks(s);
}

static void trace_add(hi_stream_t *s, uint32_t a, uint32_t b) {
    uint32_t w[2] = { a, b };
    const uint8_t *p = (const uint8_t *)w;
    for (int i = 0; i < (int)sizeof(w); i++) {
        s->stats.trace = (s->stats.trace ^ p[i]) * 16777619u;
    }
}

static uint32_t min_u32(uint32_t a, uint32_t b) {
    return a < b ? a : b;
}

// --------------------------------------------------------------------------
// Keys
//
// The order the I/O layer serves reads in (VINES.md, "A transfer and the
// order"): one 64-bit key, lowest first, the class in the top bit, must (0)
// before should (1). A read is a should, ranked by when its stream runs out
// (runs_out_at): the one that runs out first goes first, today's loader's
// "least runway first" restated on the clock. Unlike runway, that stays
// true as time passes, so the key only changes when the facts do: the
// reader moves, a read lands, or its Vine becomes active or stops being
// it. A stream whose Vine isn't the active one (a neighbor keeping its
// beginning ready) ranks after every one whose Vine is, by the bit under
// the class bit: just opened, it has the least cached, and would otherwise
// go first (VINES.md, "The crash cut"). The only must is a blocker's, key
// 0. (Musts for playing streams below a low-water mark: VINES.md.)

#define KEY_SHOULD              (1ull << 63)            // the class bit
#define KEY_NOT_ACTIVE          (1ull << 62)            // a should whose Vine isn't active
#define KEY_BLOCKING            ((io_key_t)0)           // must 0: the most urgent

static io_key_t key_should(hi_stream_t *s) {
    uint64_t rank = runs_out_at(s);
    assertf(rank < KEY_NOT_ACTIVE, "stream: rank %llu doesn't fit in 62 bits", rank);
    return KEY_SHOULD | (s->active ? 0 : KEY_NOT_ACTIVE) | rank;
}

// --------------------------------------------------------------------------
// The read
//
// A stream has at most one read: it brings a few units to the end of the
// run, as one read of its file through the door (io/file.h: where the file
// is is known since its open). The story, in the order it happens:
//
//   submit_read     choose the units after the run's end; reserve their
//                   slots (making room drops units the reader has passed
//                   from the run's front); submit the door's read, with a key
//   update_read     the runway changed: the waiting read's key follows; or
//                   there's room and no read: one is submitted
//   read_done       the units are in their slots: the run grows to include
//                   them, and the next read is asked for
//
// The reserved slots are the ones past the run's end, from submit to done.
// No reader is offered them (copy_cached stops at the run's end), and nothing
// else changes the run's end meanwhile, so the units still belong there when
// they land. A seek cancels the read (move_reader): the I/O layer drops it if
// it's waiting, discards its data if it's on the card, or waits for a copy
// already under way; when the cancel returns, nothing more lands in the
// slots, and the new run starts over in them.

static void read_done(file_read_t *r, void *ctx);

// How many units a read for s would bring from the end of its run, up to
// max_units: as many as one card read and one DMA can take. Changes nothing.
// 0 if there's nothing to bring.
static uint32_t choose_read(hi_stream_t *s, uint32_t max_units) {
    uint32_t u = end_unit(s);
    uint32_t n = min_u32(max_units, MAX_TRANSFER_UNITS);
    n = min_u32(n, s->file_units - u);              // the end of the file
    n = min_u32(n, units_to_piece_end(s, u));       // the end of this piece of the file
    n = min_u32(n, s->num_slots - end_slot(s));     // the end of the slots (one DMA)
    n = min_u32(n, room(s));                        // the room in the run
    return n;
}

// Submit a read for s of up to max_units units, with key. Returns how many
// units it brings: 0 if there's nothing to bring (then nothing was
// submitted).
static uint32_t submit_read(hi_stream_t *s, uint32_t max_units, io_key_t key) {
    uint32_t n = choose_read(s, max_units);
    if (n == 0) {
        return 0;
    }
    bool room_made = make_room(s, n);                // n is within room (choose_read)
    assertf(room_made, "stream: no room for %lu units in %s", n, s->name);
    // Making room moved the run's front, not its end: the units go right
    // after it.
    uint32_t u = end_unit(s);
    uint32_t offset = u * HI_STREAM_UNIT;
    s->read.first_unit = u;
    s->read.num_units = n;
    s->read.file_read = (file_read_t){
        .file = &s->file,
        .offset = offset,
        .len = min_u32(n * HI_STREAM_UNIT, s->size - offset),   // the file's last unit is shorter
        .dst = slot_data(s, end_slot(s)),
        .done = read_done,
        .ctx = s,
    };
    file_read_submit(&s->read.file_read, key);
    return n;
}

// The runway changed (the reader moved, or a read landed), or the stream
// just opened: its waiting read's key follows; or, with room and no read,
// it gets one. A read under way is left alone: its key no longer decides
// anything.
static void update_read(hi_stream_t *s) {
    switch (file_read_state(&s->read.file_read)) {
    case FILE_WAITING:
        file_read_set_key(&s->read.file_read, key_should(s));
        break;
    case FILE_UNDER_WAY:
        break;
    case FILE_NEW:
    case FILE_DONE:
    case FILE_CANCELLED:
        if (room(s) > 0) {
            submit_read(s, PREFETCH_UNITS, key_should(s));
        }
        break;
    }
}

// The reader can't go on without the unit at the run's end (hi_stream_read):
// the stream's read becomes a blocker's, key 0, bringing up to want units.
// Nothing to do if its read is already one, or is under way (bringing the
// run's end); a waiting prefetch is replaced.
static void hurry_read(hi_stream_t *s, uint32_t want) {
    switch (file_read_state(&s->read.file_read)) {
    case FILE_UNDER_WAY:
        return;
    case FILE_WAITING:
        if (file_read_key(&s->read.file_read) == KEY_BLOCKING) {
            return;
        }
        file_read_cancel(&s->read.file_read);
        break;
    case FILE_NEW:
    case FILE_DONE:
    case FILE_CANCELLED:
        break;
    }
    uint32_t got = submit_read(s, want, KEY_BLOCKING);
    assertf(got > 0, "stream: no room to load at %lu in %s", s->pos, s->name);
    s->stats.blocking++;
}

// The read's units are in their slots: the run grows to include them, and
// the next read is asked for.
static void read_done(file_read_t *r, void *ctx) {
    hi_stream_t *s = ctx;
    // Closing a stream cancels its read, so it's never told after.
    assertf(s->open, "stream: a read done for a closed stream");
    assertf(end_unit(s) == s->read.first_unit, "stream: the run moved under a read");
    s->run.length += s->read.num_units;
    s->stats.transfers++;
    s->stats.sectors += (r->len + FILE_SECTOR_SIZE - 1) / FILE_SECTOR_SIZE;
    trace_add(s, s->read.first_unit, s->read.num_units);
    update_read(s);
}

// --------------------------------------------------------------------------
// Opening and closing

// The find is done (hi_stream_open): the file's size, and its pieces, walked
// once: every piece but the last must end on a unit (a cluster a whole
// number of units, on the card), and how many there are goes in the stats.
// After this, where a unit is is the door's arithmetic, and the stream's
// first read brings the start of the file.
static void find_done(file_open_t *o, bool found, void *ctx) {
    hi_stream_t *s = ctx;
    assertf(found, "stream: no %s", o->path);
    s->size = s->file.size;
    s->file_units = (s->size + HI_STREAM_UNIT - 1) / HI_STREAM_UNIT;
    uint32_t pieces = 0;
    for (uint32_t offset = 0; offset < s->size; pieces++) {
        uint32_t end = file_piece_end(&s->file, offset);
        assertf(end >= s->size || end % HI_STREAM_UNIT == 0,
            "stream: %s has a piece ending at %lu, not a multiple of %d", s->name, end, HI_STREAM_UNIT);
        offset = end;
    }
    s->stats.extents = pieces;
    update_read(s);
}

static bool file_found(hi_stream_t *s) {
    return file_open_state(&s->find) == FILE_DONE;
}

// What only the find knows (the file's size, where it is) waits for it, the
// way a read waits for its bytes (VINES.md, "Async opens"): the find goes
// next (key 0), and the I/O layer runs until it's done. Counted as blocking.
static void wait_for_find(hi_stream_t *s) {
    if (file_found(s)) {
        return;
    }
    s->stats.blocking++;
    file_open_set_key(&s->find, KEY_BLOCKING);
    file_open_wait(&s->find);
}

hi_stream_t *hi_stream_open(const char *name, const hi_stream_parms_t *parms) {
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

    int n = snprintf(s->name, sizeof(s->name), "%s", name);
    assertf(n > 0 && n < (int)sizeof(s->name), "stream: a path too long: %s", name);

    // Where the file is: found from here, without waiting. The find is the
    // stream's first operation, keyed like any read of it: nothing is cached
    // yet, so it runs out now. It may use the first slot (the card walks its
    // folders in it), free while the run is empty; once it's done, the first
    // read follows (find_done).
    s->find = (file_open_t){
        .path = s->name, .file = &s->file, .scratch = slot_data(s, 0),
        .done = find_done, .ctx = s,
    };
    file_open_submit(&s->find, key_should(s));
    return s;
}

// The slots are the opener's again once this returns: canceling the
// stream's find and its read makes it so (a cancel waits for a copy under way into them,
// and discards data still on the card).
void hi_stream_close(hi_stream_t *s) {
    file_open_cancel(&s->find);
    file_read_cancel(&s->read.file_read);
    s->open = false;
}

void hi_stream_set_active(hi_stream_t *s, bool active) {
    s->active = active;
    // Its find's key follows, while it walks; once it's found, its waiting
    // read's (a find is waited on only inside wait_for_find, which returns
    // with it found: no blocker's key is overwritten here).
    if (file_found(s)) {
        update_read(s);
    } else {
        file_open_set_key(&s->find, key_should(s));
    }
}

bool hi_stream_found(hi_stream_t *s) {
    return file_found(s);
}

uint32_t hi_stream_size(hi_stream_t *s) {
    wait_for_find(s);
    return s->size;
}

const char *hi_stream_name(hi_stream_t *s) {
    return s->name;
}

uint32_t hi_stream_cached_ahead(hi_stream_t *s) {
    if (!file_found(s)) {
        return 0;
    }
    return cached_ahead(s);
}

hi_stream_stats_t hi_stream_stats(hi_stream_t *s) {
    return s->stats;
}

// --------------------------------------------------------------------------
// Reading

// The reader moves to offset: every read starts here. If that's outside the
// run (neither in it nor right at its end: a seek), the run starts over,
// empty, at the reader, and the read for the old run is canceled. So the
// run always follows its reader, the moment it moves. Either way the runway
// changed, and the read follows (update_read).
static void move_reader(hi_stream_t *s, uint32_t offset) {
    s->pos = offset;
    uint32_t u = reader_unit(s);
    if (units_forward(s, s->run.first_unit, u) > s->run.length) {
        file_read_cancel(&s->read.file_read);
        start_run_over(s, u);
    }
    update_read(s);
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

void hi_stream_seek(hi_stream_t *s, uint32_t offset) {
    wait_for_find(s);
    assertf(offset < s->size, "stream: seek to %lu, past the end of %s (%lu bytes)",
        offset, s->name, s->size);
    move_reader(s, offset);
}

int hi_stream_try_read(hi_stream_t *s, uint32_t offset, void *dst, int len) {
    if (!file_found(s)) {
        s->stats.try_misses++;
        return 0;
    }
    if (offset >= s->size || len <= 0) {
        return 0;
    }
    // The reader is here now, even if nothing's cached yet: that's where the
    // stream's read should bring data.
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
    wait_for_find(s);
    if (offset >= s->size) {
        return 0;
    }
    if (len > (int)(s->size - offset)) {
        len = s->size - offset;
    }
    move_reader(s, offset);
    // Blocking, built here (VINES.md, "Blocking: whoever needs it builds
    // it"): until the bytes are in the run, the stream's read is a blocker's,
    // and the I/O layer goes on.
    while (done < len) {
        int n = copy_cached(s, offset + done, d + done, len - done);
        done += n;
        if (done == len) {
            break;
        }
        // Missing: the unit at offset + done. The reader is in the run or
        // right at its end, and what's cached from it on has been copied, so
        // that unit is the run's end. Bring it now, at least the minimum, and
        // enough for the rest of the request if it fits in one transfer.
        assertf(end_unit(s) == (offset + done) / HI_STREAM_UNIT,
            "stream: missing unit %lu isn't the run's end %lu", (offset + done) / HI_STREAM_UNIT, end_unit(s));
        uint32_t last = (offset + len - 1) / HI_STREAM_UNIT;
        uint32_t want = last - (offset + done) / HI_STREAM_UNIT + 1;
        if (want < BLOCKING_MIN_UNITS) want = BLOCKING_MIN_UNITS;
        hurry_read(s, want);
        io_poll();
    }
    return done;
}
