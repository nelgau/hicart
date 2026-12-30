// Host tests for the door to the files (src/io/file.c): that each
// operation reaches the volume its path names, with what the owner gave it;
// that the volume's answer comes back as the door's, object first and ctx
// last, once; and that an operation not yet submitted is new, and left
// alone. The volumes are stand-ins here, each operation finishing when the
// test says so: the real ones have tests of their own (io-test-host,
// card-file-test-host), and the frames prove them together. make
// file-test-host; prints FILE TEST PASSED or FAILED.

#include <setjmp.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <libdragon.h>    // the host stand-in (tests/host/): assertf

#include "io/file.h"

// --------------------------------------------------------------------------
// Checks, and expected asserts

static int failures;

static void check(bool ok, const char *what) {
    if (!ok) {
        printf("  FAILED: %s\n", what);
        failures++;
    }
}

static jmp_buf assert_jump;
static bool expecting_assert;

void host_assert_failed(const char *file, int line, const char *cond, const char *fmt, ...) {
    if (expecting_assert) {
        expecting_assert = false;
        longjmp(assert_jump, 1);
    }
    va_list ap;
    va_start(ap, fmt);
    printf("%s:%d: assert failed: %s: ", file, line, cond);
    vprintf(fmt, ap);
    printf("\nFILE TEST FAILED\n");
    va_end(ap);
    exit(1);
}

// The statement must assert.
#define EXPECT_ASSERT(stmt, what) do {                  \
        expecting_assert = true;                        \
        if (setjmp(assert_jump) == 0) {                 \
            stmt;                                       \
            expecting_assert = false;                   \
            check(false, "asserts: " what);             \
        }                                               \
    } while (0)

// --------------------------------------------------------------------------
// The stand-in volumes. Each keeps its operation's life in the I/O layer's
// state and key inside it, as the real ones do, and remembers the last call
// it was given.

static struct {
    const char *call;               // the last volume function called
    const void *op;                 // with which of its operations
    io_key_t key;
} last;

static void heard(const char *call, const void *op, io_key_t key) {
    last.call = call;
    last.op = op;
    last.key = key;
}

static void submit_io(io_transfer_t *t, io_key_t key) {
    t->io.state = IO_WAITING;
    t->io.key = key;
}

static void set_key_io(io_transfer_t *t, io_key_t key) {
    if (t->io.state == IO_WAITING) {
        t->io.key = key;
    }
}

static void cancel_io(io_transfer_t *t) {
    if (t->io.state == IO_WAITING || t->io.state == IO_ADMITTED) {
        t->io.state = IO_CANCELLED;
    }
}

// The I/O layer's states, in the volumes' order (file.c checks the
// volumes' against the door's).
static int life(const io_transfer_t *t) { return (int)t->io.state; }

void rom_find_submit(rom_find_t *f, io_key_t key) { heard("rom_find_submit", f, key); submit_io(&f->job, key); }
void rom_find_set_key(rom_find_t *f, io_key_t key) { heard("rom_find_set_key", f, key); set_key_io(&f->job, key); }
void rom_find_cancel(rom_find_t *f) { heard("rom_find_cancel", f, 0); cancel_io(&f->job); }
rom_state_t rom_find_state(const rom_find_t *f) { return (rom_state_t)life(&f->job); }
uint32_t rom_file_piece_end(const rom_file_t *file, uint32_t offset) {
    heard("rom_file_piece_end", file, offset);
    return file->size;
}
void rom_read_submit(rom_read_t *r, io_key_t key) { heard("rom_read_submit", r, key); submit_io(&r->transfer, key); }
void rom_read_set_key(rom_read_t *r, io_key_t key) { heard("rom_read_set_key", r, key); set_key_io(&r->transfer, key); }
void rom_read_cancel(rom_read_t *r) { heard("rom_read_cancel", r, 0); cancel_io(&r->transfer); }
rom_state_t rom_read_state(const rom_read_t *r) { return (rom_state_t)life(&r->transfer); }
io_key_t rom_read_key(const rom_read_t *r) { return r->transfer.io.key; }

void card_find_submit(card_find_t *f, io_key_t key) { heard("card_find_submit", f, key); submit_io(&f->card.transfer, key); }
void card_find_set_key(card_find_t *f, io_key_t key) { heard("card_find_set_key", f, key); set_key_io(&f->card.transfer, key); }
void card_find_cancel(card_find_t *f) { heard("card_find_cancel", f, 0); cancel_io(&f->card.transfer); }
card_state_t card_find_state(const card_find_t *f) { return (card_state_t)life(&f->card.transfer); }
uint32_t card_file_piece_end(const card_file_t *file, uint32_t offset) {
    heard("card_file_piece_end", file, offset);
    return offset + 4096;           // a stand-in: pieces of 4 KiB
}
void card_read_submit(card_read_t *r, io_key_t key) { heard("card_read_submit", r, key); submit_io(&r->card.transfer, key); }
void card_read_set_key(card_read_t *r, io_key_t key) { heard("card_read_set_key", r, key); set_key_io(&r->card.transfer, key); }
void card_read_cancel(card_read_t *r) { heard("card_read_cancel", r, 0); cancel_io(&r->card.transfer); }
card_state_t card_read_state(const card_read_t *r) { return (card_state_t)life(&r->card.transfer); }
io_key_t card_read_key(const card_read_t *r) { return r->card.transfer.io.key; }

// The volume finishes an operation, as io_poll would: done, then told.
static void rom_find_finish(rom_find_t *f, bool found, uint32_t size) {
    f->job.io.state = IO_DONE;
    if (found) {
        f->file->size = size;
        f->file->rom_address = 0x10100000;
    }
    f->done(f->ctx, f, found);
}

static void card_find_finish(card_find_t *f, bool found, uint32_t size) {
    f->card.transfer.io.state = IO_DONE;
    if (found) {
        f->file->size = size;
    }
    f->done(f->ctx, f, found);
}

static void rom_read_finish(rom_read_t *r) {
    r->transfer.io.state = IO_DONE;
    r->done(r->ctx, r);
}

static void card_read_finish(card_read_t *r) {
    r->card.transfer.io.state = IO_DONE;
    r->done(r->ctx, r);
}

// The I/O layer's poll, for the waits: the operation the test hands it
// finishes on the third poll, as if its turn came and went.
static struct {
    void (*finish)(void *op);
    void *op;
    int polls;
} poll;

bool io_poll(void) {
    poll.polls++;
    if (poll.finish && poll.polls == 3) {
        poll.finish(poll.op);
        poll.finish = NULL;
    }
    return poll.finish != NULL;
}

static void finish_rom_find_found(void *op) { rom_find_finish(op, true, 777); }
static void finish_card_find_missing(void *op) { card_find_finish(op, false, 0); }
static void finish_card_read(void *op) { card_read_finish(op); }

// --------------------------------------------------------------------------
// Owners, and what they heard

typedef struct {
    int told;
    bool found;
    const void *op;                 // the object the callback was given
} heard_t;

static void on_open(file_open_t *o, bool found, void *ctx) {
    heard_t *h = ctx;
    h->told++;
    h->found = found;
    h->op = o;
}

static void on_read(file_read_t *r, void *ctx) {
    heard_t *h = ctx;
    h->told++;
    h->op = r;
}

static __attribute__((aligned(16))) uint8_t scratch[FILE_SECTOR_SIZE];
static __attribute__((aligned(16))) uint8_t memory[8192];

static void start(const char *name) {
    printf("%s\n", name);
    last = (typeof(last)){0};
}

static bool called(const char *call, const void *op) {
    return last.call && strcmp(last.call, call) == 0 && last.op == op;
}

// --------------------------------------------------------------------------
// The tests

static void test_open_in_the_rom(void) {
    start("an open in the ROM");
    file_t file = {0};
    heard_t h = {0};
    file_open_t o = { .path = "rom:/mask.scene", .file = &file, .scratch = scratch, .done = on_open, .ctx = &h };
    check(file_open_state(&o) == FILE_NEW, "new");
    file_open_submit(&o, 7);
    check(called("rom_find_submit", &o.via.rom) && last.key == 7, "the ROM's find, with its key");
    check(strcmp(o.via.rom.path, "mask.scene") == 0, "the path within the ROM");
    check(o.via.rom.file == &file.where.rom, "the answer goes in the file");
    check(file_open_state(&o) == FILE_WAITING, "waiting");
    file_open_set_key(&o, 3);
    check(called("rom_find_set_key", &o.via.rom) && o.via.rom.job.io.key == 3, "a new key, given to the ROM");
    rom_find_finish(&o.via.rom, true, 12345);
    check(h.told == 1 && h.found && h.op == &o, "told once, found, with the open first");
    check(file_open_state(&o) == FILE_DONE, "done");
    check(file.volume == FILE_ROM && file.size == 12345, "the file: in the ROM, its size");
    check(file_piece_end(&file, 0) == 12345 && called("rom_file_piece_end", &file.where.rom),
          "its pieces are the ROM's to say");
}

static void test_open_on_the_card(void) {
    start("an open on the card, of what isn't there");
    file_t file = {0};
    heard_t h = {0};
    file_open_t o = { .path = "card:/vines/2016/may/a.m1v", .file = &file, .scratch = scratch,
                      .done = on_open, .ctx = &h };
    file_open_submit(&o, 9);
    check(called("card_find_submit", &o.via.card) && last.key == 9, "the card's find, with its key");
    check(strcmp(o.via.card.path, "vines/2016/may/a.m1v") == 0, "the path within the card");
    check(o.via.card.sector == scratch, "the scratch lent to the card's walk");
    check(o.via.card.file == &file.where.card, "the answer goes in the file");
    file_open_set_key(&o, 2);
    check(called("card_find_set_key", &o.via.card) && o.via.card.card.transfer.io.key == 2,
          "a new key, given to the card");
    card_find_finish(&o.via.card, false, 0);
    check(h.told == 1 && !h.found && h.op == &o, "told once, not found");
}

static void test_opens_canceled(void) {
    start("opens canceled, on each volume");
    file_t file = {0};
    heard_t h = {0};
    file_open_t o = { .path = "card:/top.txt", .file = &file, .scratch = scratch, .done = on_open, .ctx = &h };
    file_open_submit(&o, 1);
    file_open_cancel(&o);
    check(called("card_find_cancel", &o.via.card), "the card's find canceled");
    check(file_open_state(&o) == FILE_CANCELLED, "canceled");
    o = (file_open_t){ .path = "rom:/mask.scene", .file = &file, .scratch = scratch, .done = on_open, .ctx = &h };
    file_open_submit(&o, 1);
    file_open_cancel(&o);
    check(called("rom_find_cancel", &o.via.rom), "the ROM's find canceled");
    check(file_open_state(&o) == FILE_CANCELLED, "canceled");
    check(h.told == 0, "never told");
}

static void test_reads(void) {
    start("reads, from each volume");
    file_t rom = {0}, card = {0};
    heard_t h = {0};
    file_open_t o1 = { .path = "rom:/a", .file = &rom, .scratch = scratch, .done = on_open, .ctx = &h };
    file_open_t o2 = { .path = "card:/b", .file = &card, .scratch = scratch, .done = on_open, .ctx = &h };
    file_open_submit(&o1, 0);
    rom_find_finish(&o1.via.rom, true, 6000);
    file_open_submit(&o2, 0);
    card_find_finish(&o2.via.card, true, 9000);

    h = (heard_t){0};
    file_read_t r = { .file = &rom, .offset = 512, .len = 1000, .dst = memory, .done = on_read, .ctx = &h };
    check(file_read_state(&r) == FILE_NEW && file_read_key(&r) == 0, "new, with no key");
    file_read_submit(&r, 4);
    check(called("rom_read_submit", &r.via.rom) && last.key == 4, "the ROM's read, with its key");
    check(r.via.rom.file == &rom.where.rom && r.via.rom.offset == 512 && r.via.rom.len == 1000 &&
          r.via.rom.dst == memory, "what the owner gave it");
    check(file_read_state(&r) == FILE_WAITING && file_read_key(&r) == 4, "waiting, its key");
    file_read_set_key(&r, 2);
    check(file_read_key(&r) == 2, "a new key");
    r.via.rom.transfer.io.state = IO_ADMITTED;
    check(file_read_state(&r) == FILE_UNDER_WAY, "under way");
    rom_read_finish(&r.via.rom);
    check(h.told == 1 && h.op == &r, "told once, with the read first");
    check(file_read_state(&r) == FILE_DONE, "done");

    h = (heard_t){0};
    r = (file_read_t){ .file = &rom, .offset = 0, .len = 512, .dst = memory, .done = on_read, .ctx = &h };
    file_read_submit(&r, 4);
    file_read_cancel(&r);
    check(called("rom_read_cancel", &r.via.rom) && file_read_state(&r) == FILE_CANCELLED, "canceled");
    check(h.told == 0, "never told");

    h = (heard_t){0};
    r = (file_read_t){ .file = &card, .offset = 4096, .len = 512, .dst = memory, .done = on_read, .ctx = &h };
    file_read_submit(&r, 5);
    check(called("card_read_submit", &r.via.card) && last.key == 5, "the card's read, with its key");
    check(r.via.card.file == &card.where.card && r.via.card.offset == 4096 && r.via.card.len == 512,
          "what the owner gave it");
    file_read_set_key(&r, 1);
    check(called("card_read_set_key", &r.via.card) && file_read_key(&r) == 1, "a new key, given to the card");
    card_read_finish(&r.via.card);
    check(h.told == 1 && h.op == &r && file_read_state(&r) == FILE_DONE, "done, told once");

    h = (heard_t){0};
    r = (file_read_t){ .file = &card, .offset = 0, .len = 512, .dst = memory, .done = on_read, .ctx = &h };
    file_read_submit(&r, 5);
    file_read_cancel(&r);
    check(called("card_read_cancel", &r.via.card) && file_read_state(&r) == FILE_CANCELLED, "canceled");
    check(h.told == 0, "never told");
    check(file_piece_end(&card, 4096) == 8192 && called("card_file_piece_end", &card.where.card),
          "its pieces are the card's to say");
}

static void test_not_yet_submitted(void) {
    start("operations not yet submitted");
    file_open_t o = {0};
    file_read_t r = {0};            // as an owner's, before its first read
    check(file_open_state(&o) == FILE_NEW && file_read_state(&r) == FILE_NEW, "new");
    check(file_read_key(&r) == 0, "no key");
    file_open_set_key(&o, 1);
    file_open_cancel(&o);
    file_read_set_key(&r, 1);
    file_read_cancel(&r);
    check(last.call == NULL, "set key and cancel reach no volume");
}

static void test_the_door_s_rules(void) {
    start("the door's rules");
    file_t file = {0}, unopened = {0};
    heard_t h = {0};
    file_open_t o = { .path = "mask.scene", .file = &file, .scratch = scratch, .done = on_open, .ctx = &h };
    EXPECT_ASSERT(file_open_submit(&o, 0), "a path on no volume");
    o = (file_open_t){ .path = "sd:/mask.scene", .file = &file, .scratch = scratch, .done = on_open, .ctx = &h };
    EXPECT_ASSERT(file_open_submit(&o, 0), "a volume there isn't");
    o = (file_open_t){ .path = "rom:/mask.scene", .file = &file, .done = on_open, .ctx = &h };
    EXPECT_ASSERT(file_open_submit(&o, 0), "no scratch, even for the ROM");
    o = (file_open_t){ .path = "rom:/mask.scene", .file = &file, .scratch = scratch + 8, .done = on_open, .ctx = &h };
    EXPECT_ASSERT(file_open_submit(&o, 0), "scratch not aligned");
    o = (file_open_t){ .path = "rom:/mask.scene", .file = &file, .scratch = scratch, .done = on_open, .ctx = &h };
    file_open_submit(&o, 0);
    EXPECT_ASSERT(file_open_submit(&o, 0), "an open submitted twice");
    rom_find_finish(&o.via.rom, true, 4000);

    file_read_t r = { .file = &unopened, .len = 512, .dst = memory, .done = on_read, .ctx = &h };
    EXPECT_ASSERT(file_read_submit(&r, 0), "a read of a file not open");
    EXPECT_ASSERT(file_piece_end(&unopened, 0), "the pieces of a file not open");
    r = (file_read_t){ .file = &file, .len = 512, .dst = memory + 8, .done = on_read, .ctx = &h };
    EXPECT_ASSERT(file_read_submit(&r, 0), "memory not aligned, even for the ROM");
    r = (file_read_t){ .file = &file, .len = 512, .dst = memory, .done = on_read, .ctx = &h };
    file_read_submit(&r, 0);
    EXPECT_ASSERT(file_read_submit(&r, 0), "a read submitted twice");
}

static void test_waits(void) {
    start("waits, with no callback");
    file_t file = {0};
    file_open_t o = { .path = "rom:/mask.scene", .file = &file, .scratch = scratch };
    EXPECT_ASSERT(file_open_wait(&o), "a wait for an open not submitted");
    file_open_submit(&o, 0);
    poll = (typeof(poll)){ .finish = finish_rom_find_found, .op = &o.via.rom };
    check(file_open_wait(&o), "found");
    check(poll.polls == 3 && file_open_state(&o) == FILE_DONE, "polled until it was done, no further");
    check(file.size == 777, "the file's size");

    file_t card = {0};
    o = (file_open_t){ .path = "card:/nothing", .file = &card, .scratch = scratch };
    file_open_submit(&o, 0);
    poll = (typeof(poll)){ .finish = finish_card_find_missing, .op = &o.via.card };
    check(!file_open_wait(&o) && poll.polls == 3, "not found");

    card.volume = FILE_CARD;        // as if it had been found
    card.size = 4096;
    file_read_t r = { .file = &card, .len = 512, .dst = memory };
    EXPECT_ASSERT(file_read_wait(&r), "a wait for a read not submitted");
    file_read_submit(&r, 0);
    poll = (typeof(poll)){ .finish = finish_card_read, .op = &r.via.card };
    file_read_wait(&r);
    check(poll.polls == 3 && file_read_state(&r) == FILE_DONE, "polled until it was done, no further");

    file_read_cancel(&(file_read_t){0});
    r = (file_read_t){ .file = &card, .len = 512, .dst = memory };
    file_read_submit(&r, 0);
    file_read_cancel(&r);
    poll = (typeof(poll)){0};
    file_read_wait(&r);
    check(poll.polls == 0, "a canceled read: no wait at all");
    poll = (typeof(poll)){0};
}

int main(void) {
    test_open_in_the_rom();
    test_open_on_the_card();
    test_opens_canceled();
    test_reads();
    test_not_yet_submitted();
    test_the_door_s_rules();
    test_waits();
    printf(failures ? "FILE TEST FAILED (%d)\n" : "FILE TEST PASSED\n", failures);
    return failures ? 1 : 0;
}
