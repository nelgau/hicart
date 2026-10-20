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

// The copy is done: the slot is free, and the owner hears so, unless it
// cancelled while the copy was under way. The slot is freed first, so the
// callback runs with the DMA engine idle and can submit or cancel freely.
static void end_copy(void) {
    io_transfer_t *t = slot.owner;
    slot.owner = NULL;
    slot.stage = SLOT_FREE;
    if (!t) {
        return;
    }
    t->io.state = IO_DONE;
    delivering = true;
    t->done(t->ctx, t);
    delivering = false;
}

// --------------------------------------------------------------------------
// Cancel, and the one call

void io_cancel(io_transfer_t *t) {
    switch (t->io.state) {
    case IO_WAITING:
        remove_waiting(t);
        t->io.state = IO_CANCELLED;
        break;
    case IO_ADMITTED:
        // On the card, start_copy discards its data; copying, the copy
        // finishes into its memory and end_copy tells nobody (step 1).
        assertf(slot.owner == t, "io: an admitted transfer isn't the slot's");
        slot.owner = NULL;
        t->io.state = IO_CANCELLED;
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

// Step 1 does one thing per call, as today's loader did: move the admitted
// transfer along one part if it can go on without waiting, or else admit the
// lowest waiting. Going round until nothing changes (DESIGN.md, "One I/O
// call does everything that's ready") is a later step, measured on its own.
bool io_poll(void) {
    assertf(!delivering, "io: io_poll from inside a callback");
    if (slot.stage != SLOT_FREE) {
        return move_admitted();
    }
    if (!waiting) {
        return false;
    }
    admit(lowest_waiting());
    return true;
}

bool io_move_admitted(void) {
    assertf(!delivering, "io: io_move_admitted from inside a callback");
    return move_admitted();
}

bool io_busy(void) {
    return slot.stage != SLOT_FREE;
}
