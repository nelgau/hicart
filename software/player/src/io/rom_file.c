#include <libdragon.h>

#include "io/rom_file.h"

// The door's reads are the I/O layer's transfers from the ROM, so its rules
// are the I/O layer's.
_Static_assert(ROM_FILE_ALIGN == IO_ROM_ALIGN, "a read's memory, aligned as the I/O layer's ROM transfers");
_Static_assert(ROM_FILE_SECTOR_SIZE == 512, "the I/O layer's sectors");

// The finds' line, in the order submitted. A read waits in the I/O layer's
// line instead (io.h), with the card's transfers.
static rom_op_t *waiting;

static void wait_in_line(rom_op_t *op, uint32_t key)
{
    assertf(op->state == ROM_NEW, "rom_file: submitted twice");
    op->state = ROM_WAITING;
    op->key = key;
    op->next = NULL;
    rom_op_t **end = &waiting;
    while (*end != NULL)
        end = &(*end)->next;
    *end = op;
}

static void leave_line(rom_op_t *op)
{
    for (rom_op_t **at = &waiting; *at != NULL; at = &(*at)->next) {
        if (*at == op) {
            *at = op->next;
            op->next = NULL;
            return;
        }
    }
}

static void set_key(rom_op_t *op, uint32_t key)
{
    op->key = key;      // while it waits, the key decides when; after, nothing
}

static void cancel(rom_op_t *op)
{
    if (op->state == ROM_WAITING)
        leave_line(op);
    if (op->state != ROM_DONE)
        op->state = ROM_CANCELLED;
}

// ---------------------------------------------------------------------------
// Finding

void rom_find_submit(rom_find_t *f, uint32_t key) { wait_in_line(&f->op, key); }
void rom_find_set_key(rom_find_t *f, uint32_t key) { set_key(&f->op, key); }
void rom_find_cancel(rom_find_t *f) { cancel(&f->op); }
rom_state_t rom_find_state(const rom_find_t *f) { return f->op.state; }

// The filesystem's table is in the ROM too, but small, and read by the CPU
// without waiting on anything: a find is done as soon as its turn comes,
// which is when nothing is under way in the I/O layer, as when the door had
// one line for both.
static void find(rom_find_t *f)
{
    bool found = false;
    int handle = dfs_open(f->path);
    if (handle >= 0) {
        f->file->size = (uint32_t)dfs_size(handle);
        f->file->rom_address = (uint32_t)dfs_rom_addr(f->path);
        dfs_close(handle);
        found = f->file->rom_address != 0;
    }
    f->op.state = ROM_DONE;
    f->done(f->ctx, f, found);
}

// ---------------------------------------------------------------------------
// Reading

uint32_t rom_file_piece_end(const rom_file_t *file, uint32_t offset)
{
    (void)offset;
    return file->size;  // contiguous in the ROM: one piece
}

// The read's transfer is done: tell the read's owner (inside io_poll, so
// inside rom_file_poll).
static void transfer_done(void *ctx, io_transfer_t *t)
{
    (void)t;
    rom_read_t *r = ctx;
    r->done(r->ctx, r);
}

// Whole sectors, as the card reads: past the file's end the bytes are
// whatever follows it in the ROM, and the memory has room for them.
void rom_read_submit(rom_read_t *r, uint32_t key)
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

void rom_read_set_key(rom_read_t *r, uint32_t key) { io_set_key(&r->transfer, key); }
void rom_read_cancel(rom_read_t *r) { io_cancel(&r->transfer); }

rom_state_t rom_read_state(const rom_read_t *r)
{
    switch (r->transfer.io.state) {
    case IO_NEW:        return ROM_NEW;
    case IO_WAITING:    return ROM_WAITING;
    case IO_ADMITTED:   return ROM_UNDER_WAY;
    case IO_DONE:       return ROM_DONE;
    case IO_CANCELLED:  return ROM_CANCELLED;
    }
    return ROM_NEW;
}

// ---------------------------------------------------------------------------

bool rom_file_poll(void)
{
    bool did_anything = io_poll();
    if (waiting == NULL || io_busy())
        return did_anything;
    // The lowest key goes first; of equal keys, the first submitted.
    rom_op_t *next = waiting;
    for (rom_op_t *op = waiting->next; op != NULL; op = op->next)
        if (op->key < next->key)
            next = op;
    leave_line(next);
    find((rom_find_t *)next);
    return true;
}
