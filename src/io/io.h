#ifndef __IO_H
#define __IO_H

#include <stdbool.h>
#include <stdint.h>

// The I/O layer: transfers of sectors from the card into memory, one at a
// time, the lowest key first. DESIGN.md, "I/O: the story".
//
// It knows sectors, memory and keys, and nothing about files, streams or
// reads. Whoever submits a transfer owns it: the transfer's memory is the
// owner's (usually inside its read), and the I/O layer only links it into
// its waiting list. The owner hears back once, when the transfer is done,
// through its callback, and only inside io_poll.
//
// A transfer, in the order it happens:
//
//   (filled in)    new: the owner fills in its sectors, memory and callback
//   io_submit      waiting, with its key
//   (admitted)     it's the lowest key and the card is free: the card reads
//                  its sectors into the SD buffer, then a DMA copies them
//                  into its memory
//   (done)         the copy is done: its callback runs (in io_poll)
//
// A transfer is submitted once. Done and cancelled are final: to transfer
// again, fill in a new one. The same memory is fine, since by then the I/O
// layer holds nothing of it (an admitted transfer's card read and copy are
// the I/O layer's own, in its slot, not in the owner's transfer).
//
// Nothing here waits, except io_cancel for a copy under way (below).
// Whoever can't go on without the data builds its own wait: submit with key
// 0, then call io_poll until its own condition holds. Never from inside a
// callback (io_poll asserts).

// A key orders transfers: the lowest goes next; on a tie, the one submitted
// first. What a key means is its maker's convention (DESIGN.md, "A transfer
// and the order"); here it's only a number.
typedef uint64_t io_key_t;

typedef struct io_transfer_s io_transfer_t;

// The transfer is done: its sectors are in its memory. Runs inside io_poll,
// once. It may change bookkeeping, submit or cancel transfers, and tell its
// owner; it may not wait for anything, decode, draw, mix, or touch the RSP
// or RDP.
typedef void (*io_done_t)(void *ctx, io_transfer_t *t);

// Make a transfer with a compound literal, naming only the owner's fields:
//
//   r->transfer = (io_transfer_t){ .first_sector = s, .num_sectors = n,
//       .dst = slots, .done = on_done, .ctx = r };
//
// That zeroes the I/O layer's part, so the transfer is new. (Setting the
// owner's fields one by one on a used transfer leaves it done or cancelled,
// and io_submit asserts.)
struct io_transfer_s {
    // The owner's:
    uint32_t first_sector;
    uint32_t num_sectors;       // 1 .. SD_BUFFER_SECTORS
    void *dst;                  // where they go (aligned as sd_read_dma_start needs)
    io_done_t done;
    void *ctx;                  // given back to done

    // The I/O layer's, never touched by the owner (read t->io.state if you
    // like; zero is new):
    struct {
        enum {
            IO_NEW,             // filled in, not submitted
            IO_WAITING,         // at the entrance
            IO_ADMITTED,        // on the card, or being copied into dst
            IO_DONE,            // its callback has run
            IO_CANCELLED,       // io_cancel ended it
        } state;
        io_key_t key;           // set by io_submit and io_set_key
        io_transfer_t *next;    // the waiting list, in submission order
    } io;
};

// t waits, with its key, until it's the lowest and the card is free.
// Asserts that t is new.
void io_submit(io_transfer_t *t, io_key_t key);

// A waiting transfer's new key. Once it's admitted, its key no longer
// decides anything, and this does nothing.
void io_set_key(io_transfer_t *t, io_key_t key);

// When this returns, your memory is yours, you'll never hear about t again,
// and t is cancelled (DESIGN.md, "Cancelled means never told"):
//   waiting:          it's gone, at once;
//   on the card:      at once; the card finishes, its data is discarded, and
//                     no copy is made;
//   copying:          a PI DMA can't be stopped, so this waits for that one
//                     copy to end (counted: io_stats). It's the only wait
//                     here, and a callback never meets it: callbacks run with
//                     no copy under way.
// A transfer that's new, done or already cancelled is left alone.
void io_cancel(io_transfer_t *t);

// Moves the admitted transfer along, or admits the next: what today's
// loader did in one call (step 1). Returns true if it did anything. Called
// by the player once a turn, and by whoever is building a wait. Asserts
// that it isn't called from inside a callback.
bool io_poll(void);

// Is a transfer on the card or being copied?
bool io_busy(void);

// Moves the admitted transfer along one part, if it can without waiting,
// and admits nothing. Returns true if it did anything. Temporary, for the
// one wait today's loader made without starting anything new: a stream's
// open, while FatFs reads the card directly, builds it from this (while
// (io_busy()) io_move_admitted()), until FatFs's reads become transfers
// (DESIGN.md, "Step 1, and what follows", item 4). Asserts that it isn't
// called from inside a callback.
bool io_move_admitted(void);

// What cancel cost: how many cancels waited for a copy under way, and for
// how long in all.
typedef struct {
    uint32_t cancel_waits;
    uint64_t cancel_wait_ticks;         // TICKS_READ ticks
} io_stats_t;

io_stats_t io_stats(void);

#endif
