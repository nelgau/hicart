#include <stddef.h>
#include <libdragon.h>

#include "io/io.h"
#include "sd/sd_card.h"

// See io.h. The file follows an op's story: submitted and waiting in the
// line; admitted into the slot, where it's active: the card read, then the
// copy (from the ROM, only the copy; a job, run); done. Cancel, and the one
// call that moves things along, come last.

// --------------------------------------------------------------------------
// Waiting

// The transfers waiting at the entrance, in the order they were submitted:
// on a tie the one submitted first goes, found by walking from the front.
static io_op_t *waiting;

// A job is running (run_job): nothing may call into the I/O layer.
static bool running_job;

void io_submit(io_op_t *op, io_key_t key) {
    assertf(!running_job, "io: io_submit from inside a job");
    assertf(op->io.state == IO_NEW, "io: a transfer is submitted once (state %d)", op->io.state);
    if (op->kind == IO_JOB) {
        assertf(op->run, "io: a job with no work to run");
    } else if (op->kind == IO_ROM) {
        assertf(op->num_sectors >= 1, "io: 0 sectors from the ROM");
        assertf(((uintptr_t)op->dst & (IO_ROM_ALIGN - 1)) == 0,
            "io: a ROM transfer into %p, not aligned to %d", op->dst, IO_ROM_ALIGN);
    } else {
        assertf(op->kind == IO_CARD, "io: a transfer from %d, not the card, the ROM or a job", op->kind);
        assertf(op->num_sectors >= 1 && op->num_sectors <= SD_BUFFER_SECTORS,
            "io: %lu sectors (1 to %d)", op->num_sectors, SD_BUFFER_SECTORS);
    }
    op->io.state = IO_WAITING;
    op->io.key = key;
    op->io.next = NULL;
    io_op_t **end = &waiting;
    while (*end) {
        end = &(*end)->io.next;
    }
    *end = op;
}

void io_set_key(io_op_t *op, io_key_t key) {
    assertf(!running_job, "io: io_set_key from inside a job");
    if (op->io.state == IO_WAITING) {
        op->io.key = key;
    }
}

// The lowest key waiting; on a tie, the first submitted. NULL if none.
static io_op_t *lowest_waiting(void) {
    io_op_t *best = waiting;
    for (io_op_t *op = waiting; op; op = op->io.next) {
        if (op->io.key < best->io.key) {
            best = op;
        }
    }
    return best;
}

static void remove_waiting(io_op_t *op) {
    io_op_t **p = &waiting;
    while (*p != op) {
        assertf(*p, "io: a waiting transfer isn't in the list");
        p = &(*p)->io.next;
    }
    *p = op->io.next;
    op->io.next = NULL;
}

// --------------------------------------------------------------------------
// The slot
//
// One op at a time is admitted, and is the active one: the card reads one
// thing at a time into its buffer, the buffer holds only the latest read,
// and the next read can't start until the copy is out of it. A transfer
// from the ROM, or a job, takes the slot too, though it never touches the
// card: one line, one thing under way, whatever it is. The active op's card
// read and copy live here, not in the owner's op, so cancel can let go of
// the owner at once (io.h). Each stage is one kind's: the stage alone says
// what the slot is doing.

static struct {
    enum {
        SLOT_FREE,
        SLOT_CARD_READING,      // the card reads the sectors into its buffer
        SLOT_CARD_COPYING,      // a DMA copies them from the buffer into dst
        SLOT_ROM_COPYING,       // a DMA copies them from the ROM into dst
        SLOT_JOB_RUNNING,       // the job's run() is executing
        SLOT_JOB_FINISHED,      // its run() has returned: its owner hears at
                                // the next step
    } stage;
    io_op_t *owner;             // NULL once canceled: nobody hears of it again
    void *dst;
    uint32_t num_sectors;
    sd_read_t read;             // from the card
    uint64_t ticket;            // from the ROM: its copy, in the PI's queue
} slot;

static bool delivering;         // a callback is running (io_poll asserts)
static io_stats_t stats;

static void start_rom_copy(io_op_t *op);
static void run_job(io_op_t *op);

// op goes into the slot: onto the card; from the ROM, straight to its copy;
// a job, run.
static void admit(io_op_t *op) {
    remove_waiting(op);
    op->io.state = IO_ACTIVE;
    slot.owner = op;
    slot.dst = op->dst;
    slot.num_sectors = op->num_sectors;
    if (op->kind == IO_JOB) {
        run_job(op);
    } else if (op->kind == IO_ROM) {
        start_rom_copy(op);
    } else {
        sd_read_start(&slot.read, op->first_sector, op->num_sectors);
        slot.stage = SLOT_CARD_READING;
    }
}

// A job runs here, with the slot its own, so nothing else is on the bus. It
// may not call into the I/O layer while it runs (each entry asserts): its
// owner hears it's done in the next step, as a transfer's does.
static void run_job(io_op_t *op) {
    running_job = true;
    slot.stage = SLOT_JOB_RUNNING;
    op->run(op, op->ctx);
    running_job = false;
    slot.stage = SLOT_JOB_FINISHED;
}

// From the ROM: one PI DMA of whole sectors (past the file's end, whatever
// follows it in the ROM; the memory has room). Nothing in the cache over the
// memory may be written back over the copy, or read in place of it.
static void start_rom_copy(io_op_t *op) {
    uint32_t len = op->num_sectors * 512;
    data_cache_hit_writeback_invalidate(op->dst, len);
    slot.ticket = dma_read_raw_async(op->dst, op->rom_address, len);
    slot.stage = SLOT_ROM_COPYING;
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
    slot.stage = SLOT_CARD_COPYING;
}

// The copy (or the job) is done: the slot is free, and the owner hears so.
// (A transfer canceled while copying never gets here: its cancel waited for
// the copy and freed the slot.) The slot is freed first, so the callback
// runs with the DMA engine idle and can submit or cancel freely.
static void finish_active(void) {
    io_op_t *op = slot.owner;
    assertf(op, "io: a copy done with nobody to tell");
    slot.owner = NULL;
    slot.stage = SLOT_FREE;
    op->io.state = IO_DONE;
    delivering = true;
    op->done(op, op->ctx);
    delivering = false;
}

// --------------------------------------------------------------------------
// Cancel, and the one call

// A canceled transfer's copy is under way: a PI DMA can't be stopped, so
// wait for it to end, and then the slot is free and its memory the owner's.
// Never inside a callback: callbacks run with the slot free (finish_active).
static void wait_for_canceled_copy(void) {
    assertf(!delivering, "io: a cancel inside a callback found a copy under way");
    uint32_t t0 = TICKS_READ();
    if (slot.stage == SLOT_ROM_COPYING) {
        dma_wait_finished(slot.ticket);
    } else {
        sd_read_dma_wait(&slot.read);
    }
    stats.cancel_waits++;
    stats.cancel_wait_ticks += TICKS_READ() - t0;
    slot.stage = SLOT_FREE;
}

void io_cancel(io_op_t *op) {
    assertf(!running_job, "io: io_cancel from inside a job");
    switch (op->io.state) {
    case IO_WAITING:
        remove_waiting(op);
        op->io.state = IO_CANCELLED;
        break;
    case IO_ACTIVE:
        assertf(slot.owner == op, "io: an active op isn't the slot's");
        op->io.state = IO_CANCELLED;
        slot.owner = NULL;
        switch (slot.stage) {
        case SLOT_CARD_READING:
            // start_copy discards its data when the card is done.
            break;
        case SLOT_CARD_COPYING:
        case SLOT_ROM_COPYING:
            wait_for_canceled_copy();
            break;
        case SLOT_JOB_FINISHED:
            // The job has run; there's nothing left to wait for.
            slot.stage = SLOT_FREE;
            break;
        case SLOT_JOB_RUNNING:
            assertf(0, "io: a cancel while a job runs");
            break;
        case SLOT_FREE:
            assertf(0, "io: an active op with the slot free");
            break;
        }
        break;
    case IO_NEW:
    case IO_DONE:
    case IO_CANCELLED:
        break;
    }
}

// The active op goes on one stage, if it can without waiting.
static bool move_active(void) {
    switch (slot.stage) {
    case SLOT_FREE:
        return false;
    case SLOT_CARD_READING:
        if (!sd_read_ready(&slot.read)) {
            return false;
        }
        start_copy();
        return true;
    case SLOT_CARD_COPYING:
        if (!sd_read_dma_ready(&slot.read)) {
            return false;
        }
        finish_active();
        return true;
    case SLOT_ROM_COPYING:
        if (!dma_finished(slot.ticket)) {
            return false;
        }
        finish_active();
        return true;
    case SLOT_JOB_FINISHED:
        finish_active();
        return true;
    case SLOT_JOB_RUNNING:      // a job runs inside admit, and never across calls
        assertf(0, "io: a job still running between steps");
        return false;
    }
    return false;
}

// One call does everything that's ready (VINES.md, "Step 1, and what
// follows", item 5): it goes round, moving the active op along as far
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
            bool moved = move_active();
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
