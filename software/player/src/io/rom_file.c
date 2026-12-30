#include <libdragon.h>

#include "io/rom_file.h"

// The door's reads are the I/O layer's transfers from the ROM, so its rules
// are the I/O layer's.
_Static_assert(ROM_FILE_ALIGN == IO_ROM_ALIGN, "a read's memory, aligned as the I/O layer's ROM transfers");
_Static_assert(ROM_FILE_SECTOR_SIZE == 512, "the I/O layer's sectors");

// ---------------------------------------------------------------------------
// Finding

static rom_state_t state_of(const io_transfer_t *t)
{
    switch (t->io.state) {
    case IO_NEW:        return ROM_NEW;
    case IO_WAITING:    return ROM_WAITING;
    case IO_ADMITTED:   return ROM_UNDER_WAY;
    case IO_DONE:       return ROM_DONE;
    case IO_CANCELLED:  return ROM_CANCELLED;
    }
    return ROM_NEW;
}

static void find_run(void *ctx, io_transfer_t *t);
static void find_done(void *ctx, io_transfer_t *t);

// The owner's compound literal left the job new; a find is submitted once.
void rom_find_submit(rom_find_t *f, io_key_t key)
{
    assertf(f->job.io.state == IO_NEW, "rom_file: a find submitted twice");
    f->job.from = IO_JOB;
    f->job.run = find_run;
    f->job.done = find_done;
    f->job.ctx = f;
    f->found = false;
    io_submit(&f->job, key);
}

void rom_find_set_key(rom_find_t *f, io_key_t key) { io_set_key(&f->job, key); }
void rom_find_cancel(rom_find_t *f) { io_cancel(&f->job); }
rom_state_t rom_find_state(const rom_find_t *f) { return state_of(&f->job); }

// The filesystem's table is in the ROM too, but small, and read by the CPU
// without waiting on anything; but over the bus, so it's a job: it runs when
// its turn comes and nothing else is under way (io.h).
static void find_run(void *ctx, io_transfer_t *t)
{
    (void)t;
    rom_find_t *f = ctx;
    int handle = dfs_open(f->path);
    if (handle >= 0) {
        f->file->size = (uint32_t)dfs_size(handle);
        f->file->rom_address = (uint32_t)dfs_rom_addr(f->path);
        dfs_close(handle);
        f->found = f->file->rom_address != 0;
    }
}

// The job is done: tell the find's owner (inside io_poll).
static void find_done(void *ctx, io_transfer_t *t)
{
    (void)t;
    rom_find_t *f = ctx;
    f->done(f->ctx, f, f->found);
}

// ---------------------------------------------------------------------------
// Reading

uint32_t rom_file_piece_end(const rom_file_t *file, uint32_t offset)
{
    (void)offset;
    return file->size;  // contiguous in the ROM: one piece
}

// The read's transfer is done: tell the read's owner (inside io_poll).
static void transfer_done(void *ctx, io_transfer_t *t)
{
    (void)t;
    rom_read_t *r = ctx;
    r->done(r->ctx, r);
}

// Whole sectors, as the card reads: past the file's end the bytes are
// whatever follows it in the ROM, and the memory has room for them.
void rom_read_submit(rom_read_t *r, io_key_t key)
{
    assertf(r->offset % ROM_FILE_SECTOR_SIZE == 0, "rom_file: a read at %lu, not a sector's start",
            (unsigned long)r->offset);
    assertf(r->len > 0 && r->offset + r->len <= rom_file_piece_end(r->file, r->offset),
            "rom_file: a read of %lu at %lu, past its piece's end (%lu)", (unsigned long)r->len,
            (unsigned long)r->offset, (unsigned long)rom_file_piece_end(r->file, r->offset));
    assertf(((uintptr_t)r->dst & (ROM_FILE_ALIGN - 1)) == 0, "rom_file: a read into %p, not aligned", r->dst);
    uint32_t sectors = (r->len + ROM_FILE_SECTOR_SIZE - 1) / ROM_FILE_SECTOR_SIZE;
    r->transfer = (io_transfer_t){ .from = IO_FROM_ROM, .rom_address = r->file->rom_address + r->offset,
                                   .num_sectors = sectors, .dst = r->dst, .done = transfer_done, .ctx = r };
    io_submit(&r->transfer, key);
}

void rom_read_set_key(rom_read_t *r, io_key_t key) { io_set_key(&r->transfer, key); }
void rom_read_cancel(rom_read_t *r) { io_cancel(&r->transfer); }

rom_state_t rom_read_state(const rom_read_t *r) { return state_of(&r->transfer); }
io_key_t rom_read_key(const rom_read_t *r) { return r->transfer.io.key; }
