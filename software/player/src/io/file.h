#ifndef FILE_H
#define FILE_H

#include <stdbool.h>
#include <stdint.h>

#include "io/card_file.h"
#include "io/io.h"
#include "io/rom_file.h"

// The door to every file the player reads, by its path, wherever it lives:
// rom:/… in the ROM's filesystem, card:/… on the card (NOTES, "one path,
// step 2's design"). Two operations, open a file and read part of it: the
// shape of open and pread, made never to block.
//
// Behind the door are the volumes, each with its own find and read
// (rom_file.h, card_file.h). Which volume a file is on is the door's
// business alone: nothing outside file.c looks at it, so nothing above
// the door knows or cares where a file lives.
//
// Every operation lives the one life the I/O layer's do (io.h):
//
//   (filled in)        new: the owner fills in its part
//   file_*_submit      waiting in the I/O layer's line, with a key: the
//                      lowest key goes first, one thing at a time
//   file_*_set_key     a new key, while it waits (for an open, for each
//                      sector it walks to, from now on)
//   file_*_cancel      when it returns, the operation's memory is the
//                      owner's, and it never hears about it again
//   (done)             its callback runs, once, inside io_poll
//
// Set key and cancel do nothing to an operation that isn't under way. The
// door has no poll of its own: io_poll is the scheduler, and it drives the
// volumes to completion. A callback may change bookkeeping, submit or
// cancel, and tell its owner; never wait. Whoever can't go on without an
// operation submits it (or re-keys it) with key 0, then waits for it
// (file_open_wait, file_read_wait); an owner that only waits needs no
// callback, and leaves done out.
//
// Callbacks take their object first and ctx last.
//
// A read starts at a sector, stays within one piece of its file
// (file_piece_end), and lands in memory aligned to FILE_ALIGN, with room
// for its length rounded up to whole sectors. These are the strictest of
// the volumes' rules, so a read that works from one works from the other.

#define FILE_SECTOR_SIZE 512
#define FILE_ALIGN 16                   // whole cache lines (io.h, IO_ROM_ALIGN)

// Where a file lives. Nowhere is zero: an operation filled in and not yet
// submitted, or a file not yet opened.
typedef enum {
    FILE_NOWHERE = 0,
    FILE_ROM,                           // rom:/…
    FILE_CARD,                          // card:/…
} file_volume_t;

// Where an operation is in its life, the same at every volume (file.c
// checks that their lives line up).
typedef enum {
    FILE_NEW,           // filled in, not submitted
    FILE_WAITING,       // waiting its turn: its key decides when
    FILE_UNDER_WAY,     // on the card, or being copied
    FILE_DONE,          // its callback has run
    FILE_CANCELLED,     // canceled: never told
} file_state_t;

// ---------------------------------------------------------------------------
// An open file

// The owner embeds it, and reads its size once its open is done.
typedef struct {
    uint32_t size;                      // bytes

    // The door's:
    file_volume_t volume;
    union {
        rom_file_t rom;
        card_file_t card;
    } where;
} file_t;

// Where the piece of the file holding offset ends: the file offset just
// past it. A read can't cross it (on the card, a run of clusters; in the
// ROM, the whole file is one piece). The last piece's end may lie past the
// file's (on the card, its last cluster's end): a read stops at the file's.
uint32_t file_piece_end(const file_t *f, uint32_t offset);

// ---------------------------------------------------------------------------
// Opening a file

typedef struct file_open_s file_open_t;

// The open is done: found says whether the file is there (then its file
// is open).
typedef void (*file_open_done_t)(file_open_t *o, bool found, void *ctx);

// Make an open with a compound literal, naming only the owner's fields.
struct file_open_s {
    // The owner's:
    const char *path;                   // rom:/… or card:/…; read until the open ends
    file_t *file;                       // the open file, if it's found
    void *scratch;                      // FILE_SECTOR_SIZE bytes it may use until
                                        // the open ends, aligned to FILE_ALIGN
                                        // (the card walks its folders in it; the
                                        // ROM leaves it alone)
    file_open_done_t done;              // or none, for an owner that waits
    void *ctx;                          // given back to done

    // The door's:
    file_volume_t volume;               // from the path, at submit
    bool found;                         // once it's done
    union {
        rom_find_t rom;                 // a volume's find is the door's open
        card_find_t card;
    } via;
};

void file_open_submit(file_open_t *o, io_key_t key);
void file_open_set_key(file_open_t *o, io_key_t key);
void file_open_cancel(file_open_t *o);
file_state_t file_open_state(const file_open_t *o);

// Polls the I/O layer until the open is done (or canceled): whether the
// file was found.
bool file_open_wait(file_open_t *o);

// ---------------------------------------------------------------------------
// Reading part of an open file

typedef struct file_read_s file_read_t;

// The read is done: its bytes are in its memory.
typedef void (*file_read_done_t)(file_read_t *r, void *ctx);

// Make a read with a compound literal, naming only the owner's fields.
struct file_read_s {
    // The owner's:
    const file_t *file;                 // open
    uint32_t offset;                    // at a sector's start
    uint32_t len;                       // bytes, within the file and one piece
    void *dst;                          // aligned to FILE_ALIGN, with room for len
                                        // rounded up to whole sectors
    file_read_done_t done;              // or none, for an owner that waits
    void *ctx;                          // given back to done

    // The door's:
    file_volume_t volume;               // the file's, at submit
    union {
        rom_read_t rom;
        card_read_t card;
    } via;
};

void file_read_submit(file_read_t *r, io_key_t key);
void file_read_set_key(file_read_t *r, io_key_t key);
void file_read_cancel(file_read_t *r);
file_state_t file_read_state(const file_read_t *r);
io_key_t file_read_key(const file_read_t *r);  // its key, while it waits

// Polls the I/O layer until the read is done (or canceled).
void file_read_wait(file_read_t *r);

#endif
