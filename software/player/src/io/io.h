#ifndef __IO_H
#define __IO_H

#include <stdbool.h>
#include <stdint.h>

// The I/O layer: transfers of sectors into memory, from the card or from
// the ROM, one at a time, the lowest key first. VINES.md, "I/O: the story".
// Both kinds wait in one line, so one order decides every read (PLAN, "One
// path for the media").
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
//   (active)       it's the lowest key and the slot is free: from the
//                  card, the card reads its sectors into the SD buffer, then
//                  a DMA copies them into its memory; from the ROM, the copy
//                  is all there is, one PI DMA from the ROM into its memory
//   (done)         the copy is done: its callback runs (in io_poll)
//
// A transfer is submitted once. Done and canceled are final: to transfer
// again, fill in a new one. The same memory is fine, since by then the I/O
// layer holds nothing of it (an active transfer's card read and copy are
// the I/O layer's own, in its slot, not in the owner's transfer).
//
// Nothing here waits, except io_cancel for a copy under way (below).
// Whoever can't go on without the data builds its own wait: submit with key
// 0, then call io_poll until its own condition holds. Never from inside a
// callback (io_poll asserts).

// A key orders transfers: the lowest goes next; on a tie, the one submitted
// first. What a key means is its maker's convention (VINES.md, "A transfer
// and the order"); here it's only a number.
typedef uint64_t io_key_t;

typedef struct io_op_s io_op_t;

// Where an op is in its life. Every operation built on ops lives the same
// one, and says where it is in this type: the volumes' finds and reads, and
// the door's opens and reads (rom_file.h, card_file.h, file.h).
typedef enum {
    IO_NEW,             // filled in, not submitted
    IO_WAITING,         // in the line: its key decides when it goes
    IO_ACTIVE,          // in the slot: on the card, being copied, or running
    IO_DONE,            // its callback has run
    IO_CANCELLED,       // canceled: never told
} io_state_t;

// Callbacks take their op first and ctx last, as at every layer above (the
// volumes', the door's).
//
// The op is done: a transfer's sectors are in its memory, a job has run.
// Runs inside io_poll, once. It may change bookkeeping, submit or cancel transfers, and tell its
// owner; it may not wait for anything, decode, draw, mix, or touch the RSP
// or RDP.
typedef void (*io_done_t)(io_op_t *op, void *ctx);

// A job's work: run once, when it's the job's turn and nothing else is
// under way, inside io_poll. It does what it does and returns; it may not
// call into the I/O layer (it asserts).
typedef void (*io_run_t)(io_op_t *op, void *ctx);

// What kind of op: a transfer of sectors into memory, from the card or from
// the ROM; or a job, work the I/O layer doesn't do itself but schedules like
// a transfer, because it needs the bus too (the ROM's filesystem table, read
// by the CPU over the PI). The card is zero, so an op that names only
// first_sector reads the card.
typedef enum {
    IO_CARD = 0,
    IO_ROM,
    IO_JOB,
} io_kind_t;

// Make a transfer with a compound literal, naming only the owner's fields:
//
//   r->transfer = (io_op_t){ .first_sector = s, .num_sectors = n,
//       .dst = slots, .done = on_done, .ctx = r };
//   r->transfer = (io_op_t){ .kind = IO_ROM, .rom_address = addr,
//       .num_sectors = n, .dst = bytes, .done = on_done, .ctx = r };
//   r->transfer = (io_op_t){ .kind = IO_JOB, .run = look_it_up,
//       .done = on_done, .ctx = r };
//
// That zeroes the I/O layer's part, so the transfer is new. (Setting the
// owner's fields one by one on a used transfer leaves it done or canceled,
// and io_submit asserts.)
struct io_op_s {
    // The owner's:
    io_kind_t kind;
    uint32_t first_sector;      // from the card: where on it
    uint32_t rom_address;       // from the ROM: the PI address of the first
    uint32_t num_sectors;       // from the card, 1 .. SD_BUFFER_SECTORS (its
                                // buffer); from the ROM, 1 or more
    void *dst;                  // where they go: from the card, aligned as
                                // sd_read_dma_start needs; from the ROM, to
                                // IO_ROM_ALIGN, with room for whole sectors
    io_run_t run;               // a job's work (a job has no sectors or dst)
    io_done_t done;
    void *ctx;                  // given back to done

    // The I/O layer's, never touched by the owner (read op->io.state if you
    // like; zero is new):
    struct {
        io_state_t state;
        io_key_t key;           // set by io_submit and io_set_key
        io_op_t *next;          // the waiting list, in submission order
    } io;
};

// A ROM transfer's memory: whole data cache lines, since the cache over it
// is written back and invalidated before the copy, and a line shared with
// other data could be written back over it.
#define IO_ROM_ALIGN 16

// op waits, with its key, until it's the lowest and nothing is under way.
// Asserts that op is new, and that its sectors and memory are as above.
void io_submit(io_op_t *op, io_key_t key);

// A waiting op's new key. Once it's active, its key no longer
// decides anything, and this does nothing.
void io_set_key(io_op_t *op, io_key_t key);

// When this returns, your memory is yours, you'll never hear about op again,
// and op is canceled (VINES.md, "Canceled means never told"):
//   waiting:          it's gone, at once;
//   on the card:      at once; the card finishes, its data is discarded, and
//                     no copy is made;
//   copying:          a PI DMA can't be stopped (the card's buffer's or the
//                     ROM's), so this waits for that one copy to end
//                     (counted: io_stats). It's the only wait
//                     here, and a callback never meets it: callbacks run with
//                     no copy under way.
// A transfer that's new, done or already canceled is left alone.
void io_cancel(io_op_t *op);

// Does everything that's ready: moves the active op along as far as
// it goes without waiting (the card read done starts the copy; the copy done
// runs its callback), and admits the lowest waiting whenever nothing is
// under way, until nothing changes. Returns true if it did anything. Called by
// the player once a turn, and by whoever is building a wait. Asserts that
// it isn't called from inside a callback.
bool io_poll(void);

// Is a transfer on the card or being copied (from the card or the ROM)?
bool io_busy(void);

// What cancel cost: how many cancels waited for a copy under way, and for
// how long in all.
typedef struct {
    uint32_t cancel_waits;
    uint64_t cancel_wait_ticks;         // TICKS_READ ticks
} io_stats_t;

io_stats_t io_stats(void);

#endif
