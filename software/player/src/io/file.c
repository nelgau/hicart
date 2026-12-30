#include <string.h>

#include <libdragon.h>

#include "io/file.h"

// The door (file.h): each operation asks the file's volume to do it, and
// turns the volume's answer back into the door's. Every function is one
// switch on the volume, with every volume named and no default, so the
// compiler says where a new volume would be missing.

// The volumes' rules are the door's, or looser.
_Static_assert(FILE_SECTOR_SIZE == ROM_FILE_SECTOR_SIZE, "the ROM's sectors");
_Static_assert(FILE_SECTOR_SIZE == CARD_SECTOR_SIZE, "the card's sectors");
_Static_assert(FILE_ALIGN == ROM_FILE_ALIGN, "the ROM's alignment");
_Static_assert(FILE_ALIGN % 8 == 0, "the card's alignment, 8 bytes, within it (sd_card.h)");

// Every operation lives one life (io.h): each volume's states are the
// door's, in name and in value, so a state passes through as it is.
#define SAME_LIFE(state)                                                        \
    _Static_assert((int)FILE_##state == (int)ROM_##state &&                     \
                   (int)FILE_##state == (int)CARD_##state,                      \
                   "the volumes' lives line up: " #state)
SAME_LIFE(NEW);
SAME_LIFE(WAITING);
SAME_LIFE(UNDER_WAY);
SAME_LIFE(DONE);
SAME_LIFE(CANCELLED);

// The volumes' answers, turned into the door's: the same news, with the
// door's object first and ctx last.
static void rom_open_done(void *ctx, rom_find_t *f, bool found);
static void card_open_done(void *ctx, card_find_t *f, bool found);
static void rom_read_done(void *ctx, rom_read_t *r);
static void card_read_done(void *ctx, card_read_t *r);

// ---------------------------------------------------------------------------
// Where a file lives

// Takes prefix off the front of path, if it's there.
static bool strip(const char **path, const char *prefix)
{
    size_t n = strlen(prefix);
    bool there = strncmp(*path, prefix, n) == 0;
    if (there) {
        *path += n;
    }
    return there;
}

// The volume a path names; the path becomes the path within it.
static file_volume_t volume_of(const char **path)
{
    const char *whole = *path;
    file_volume_t volume = FILE_NOWHERE;
    if (strip(path, "rom:/")) {
        volume = FILE_ROM;
    } else if (strip(path, "card:/")) {     // the card's name in libdragon too (card_disk.h)
        volume = FILE_CARD;
    }
    assertf(volume != FILE_NOWHERE, "file: %s isn't on a volume (rom:/… or card:/…)", whole);
    return volume;
}

uint32_t file_piece_end(const file_t *f, uint32_t offset)
{
    uint32_t end = 0;
    switch (f->volume) {
    case FILE_ROM:
        end = rom_file_piece_end(&f->where.rom, offset);
        break;
    case FILE_CARD:
        end = card_file_piece_end(&f->where.card, offset);
        break;
    case FILE_NOWHERE:
        assertf(false, "file: the pieces of a file not open");
        break;
    }
    return end;
}

// ---------------------------------------------------------------------------
// Opening

// The owner's compound literal left the open nowhere; an open is submitted
// once. The scratch is lent whatever the volume, so the owner needn't know.
void file_open_submit(file_open_t *o, io_key_t key)
{
    assertf(o->volume == FILE_NOWHERE, "file: an open of %s submitted twice", o->path);
    assertf(o->scratch && ((uintptr_t)o->scratch & (FILE_ALIGN - 1)) == 0,
            "file: an open of %s with scratch at %p, not aligned to %d", o->path, o->scratch, FILE_ALIGN);
    const char *within = o->path;
    o->volume = volume_of(&within);
    o->file->volume = o->volume;
    switch (o->volume) {
    case FILE_ROM:
        o->via.rom = (rom_find_t){ .path = within, .file = &o->file->where.rom,
                                   .done = rom_open_done, .ctx = o };
        rom_find_submit(&o->via.rom, key);
        break;
    case FILE_CARD:
        o->via.card = (card_find_t){ .path = within, .file = &o->file->where.card, .sector = o->scratch,
                                     .done = card_open_done, .ctx = o };
        card_find_submit(&o->via.card, key);
        break;
    case FILE_NOWHERE:
        break;
    }
}

void file_open_set_key(file_open_t *o, io_key_t key)
{
    switch (o->volume) {
    case FILE_ROM:
        rom_find_set_key(&o->via.rom, key);
        break;
    case FILE_CARD:
        card_find_set_key(&o->via.card, key);
        break;
    case FILE_NOWHERE:
        break;
    }
}

void file_open_cancel(file_open_t *o)
{
    switch (o->volume) {
    case FILE_ROM:
        rom_find_cancel(&o->via.rom);
        break;
    case FILE_CARD:
        card_find_cancel(&o->via.card);
        break;
    case FILE_NOWHERE:
        break;
    }
}

file_state_t file_open_state(const file_open_t *o)
{
    file_state_t state = FILE_NEW;
    switch (o->volume) {
    case FILE_ROM:
        state = (file_state_t)rom_find_state(&o->via.rom);
        break;
    case FILE_CARD:
        state = (file_state_t)card_find_state(&o->via.card);
        break;
    case FILE_NOWHERE:
        break;
    }
    return state;
}

// Until it's neither waiting nor under way: done, or canceled.
static bool ended(file_state_t state)
{
    return state != FILE_WAITING && state != FILE_UNDER_WAY;
}

bool file_open_wait(file_open_t *o)
{
    assertf(o->volume != FILE_NOWHERE, "file: a wait for an open not submitted");
    while (!ended(file_open_state(o))) {
        io_poll();
    }
    return o->found;
}

// The open is done, at either volume: the file's size, then the owner told.
static void open_done(file_open_t *o, bool found, uint32_t size)
{
    o->found = found;
    if (found) {
        o->file->size = size;
    }
    if (o->done) {
        o->done(o, found, o->ctx);
    }
}

static void rom_open_done(void *ctx, rom_find_t *f, bool found)
{
    (void)f;
    file_open_t *o = ctx;
    open_done(o, found, o->file->where.rom.size);
}

static void card_open_done(void *ctx, card_find_t *f, bool found)
{
    (void)f;
    file_open_t *o = ctx;
    open_done(o, found, o->file->where.card.size);
}

// ---------------------------------------------------------------------------
// Reading

// The owner's compound literal left the read nowhere; a read is submitted
// once. The memory is held to the strictest volume's rule, whatever the file's.
void file_read_submit(file_read_t *r, io_key_t key)
{
    assertf(r->volume == FILE_NOWHERE, "file: a read submitted twice");
    assertf(r->file->volume != FILE_NOWHERE, "file: a read of a file not open");
    assertf(((uintptr_t)r->dst & (FILE_ALIGN - 1)) == 0, "file: a read into %p, not aligned to %d",
            r->dst, FILE_ALIGN);
    r->volume = r->file->volume;
    switch (r->volume) {
    case FILE_ROM:
        r->via.rom = (rom_read_t){ .file = &r->file->where.rom, .offset = r->offset, .len = r->len,
                                   .dst = r->dst, .done = rom_read_done, .ctx = r };
        rom_read_submit(&r->via.rom, key);
        break;
    case FILE_CARD:
        r->via.card = (card_read_t){ .file = &r->file->where.card, .offset = r->offset, .len = r->len,
                                     .dst = r->dst, .done = card_read_done, .ctx = r };
        card_read_submit(&r->via.card, key);
        break;
    case FILE_NOWHERE:
        break;
    }
}

void file_read_set_key(file_read_t *r, io_key_t key)
{
    switch (r->volume) {
    case FILE_ROM:
        rom_read_set_key(&r->via.rom, key);
        break;
    case FILE_CARD:
        card_read_set_key(&r->via.card, key);
        break;
    case FILE_NOWHERE:
        break;
    }
}

void file_read_cancel(file_read_t *r)
{
    switch (r->volume) {
    case FILE_ROM:
        rom_read_cancel(&r->via.rom);
        break;
    case FILE_CARD:
        card_read_cancel(&r->via.card);
        break;
    case FILE_NOWHERE:
        break;
    }
}

file_state_t file_read_state(const file_read_t *r)
{
    file_state_t state = FILE_NEW;
    switch (r->volume) {
    case FILE_ROM:
        state = (file_state_t)rom_read_state(&r->via.rom);
        break;
    case FILE_CARD:
        state = (file_state_t)card_read_state(&r->via.card);
        break;
    case FILE_NOWHERE:
        break;
    }
    return state;
}

io_key_t file_read_key(const file_read_t *r)
{
    io_key_t key = 0;
    switch (r->volume) {
    case FILE_ROM:
        key = rom_read_key(&r->via.rom);
        break;
    case FILE_CARD:
        key = card_read_key(&r->via.card);
        break;
    case FILE_NOWHERE:
        break;
    }
    return key;
}

void file_read_wait(file_read_t *r)
{
    assertf(r->volume != FILE_NOWHERE, "file: a wait for a read not submitted");
    while (!ended(file_read_state(r))) {
        io_poll();
    }
}

// The read is done, at either volume: the owner told.
static void read_done(file_read_t *r)
{
    if (r->done) {
        r->done(r, r->ctx);
    }
}

static void rom_read_done(void *ctx, rom_read_t *r)
{
    (void)r;
    read_done(ctx);
}

static void card_read_done(void *ctx, card_read_t *r)
{
    (void)r;
    read_done(ctx);
}
