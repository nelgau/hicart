#ifndef __IO_H
#define __IO_H

#include <stdbool.h>
#include <stdint.h>

#include "sd/sd_card.h"

// The I/O layer: transfers of sectors from the card into memory, one at a
// time, the lowest key first. DESIGN.md, "I/O: the story".
//
// It knows sectors, memory and keys, and nothing about files, streams or
// reads. Whoever submits a transfer owns it: the transfer's memory is the
// owner's (usually inside its read), and the I/O layer only links it into
// its list. The owner hears back once, when the transfer is done, through
// its callback, and only inside io_poll.
//
// A transfer, in the order it happens:
//
//   io_submit      it waits, with its key
//   (admitted)     it's the lowest key and the card is free: the card reads
//                  its sectors into the SD buffer
//   (copied)       the card read is done: a DMA copies them into its memory
//   done           the copy is done: its callback runs (in io_poll)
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

struct io_transfer_s {
    // The owner's, set before io_submit and not changed after:
    uint32_t first_sector;
    uint32_t num_sectors;       // 1 .. SD_BUFFER_SECTORS
    void *dst;                  // where they go (aligned as sd_read_dma_start needs)
    io_done_t done;
    void *ctx;                  // given back to done

    // Changed only through io_submit and io_set_key:
    io_key_t key;

    // The I/O layer's:
    enum {
        IO_IDLE,                // not submitted, done, or cancelled
        IO_WAITING,             // at the entrance
        IO_READING_CARD,        // admitted: the card is reading its sectors
        IO_COPYING,             // the DMA is copying them into dst
    } state;
    bool cancelled;             // cancelled on the card or while copying
    io_transfer_t *next;        // the waiting list, in submission order
    sd_read_t read;
};

// t waits, with its key, until it's the lowest and the card is free.
// Asserts that t isn't already submitted.
void io_submit(io_transfer_t *t, io_key_t key);

// A waiting transfer's new key. Once it's on the card, its key no longer
// decides anything, and this does nothing.
void io_set_key(io_transfer_t *t, io_key_t key);

// When this returns, you'll never hear about t again:
//   waiting:          it's gone;
//   on the card:      the card finishes, its data is discarded, no copy;
//   copying:          the copy finishes into t's memory after this returns
//                     (step 1, today's loader's behavior: safe only while
//                     there's one transfer at a time and the owner doesn't
//                     reuse the memory until it's done; the next step makes
//                     this wait for the copy, as DESIGN.md's contract says).
// A transfer that isn't submitted, or is done, is left alone.
void io_cancel(io_transfer_t *t);

// Does what's ready, until nothing changes: delivers what finished, then
// starts what can start. Returns true if it did anything. Called by the
// player once a turn, and by whoever is building a wait. Asserts that it
// isn't called from inside a callback.
bool io_poll(void);

// Is a transfer on the card or copying? For FatFs, which reads the card
// directly until its reads become transfers (DESIGN.md, "Step 1, and what
// follows", item 4).
bool io_busy(void);

#endif
