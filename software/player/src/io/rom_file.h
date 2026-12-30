#ifndef ROM_FILE_H
#define ROM_FILE_H

#include <stdbool.h>
#include <stdint.h>

#include "io/io.h"

// The title's door to its files (TITLE.md, "Step 2: a scene is a file"):
// the shape of the player's card reads (software/player/src/io/card_file.h,
// and VINES.md, "Async opens: the story"), with the ROM's filesystem behind
// it. The title asks for its files only through here, so the card's reads
// can stand here later with nothing above changing. Its reads are the I/O
// layer's transfers from the ROM (io.h), in the one line with the card's;
// its finds keep a short line of their own, until one door serves both
// (PLAN, "One path for the media").
//
// Two operations: find a file by its name, and read part of a found file
// into memory. Each lives as the card's do:
//
//   (filled in)        new: the owner fills in its part
//   rom_*_submit       waiting, with a key: the lowest key goes first, one
//                      thing at a time (a read, in the I/O layer's line; a
//                      find, only when nothing is under way there)
//   rom_*_set_key      a new key, while it waits
//   rom_*_cancel       when it returns, the operation's memory is the
//                      owner's, and it never hears about it again
//   (done)             its callback runs, once, inside rom_file_poll
//
// A callback may change bookkeeping, submit or cancel, and tell its owner;
// never wait. Whoever can't go on without an operation builds the wait:
// submit it with key 0, then call rom_file_poll until it's done.
//
// The reads keep the card's rules, though the ROM doesn't need them, so
// what works here works there: a read starts at a sector, stays within one
// piece of the file (rom_file_piece_end), and lands in memory aligned for
// a copy, with room for its length rounded up to whole sectors.

#define ROM_FILE_SECTOR_SIZE 512
#define ROM_FILE_ALIGN 16           // a copy's memory: whole cache lines

// A found file: its size, and where it is (the door's business).
typedef struct {
    uint32_t size;
    uint32_t rom_address;       // its start, as the PI sees the ROM
} rom_file_t;

// Where an operation is in its life.
typedef enum {
    ROM_NEW,            // filled in, not submitted
    ROM_WAITING,        // waiting its turn: its key decides when
    ROM_UNDER_WAY,      // being copied
    ROM_DONE,           // its callback has run
    ROM_CANCELLED,      // canceled: never told
} rom_state_t;

// What a find carries for the door, first in it.
typedef struct rom_op_s {
    rom_state_t state;
    uint32_t key;
    struct rom_op_s *next;      // in the finds' line
} rom_op_t;

// ---------------------------------------------------------------------------
// Finding a file

typedef struct rom_find_s rom_find_t;

// The find is done: found says whether the file is there (then its file
// says where).
typedef void (*rom_find_done_t)(void *ctx, rom_find_t *f, bool found);

// Make a find with a compound literal, naming only the owner's fields.
struct rom_find_s {
    rom_op_t op;                // the door's
    // The owner's:
    const char *path;           // in the ROM's filesystem, without rom:/
    rom_file_t *file;           // where the answer goes
    rom_find_done_t done;
    void *ctx;                  // given back to done
};

void rom_find_submit(rom_find_t *f, uint32_t key);
void rom_find_set_key(rom_find_t *f, uint32_t key);
void rom_find_cancel(rom_find_t *f);
rom_state_t rom_find_state(const rom_find_t *f);

// ---------------------------------------------------------------------------
// Reading a found file

// Where the piece of file holding offset ends: the file offset just past
// it (on the card, a cluster's end; in the ROM, the whole file is one
// piece). A read stays within one piece.
uint32_t rom_file_piece_end(const rom_file_t *file, uint32_t offset);

typedef struct rom_read_s rom_read_t;

// The read is done: its bytes are in its memory.
typedef void (*rom_read_done_t)(void *ctx, rom_read_t *r);

struct rom_read_s {
    io_transfer_t transfer;     // the door's: the read, as the I/O layer's
    // The owner's:
    const rom_file_t *file;
    uint32_t offset;            // at a sector's start
    uint32_t len;               // bytes, at most to the piece's end
    void *dst;                  // aligned to ROM_FILE_ALIGN, with room for len
                                // rounded up to whole sectors
    rom_read_done_t done;
    void *ctx;                  // given back to done
};

void rom_read_submit(rom_read_t *r, uint32_t key);
void rom_read_set_key(rom_read_t *r, uint32_t key);
void rom_read_cancel(rom_read_t *r);
rom_state_t rom_read_state(const rom_read_t *r);

// ---------------------------------------------------------------------------

// Moves things along: the I/O layer's poll first (a copy that's finished is
// done, its callback runs, and the next transfer starts), then, if nothing
// is under way there, the waiting find with the lowest key. Whatever loop is
// running calls it each time round (TITLE.md, "Step 2", decided). Says
// whether anything happened.
bool rom_file_poll(void);

#endif
