#include <libdragon.h>

#include "io/rom_file.h"

// The door's state: what waits, and what's under way. One operation at a
// time, as the card has one transfer at a time.
static rom_op_t *waiting;       // a list, in the order submitted
static rom_op_t *under_way;     // a read being copied, or NULL

static void wait_in_line(rom_op_t *op, uint32_t key, bool is_read)
{
    assertf(op->state == ROM_NEW, "rom_file: submitted twice");
    op->state = ROM_WAITING;
    op->key = key;
    op->is_read = is_read;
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
    if (op->state == ROM_WAITING) {
        leave_line(op);
    } else if (op->state == ROM_UNDER_WAY) {
        // A copy can't be stopped: the memory is the owner's again only once
        // it's finished.
        dma_wait_finished(op->ticket);
        under_way = NULL;
    }
    if (op->state != ROM_DONE)
        op->state = ROM_CANCELLED;
}

// ---------------------------------------------------------------------------
// Finding

void rom_find_submit(rom_find_t *f, uint32_t key) { wait_in_line(&f->op, key, false); }
void rom_find_set_key(rom_find_t *f, uint32_t key) { set_key(&f->op, key); }
void rom_find_cancel(rom_find_t *f) { cancel(&f->op); }
rom_state_t rom_find_state(const rom_find_t *f) { return f->op.state; }

// The filesystem's table is in the ROM too, but small, and read by the CPU
// without waiting on anything: a find is done as soon as its turn comes.
static void find(rom_find_t *f)
{
    bool found = false;
    int handle = dfs_open(f->path);
    if (handle >= 0) {
        f->file->size = (uint32_t)dfs_size(handle);
        f->file->rom = (uint32_t)dfs_rom_addr(f->path);
        dfs_close(handle);
        found = f->file->rom != 0;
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

void rom_read_submit(rom_read_t *r, uint32_t key)
{
    assertf(r->offset % ROM_FILE_SECTOR_SIZE == 0, "rom_file: a read at %lu, not a sector's start",
            (unsigned long)r->offset);
    assertf(r->len > 0 && r->offset + r->len <= rom_file_piece_end(r->file, r->offset),
            "rom_file: a read of %lu at %lu, past its piece's end (%lu)", (unsigned long)r->len,
            (unsigned long)r->offset, (unsigned long)rom_file_piece_end(r->file, r->offset));
    assertf(((uintptr_t)r->dst & (ROM_FILE_ALIGN - 1)) == 0, "rom_file: a read into %p, not aligned", r->dst);
    wait_in_line(&r->op, key, true);
}

void rom_read_set_key(rom_read_t *r, uint32_t key) { set_key(&r->op, key); }
void rom_read_cancel(rom_read_t *r) { cancel(&r->op); }
rom_state_t rom_read_state(const rom_read_t *r) { return r->op.state; }

// Whole sectors, as the card reads: past the file's end the bytes are
// whatever follows it in the ROM, and the memory has room for them.
static void start(rom_read_t *r)
{
    uint32_t len = (r->len + ROM_FILE_SECTOR_SIZE - 1) & ~(uint32_t)(ROM_FILE_SECTOR_SIZE - 1);
    // Nothing in the cache over this memory may be written back over the
    // copy, or read in place of it (as the player's SD reads do).
    data_cache_hit_writeback_invalidate(r->dst, len);
    r->op.ticket = dma_read_raw_async(r->dst, r->file->rom + r->offset, len);
    r->op.state = ROM_UNDER_WAY;
    under_way = &r->op;
}

// ---------------------------------------------------------------------------

bool rom_file_poll(void)
{
    if (under_way != NULL) {
        if (!dma_finished(under_way->ticket))
            return false;
        rom_read_t *r = (rom_read_t *)under_way;
        under_way = NULL;
        r->op.state = ROM_DONE;
        r->done(r->ctx, r);
        return true;
    }
    if (waiting == NULL)
        return false;
    // The lowest key goes first; of equal keys, the first submitted.
    rom_op_t *next = waiting;
    for (rom_op_t *op = waiting->next; op != NULL; op = op->next)
        if (op->key < next->key)
            next = op;
    leave_line(next);
    if (next->is_read)
        start((rom_read_t *)next);
    else
        find((rom_find_t *)next);
    return true;
}
