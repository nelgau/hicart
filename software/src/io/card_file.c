#include <stddef.h>
#include <libdragon.h>

#include "io/card_file.h"

// See card_file.h. Each operation is a little state machine over transfers,
// one at a time: a find steps the walker on each sector it asks for; a read
// is one transfer, its sectors worked out from the file's extents.

#define KEY_MOST_URGENT     ((io_key_t)0)       // must 0 (DESIGN.md, "A transfer and the order")

// The card's volume, as the walker sees it: mounted at boot.
static fat32_volume_t card_file_volume;

// --------------------------------------------------------------------------
// Mounting

// One sector, waited for: its callback sets the waiter's flag.
static void sector_arrived(void *ctx, io_transfer_t *t) {
    (void)t;
    *(bool *)ctx = true;
}

void card_file_mount(void) {
    // A copy writes whole cache lines, so the sector has its own (io.h).
    __attribute__((aligned(16))) uint8_t sector[CARD_SECTOR_SIZE];
    fat32_find_t mount;
    fat32_status_t st = fat32_mount_start(&mount, &card_file_volume);
    while (st == FAT32_WANTS_SECTOR) {
        bool arrived = false;
        io_transfer_t t = {
            .first_sector = fat32_find_sector(&mount), .num_sectors = 1, .dst = sector,
            .done = sector_arrived, .ctx = &arrived,
        };
        io_submit(&t, KEY_MOST_URGENT);
        while (!arrived) {
            io_poll();
        }
        st = fat32_find_step(&mount, sector);
    }
}

// --------------------------------------------------------------------------
// Finding a file
//
// The story, in the order it happens:
//
//   card_find_submit   the walk starts at the root folder, and asks for its
//                      first sector: the find's transfer, with its key
//   sector_done        the sector is in the find's memory: the walk steps on
//                      it, and asks for the next (a new transfer, the same
//                      key), or ends: found or not, the owner is told
//
// The walker's step is a fixed amount of work (one sector: 16 folder entries
// or 128 FAT entries), so it's done inside the transfer's callback.

static void sector_done(void *ctx, io_transfer_t *t);

// The walk asks for a sector: it's the find's transfer, with the find's key.
static void ask_for_sector(card_find_t *f) {
    f->card.transfer = (io_transfer_t){
        .first_sector = fat32_find_sector(&f->card.walk), .num_sectors = 1, .dst = f->sector,
        .done = sector_done, .ctx = f,
    };
    io_submit(&f->card.transfer, f->card.key);
}

void card_find_submit(card_find_t *f, io_key_t key) {
    assertf(f->card.phase == FIND_NEW, "card_file: a find of %s submitted twice", f->path);
    assertf(card_file_volume.mounted, "card_file: a find before the card's volume is mounted");
    f->card.phase = FIND_WALKING;
    f->card.key = key;
    fat32_status_t st = fat32_find_start(&f->card.walk, &card_file_volume, f->path, f->file);
    assertf(st == FAT32_WANTS_SECTOR, "card_file: the find of %s didn't start", f->path);
    ask_for_sector(f);
}

static void sector_done(void *ctx, io_transfer_t *t) {
    (void)t;
    card_find_t *f = ctx;
    fat32_status_t st = fat32_find_step(&f->card.walk, f->sector);
    switch (st) {
    case FAT32_WANTS_SECTOR:
        ask_for_sector(f);
        return;
    case FAT32_FOUND:
    case FAT32_NOT_FOUND:
        f->card.phase = FIND_DONE;
        f->done(f->ctx, f, st == FAT32_FOUND);
        return;
    case FAT32_MOUNTED:
        break;
    }
    assertf(0, "card_file: the find of %s ended as a mount", f->path);
}

// A find that isn't under way is left alone.
void card_find_set_key(card_find_t *f, io_key_t key) {
    if (f->card.phase != FIND_WALKING) {
        return;
    }
    f->card.key = key;
    io_set_key(&f->card.transfer, key);
}

// The walk stops where it is: its sector's transfer is cancelled (io_cancel
// waits for a copy under way into the find's memory). A find that isn't
// under way is left alone.
void card_find_cancel(card_find_t *f) {
    if (f->card.phase != FIND_WALKING) {
        return;
    }
    io_cancel(&f->card.transfer);
    f->card.phase = FIND_CANCELLED;
}

card_state_t card_find_state(const card_find_t *f) {
    switch (f->card.phase) {
    case FIND_NEW:
        return CARD_NEW;
    case FIND_WALKING:
        return f->card.transfer.io.state == IO_ADMITTED ? CARD_UNDER_WAY : CARD_WAITING;
    case FIND_DONE:
        return CARD_DONE;
    case FIND_CANCELLED:
        return CARD_CANCELLED;
    }
    return CARD_NEW;
}

// --------------------------------------------------------------------------
// Reading a found file

// The piece of the file holding offset.
static const fat32_extent_t *extent_holding(const card_file_t *file, uint32_t offset) {
    for (int i = file->num_extents - 1; i >= 0; i--) {
        if (file->extent[i].offset <= offset) {
            return &file->extent[i];
        }
    }
    assertf(0, "card_file: offset %lu isn't in the file", offset);
    return NULL;
}

uint32_t card_file_piece_end(const card_file_t *file, uint32_t offset) {
    const fat32_extent_t *e = extent_holding(file, offset);
    return e->offset + e->count * CARD_SECTOR_SIZE;
}

static void read_transfer_done(void *ctx, io_transfer_t *t) {
    (void)t;
    card_read_t *r = ctx;
    r->done(r->ctx, r);
}

void card_read_submit(card_read_t *r, io_key_t key) {
    const card_file_t *file = r->file;
    assertf(r->offset % CARD_SECTOR_SIZE == 0, "card_file: a read at %lu, inside a sector", r->offset);
    assertf(r->offset < file->size && r->len > 0 && r->len <= file->size - r->offset,
        "card_file: a read of %lu bytes at %lu, past the file's end (%lu)", r->len, r->offset,
        file->size);
    const fat32_extent_t *e = extent_holding(file, r->offset);
    uint32_t sectors = (r->len + CARD_SECTOR_SIZE - 1) / CARD_SECTOR_SIZE;
    assertf(r->offset + sectors * CARD_SECTOR_SIZE <= e->offset + e->count * CARD_SECTOR_SIZE,
        "card_file: a read of %lu bytes at %lu, across pieces of the file", r->len, r->offset);
    r->card.transfer = (io_transfer_t){
        .first_sector = e->sector + (r->offset - e->offset) / CARD_SECTOR_SIZE,
        .num_sectors = sectors, .dst = r->dst,
        .done = read_transfer_done, .ctx = r,
    };
    io_submit(&r->card.transfer, key);
}

void card_read_set_key(card_read_t *r, io_key_t key) {
    io_set_key(&r->card.transfer, key);
}

void card_read_cancel(card_read_t *r) {
    io_cancel(&r->card.transfer);
}

card_state_t card_read_state(const card_read_t *r) {
    switch (r->card.transfer.io.state) {
    case IO_NEW:
        return CARD_NEW;
    case IO_WAITING:
        return CARD_WAITING;
    case IO_ADMITTED:
        return CARD_UNDER_WAY;
    case IO_DONE:
        return CARD_DONE;
    case IO_CANCELLED:
        return CARD_CANCELLED;
    }
    return CARD_NEW;
}

io_key_t card_read_key(const card_read_t *r) {
    return r->card.transfer.io.key;
}
