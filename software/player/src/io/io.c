#include <stddef.h>
#include <libdragon.h>

#include "io/io.h"
#include "sd/sd_card.h"

// See io.h. The file follows a transfer's story: submitted and waiting;
// admitted into the slot; the card read, then the copy (from the ROM, only
// the copy); done. Cancel, and the one call that moves things along, come
// last.

// --------------------------------------------------------------------------
// Waiting

// The transfers waiting at the entrance, in the order they were submitted:
// on a tie the one submitted first goes, found by walking from the front.
static io_transfer_t *waiting;

// A job is running (run_job): nothing may call into the I/O layer.
static bool running_job;

void io_submit(io_transfer_t *t, io_key_t key) {
    assertf(!running_job, "io: io_submit from inside a job");
    assertf(t->io.state == IO_NEW, "io: a transfer is submitted once (state %d)", t->io.state);
    if (t->from == IO_JOB) {
        assertf(t->run, "io: a job with no work to run");
    } else if (t->from == IO_FROM_ROM) {
        assertf(t->num_sectors >= 1, "io: 0 sectors from the ROM");
        assertf(((uintptr_t)t->dst & (IO_ROM_ALIGN - 1)) == 0,
            "io: a ROM transfer into %p, not aligned to %d", t->dst, IO_ROM_ALIGN);
    } else {
        assertf(t->from == IO_FROM_CARD, "io: a transfer from %d, not the card, the ROM or a job", t->from);
        assertf(t->num_sectors >= 1 && t->num_sectors <= SD_BUFFER_SECTORS,
            "io: %lu sectors (1 to %d)", t->num_sectors, SD_BUFFER_SECTORS);
    }
    t->io.state = IO_WAITING;
    t->io.key = key;
    t->io.next = NULL;
    io_transfer_t **end = &waiting;
    while (*end) {
        end = &(*end)->io.next;
    }
    *end = t;
}

void io_set_key(io_transfer_t *t, io_key_t key) {
    assertf(!running_job, "io: io_set_key from inside a job");
    if (t->io.state == IO_WAITING) {
        t->io.key = key;
    }
}

// The lowest key waiting; on a tie, the first submitted. NULL if none.
static io_transfer_t *lowest_waiting(void) {
    io_transfer_t *best = waiting;
    for (io_transfer_t *t = waiting; t; t = t->io.next) {
        if (t->io.key < best->io.key) {
            best = t;
        }
    }
    return best;
}

static void remove_waiting(io_transfer_t *t) {
    io_transfer_t **p = &waiting;
    while (*p != t) {
        assertf(*p, "io: a waiting transfer isn't in the list");
        p = &(*p)->io.next;
    }
    *p = t->io.next;
    t->io.next = NULL;
}

// --------------------------------------------------------------------------
// The slot
//
// One transfer at a time is admitted: the card reads one thing at a time
// into its buffer, the buffer holds only the latest read, and the next read
// can't start until the copy is out of it. A transfer from the ROM takes the
// slot too, though it never touches the card: one line, one thing under way,
// whatever it reads. The admitted transfer's card read and copy live here,
// not in the owner's transfer, so cancel can let go of the owner at once
// (io.h).

static struct {
    enum {
        SLOT_FREE,
        SLOT_READING_CARD,      // the card is reading the sectors into its buffer
        SLOT_COPYING,           // the DMA is copying them into dst
        SLOT_RUNNING,           // a job is running (it holds the slot)
        SLOT_RAN,               // a job has run: done at the next step
    } stage;
    io_transfer_t *owner;       // NULL once canceled: nobody hears of it again
    io_source_t from;
    void *dst;
    uint32_t num_sectors;
    sd_read_t read;             // from the card
    uint64_t ticket;            // from the ROM: its copy, in the PI's queue
} slot;

static bool delivering;         // a callback is running (io_poll asserts)
static io_stats_t stats;

static void start_rom_copy(io_transfer_t *t);
static void run_job(io_transfer_t *t);

// t goes into the slot: onto the card; from the ROM, straight to its copy;
// a job, run.
static void admit(io_transfer_t *t) {
    remove_waiting(t);
    t->io.state = IO_ADMITTED;
    slot.owner = t;
    slot.from = t->from;
    slot.dst = t->dst;
    slot.num_sectors = t->num_sectors;
    if (t->from == IO_JOB) {
        run_job(t);
    } else if (t->from == IO_FROM_ROM) {
        start_rom_copy(t);
    } else {
        sd_read_start(&slot.read, t->first_sector, t->num_sectors);
        slot.stage = SLOT_READING_CARD;
    }
}

// A job runs here, with the slot its own, so nothing else is on the bus. It
// may not call into the I/O layer while it runs (each entry asserts): its
// owner hears it's done in the next step, as a transfer's does.
static void run_job(io_transfer_t *t) {
    running_job = true;
    slot.stage = SLOT_RUNNING;
    t->run(t->ctx, t);
    running_job = false;
    slot.stage = SLOT_RAN;
}

// From the ROM: one PI DMA of whole sectors (past the file's end, whatever
// follows it in the ROM; the memory has room). Nothing in the cache over the
// memory may be written back over the copy, or read in place of it.
static void start_rom_copy(io_transfer_t *t) {
    uint32_t len = t->num_sectors * 512;
    data_cache_hit_writeback_invalidate(t->dst, len);
    slot.ticket = dma_read_raw_async(t->dst, t->rom_address, len);
    slot.stage = SLOT_COPYING;
}

// Is the copy done (from the card's buffer, or from the ROM)?
static bool copy_ready(void) {
    if (slot.from == IO_FROM_ROM) {
        return dma_finished(slot.ticket);
    } else {
        return sd_read_dma_ready(&slot.read);
    }
}

// The card read is done: copy the sectors into the owner's memory. If the
// transfer was canceled on the card, its data is discarded instead, and the
// slot is free.
static void start_copy(void) {
    assertf(!slot.read.error, "io: SD read of %lu sectors at %lu failed",
        slot.read.count, slot.read.sector);
    if (!slot.owner) {
        slot.stage = SLOT_FREE;
        return;
    }
    sd_read_dma_start(&slot.read, slot.dst, 0, slot.num_sectors);
    slot.stage = SLOT_COPYING;
}

// The copy (or the job) is done: the slot is free, and the owner hears so.
// (A transfer canceled while copying never gets here: its cancel waited for
// the copy and freed the slot.) The slot is freed first, so the callback
// runs with the DMA engine idle and can submit or cancel freely.
static void finish_admitted(void) {
    io_transfer_t *t = slot.owner;
    assertf(t, "io: a copy done with nobody to tell");
    slot.owner = NULL;
    slot.stage = SLOT_FREE;
    t->io.state = IO_DONE;
    delivering = true;
    t->done(t->ctx, t);
    delivering = false;
}

// --------------------------------------------------------------------------
// Cancel, and the one call

// A canceled transfer's copy is under way: a PI DMA can't be stopped, so
// wait for it to end, and then the slot is free and its memory the owner's.
// Never inside a callback: callbacks run with the slot free (finish_admitted).
static void wait_for_canceled_copy(void) {
    assertf(!delivering, "io: a cancel inside a callback found a copy under way");
    uint32_t t0 = TICKS_READ();
    if (slot.from == IO_FROM_ROM) {
        dma_wait_finished(slot.ticket);
    } else {
        sd_read_dma_wait(&slot.read);
    }
    stats.cancel_waits++;
    stats.cancel_wait_ticks += TICKS_READ() - t0;
    slot.stage = SLOT_FREE;
}

void io_cancel(io_transfer_t *t) {
    assertf(!running_job, "io: io_cancel from inside a job");
    switch (t->io.state) {
    case IO_WAITING:
        remove_waiting(t);
        t->io.state = IO_CANCELLED;
        break;
    case IO_ADMITTED:
        assertf(slot.owner == t, "io: an admitted transfer isn't the slot's");
        t->io.state = IO_CANCELLED;
        slot.owner = NULL;
        switch (slot.stage) {
        case SLOT_READING_CARD:
            // start_copy discards its data when the card is done.
            break;
        case SLOT_COPYING:
            wait_for_canceled_copy();
            break;
        case SLOT_RAN:
            // The job has run; there's nothing left to wait for.
            slot.stage = SLOT_FREE;
            break;
        case SLOT_RUNNING:
            assertf(0, "io: a cancel while a job runs");
            break;
        case SLOT_FREE:
            assertf(0, "io: an admitted transfer with the slot free");
            break;
        }
        break;
    case IO_NEW:
    case IO_DONE:
    case IO_CANCELLED:
        break;
    }
}

// The admitted transfer goes on one part, if it can without waiting.
static bool move_admitted(void) {
    switch (slot.stage) {
    case SLOT_FREE:
        return false;
    case SLOT_READING_CARD:
        if (!sd_read_ready(&slot.read)) {
            return false;
        }
        start_copy();
        return true;
    case SLOT_COPYING:
        if (!copy_ready()) {
            return false;
        }
        finish_admitted();
        return true;
    case SLOT_RAN:
        finish_admitted();
        return true;
    case SLOT_RUNNING:          // a job runs inside admit, and never across calls
        assertf(0, "io: a job still running between steps");
        return false;
    }
    return false;
}

// One call does everything that's ready (VINES.md, "Step 1, and what
// follows", item 5): it goes round, moving the admitted transfer along as far
// as it goes without waiting and admitting the lowest waiting whenever the
// slot is free, until nothing changes. So a copy done, its callback, and the
// next transfer onto the card (or its copy from the ROM) are one call: the
// card isn't left idle until the next.
bool io_poll(void) {
    assertf(!delivering, "io: io_poll from inside a callback");
    assertf(!running_job, "io: io_poll from inside a job");
    bool did_anything = false;
    for (;;) {
        if (slot.stage != SLOT_FREE) {
            bool moved = move_admitted();
            if (!moved) {
                break;              // the card read or the copy is still under way
            }
        } else if (waiting) {
            admit(lowest_waiting());
        } else {
            break;                  // nothing on the card, nothing waiting
        }
        did_anything = true;
    }
    return did_anything;
}

bool io_busy(void) {
    return slot.stage != SLOT_FREE;
}

io_stats_t io_stats(void) {
    return stats;
}
