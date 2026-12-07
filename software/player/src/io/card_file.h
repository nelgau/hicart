#ifndef __CARD_FILE_H
#define __CARD_FILE_H

#include <stdbool.h>
#include <stdint.h>

#include "fat/fat32.h"
#include "io/io.h"

// The card's files, for the streams (DESIGN.md, "Async opens: the story"):
// between a stream, which knows what it needs and how urgently, and the I/O
// layer, which knows transfers. It knows where files are on the card (the
// walker, src/fat/), and nothing about streams.
//
// Two operations: find a file by its path, and read part of a found file
// into memory. Each lives the way a transfer does (io.h):
//
//   (filled in)        new: the owner fills in its part
//   card_*_submit      under way, with a key: one transfer at a time, each
//                      with the operation's key
//   card_*_set_key     a new key, for the transfer waiting now and for every
//                      one after it
//   card_*_cancel      when it returns, the operation's memory is the
//                      owner's, and it never hears about it again
//   (done)             its callback runs, once, inside io_poll
//
// A callback may do what a transfer's may (io.h): change bookkeeping, submit
// or cancel, tell its owner; never wait. Whoever can't go on without an
// operation builds the wait: submit it (or re-key it) with key 0, then call
// io_poll until it's done.

#define CARD_SECTOR_SIZE    FAT32_SECTOR_SIZE

// A found file: its size, and where it is on the card. The owner reads size
// and cluster_sectors; where its pieces are is card_file's business
// (card_file_piece_end).
typedef fat32_file_t card_file_t;

// Where an operation is in its life.
typedef enum {
    CARD_NEW,           // filled in, not submitted
    CARD_WAITING,       // its transfer waits: its key decides when it goes
    CARD_UNDER_WAY,     // its transfer is on the card, or being copied
    CARD_DONE,          // its callback has run
    CARD_CANCELLED,     // cancelled: never told
} card_state_t;

// Mounts the card's volume for the finds, waiting (a read or two, at boot,
// with the card just up: card_disk_mount). A card that isn't FAT32 asserts,
// saying what it is.
void card_file_mount(void);

// --------------------------------------------------------------------------
// Finding a file

typedef struct card_find_s card_find_t;

// The find is done: found says whether the file is there (then its file
// says where).
typedef void (*card_find_done_t)(void *ctx, card_find_t *f, bool found);

// Make a find with a compound literal, naming only the owner's fields (as a
// transfer, io.h).
struct card_find_s {
    // The owner's:
    const char *path;           // without card:/; read until the find ends
    card_file_t *file;          // where the answer goes
    void *sector;               // CARD_SECTOR_SIZE bytes it may use until it ends,
                                // aligned for a copy (io.h)
    card_find_done_t done;
    void *ctx;                  // given back to done

    // card_file's:
    struct {
        enum { FIND_NEW, FIND_WALKING, FIND_DONE, FIND_CANCELLED } phase;
        io_key_t key;
        fat32_find_t walk;
        io_transfer_t transfer; // the sector the walk asks for
    } card;
};

void card_find_submit(card_find_t *f, io_key_t key);
void card_find_set_key(card_find_t *f, io_key_t key);
void card_find_cancel(card_find_t *f);
card_state_t card_find_state(const card_find_t *f);

// --------------------------------------------------------------------------
// Reading a found file

// Where the piece of file holding offset ends on the card: the file offset
// just past it, a cluster boundary (past the file's end, for its last
// piece). A read stays within one piece.
uint32_t card_file_piece_end(const card_file_t *file, uint32_t offset);

typedef struct card_read_s card_read_t;

// The read is done: its bytes are in its memory.
typedef void (*card_read_done_t)(void *ctx, card_read_t *r);

// Make a read with a compound literal, naming only the owner's fields.
struct card_read_s {
    // The owner's:
    const card_file_t *file;
    uint32_t offset;            // at a sector's start
    uint32_t len;               // bytes, at most to the file's end, within one
                                // piece (card_file_piece_end)
    void *dst;                  // aligned for a copy (io.h), with room for len
                                // rounded up to whole sectors
    card_read_done_t done;
    void *ctx;                  // given back to done

    // card_file's:
    struct {
        io_transfer_t transfer;
    } card;
};

void card_read_submit(card_read_t *r, io_key_t key);
void card_read_set_key(card_read_t *r, io_key_t key);
void card_read_cancel(card_read_t *r);
card_state_t card_read_state(const card_read_t *r);
io_key_t card_read_key(const card_read_t *r);

#endif
