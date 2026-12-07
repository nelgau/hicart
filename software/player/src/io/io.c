#include <stddef.h>
#include <libdragon.h>

#include "io/io.h"
#include "sd/sd_card.h"

// See io.h. The file follows a transfer's story: submitted and waiting;
// admitted into the slot; the card read, then the copy; done. Cancel, and
// the one call that moves things along, come last.

// --------------------------------------------------------------------------
// Waiting

// The transfers waiting at the entrance, in the order they were submitted:
// on a tie the one submitted first goes, found by walking from the front.
static io_transfer_t *waiting;

void io_submit(io_transfer_t *t, io_key_t key) {
    assertf(t->io.state == IO_NEW, "io: a transfer is submitted once (state %d)", t->io.state);
    assertf(t->num_sectors >= 1 && t->num_sectors <= SD_BUFFER_SECTORS,
        "io: %lu sectors (1 to %d)", t->num_sectors, SD_BUFFER_SECTORS);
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
// can't start until the copy is out of it. The admitted transfer's card read
// and copy live here, not in the owner's transfer, so cancel can let go of
// the owner at once (io.h).

static struct {
    enum {
        SLOT_FREE,
        SLOT_READING_CARD,      // the card is reading the sectors into its buffer
        SLOT_COPYING,           // the DMA is copying them into dst
    } stage;
    io_transfer_t *owner;       // NULL once cancelled: nobody hears of it again
    void *dst;
    uint32_t num_sectors;
    sd_read_t read;
} slot;

static bool delivering;         // a callback is running (io_poll asserts)
static io_stats_t stats;

// t goes onto the card.
static void admit(io_transfer_t *t) {
    remove_waiting(t);
    t->io.state = IO_ADMITTED;
    slot.owner = t;
    slot.dst = t->dst;
    slot.num_sectors = t->num_sectors;
    sd_read_start(&slot.read, t->first_sector, t->num_sectors);
    slot.stage = SLOT_READING_CARD;
}

// The card read is done: copy the sectors into the owner's memory. If the
// transfer was cancelled on the card, its data is discarded instead, and the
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

// The copy is done: the slot is free, and the owner hears so. (A transfer
// cancelled while copying never gets here: its cancel waited for the copy
// and freed the slot.) The slot is freed first, so the callback runs with
// the DMA engine idle and can submit or cancel freely.
static void end_copy(void) {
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

// A cancelled transfer's copy is under way: a PI DMA can't be stopped, so
// wait for it to end, and then the slot is free and its memory the owner's.
// Never inside a callback: callbacks run with the slot free (end_copy).
static void wait_for_cancelled_copy(void) {
    assertf(!delivering, "io: a cancel inside a callback found a copy under way");
    uint32_t t0 = TICKS_READ();
    sd_read_dma_wait(&slot.read);
    stats.cancel_waits++;
    stats.cancel_wait_ticks += TICKS_READ() - t0;
    slot.stage = SLOT_FREE;
}

void io_cancel(io_transfer_t *t) {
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
            wait_for_cancelled_copy();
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
        if (!sd_read_dma_ready(&slot.read)) {
            return false;
        }
        end_copy();
        return true;
    }
    return false;
}

// One call does everything that's ready (DESIGN.md, "Step 1, and what
// follows", item 5): it goes round, moving the admitted transfer along as far
// as it goes without waiting and admitting the lowest waiting whenever the
// card is free, until nothing changes. So a copy done, its callback, and the
// next transfer onto the card are one call: the card isn't left idle until
// the next.
bool io_poll(void) {
    assertf(!delivering, "io: io_poll from inside a callback");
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
