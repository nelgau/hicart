// Host tests for the card's files (src/io/card_file.c): each operation's
// life, through the real I/O layer (src/io/io.c) and the walker, on the
// walker's image of folders in an MBR, with a file in pieces among them
// (c8k-mbr-folders.img, scripts/make-fat32-test-images.py), against a fake card
// that serves the image's sectors, finishing each read and copy at once or
// when the test lets it. FatFs, built for the host as in the FAT32 test,
// says what a file's bytes are. make card-file-test-host; prints CARD FILE
// TEST PASSED or FAILED.
//
//   card-file-test-host IMAGES_DIR

#include <setjmp.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <libdragon.h>    // the host stand-in (tests/host/): assertf

#include "ff.h"
#include "diskio.h"
#include "io/card_file.h"
#include "io/io.h"
#include "sd/sd_card.h"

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
    printf("\nCARD FILE TEST FAILED\n");
    va_end(ap);
    exit(1);
}

// The statement must assert, before it changes anything.
#define EXPECT_ASSERT(stmt, what) do {                  \
        expecting_assert = true;                        \
        if (setjmp(assert_jump) == 0) {                 \
            stmt;                                       \
            expecting_assert = false;                   \
            check(false, "asserts: " what);             \
        }                                               \
    } while (0)

// --------------------------------------------------------------------------
// The fake card: the image's sectors. A card read or a copy finishes the
// second time it's looked at (as if time passed between two io_polls), unless
// the card is held; each copy's memory is remembered, in order, so a test can
// see whose sector went when.

static FILE *image;

static void read_image(uint32_t sector, void *dst, uint32_t count) {
    memset(dst, 0, count * 512);
    if (fseek(image, (long)sector * 512, SEEK_SET) == 0) {
        size_t n = fread(dst, 1, count * 512, image);
        (void)n;                    // past the image's end: zeros
    }
}

#define MAX_COPIES 4096

static struct {
    bool held;                      // reads and copies don't finish
    bool reading, copying;
    int looks;                      // at the read or the copy under way
    uint32_t sector, count;
    int reads;
    void *copied_to[MAX_COPIES];    // each copy's memory, in order
    int copies;
} card;

void sd_read_start(sd_read_t *r, uint32_t sector, uint32_t count) {
    *r = (sd_read_t){ .sector = sector, .count = count };
    card.reading = true;
    card.looks = 0;
    card.sector = sector;
    card.count = count;
    card.reads++;
}

bool sd_read_ready(sd_read_t *r) {
    if (card.reading && !card.held && card.looks++ >= 1) {
        card.reading = false;
        r->done = true;
    }
    return r->done;
}

void sd_read_dma_start(sd_read_t *r, void *dst, uint32_t first, uint32_t n) {
    (void)r;
    read_image(card.sector + first, dst, n);
    if (card.copies < MAX_COPIES) {
        card.copied_to[card.copies] = dst;
    }
    card.copies++;
    card.copying = true;
    card.looks = 0;
}

bool sd_read_dma_ready(sd_read_t *r) {
    (void)r;
    if (card.copying && !card.held && card.looks++ >= 1) {
        card.copying = false;
    }
    return !card.copying;
}

void sd_read_dma_wait(sd_read_t *r) {
    (void)r;
    card.copying = false;
}

// The I/O layer copies from the ROM too; the card's files never ask it to.
uint64_t dma_read_raw_async(void *ram_address, uint32_t pi_address, unsigned long len) {
    (void)ram_address; (void)pi_address; (void)len;
    assertf(0, "card_file test: a copy from the ROM");
    return 0;
}
bool dma_finished(uint64_t ticket) {
    (void)ticket;
    assertf(0, "card_file test: a copy from the ROM");
    return true;
}
void dma_wait_finished(uint64_t ticket) {
    (void)ticket;
    assertf(0, "card_file test: a copy from the ROM");
}
void data_cache_hit_writeback_invalidate(volatile void *addr, unsigned long len) {
    (void)addr; (void)len;
}

// --------------------------------------------------------------------------
// FatFs's side: the same image

DSTATUS disk_initialize(BYTE pdrv) { (void)pdrv; return 0; }
DSTATUS disk_status(BYTE pdrv) { (void)pdrv; return 0; }
DRESULT disk_read(BYTE pdrv, BYTE *buff, LBA_t sector, UINT count) {
    (void)pdrv;
    read_image((uint32_t)sector, buff, count);
    return RES_OK;
}
DRESULT disk_write(BYTE pdrv, const BYTE *buff, LBA_t sector, UINT count) {
    (void)pdrv; (void)buff; (void)sector; (void)count;
    return RES_WRPRT;
}
DRESULT disk_ioctl(BYTE pdrv, BYTE cmd, void *buff) {
    (void)pdrv; (void)buff;
    return cmd == CTRL_SYNC ? RES_OK : RES_PARERR;
}
DWORD get_fattime(void) { return 0; }

// FatFs's bytes of path, from offset: how many it read.
static UINT fatfs_read(const char *path, uint32_t offset, void *dst, UINT len) {
    char full[300];
    snprintf(full, sizeof(full), "0:/%s", path);
    FIL fil;
    UINT got = 0;
    if (f_open(&fil, full, FA_READ) == FR_OK && f_lseek(&fil, offset) == FR_OK) {
        f_read(&fil, dst, len, &got);
        f_close(&fil);
    }
    return got;
}

// --------------------------------------------------------------------------
// Operations, and who heard back

// The image, for the fake card and for FatFs. Only one: the card's volume
// mounts once, at boot.
static void use_image(const char *dir, const char *name) {
    char path[600];
    snprintf(path, sizeof(path), "%s/%s", dir, name);
    image = fopen(path, "rb");
    if (!image) {
        printf("can't open %s\nCARD FILE TEST FAILED\n", path);
        exit(1);
    }
    static FATFS fs;
    if (f_mount(&fs, "0:", 1) != FR_OK) {
        printf("FatFs can't mount %s\nCARD FILE TEST FAILED\n", path);
        exit(1);
    }
}

typedef struct {
    int told;                       // how many times the find said it's done
    bool found;
} heard_t;

static void on_find_done(void *ctx, card_find_t *f, bool found) {
    (void)f;
    heard_t *h = ctx;
    h->told++;
    h->found = found;
}

static void on_read_done(void *ctx, card_read_t *r) {
    (void)r;
    ((heard_t *)ctx)->told++;
}

// The sector memory of a find, aligned for a copy as a stream's slot is.
typedef struct {
    __attribute__((aligned(16))) uint8_t bytes[CARD_SECTOR_SIZE];
} sector_t;

static card_find_t make_find(const char *path, card_file_t *file, sector_t *sector, heard_t *h) {
    *h = (heard_t){0};
    return (card_find_t){ .path = path, .file = file, .sector = sector->bytes,
                          .done = on_find_done, .ctx = h };
}

// The I/O layer, until nothing is under way or waiting.
static void poll_until_idle(void) {
    while (io_poll() || io_busy()) {
    }
}

// How many of the copies so far went into memory m.
static int copies_into(const void *m) {
    int n = 0;
    for (int i = 0; i < card.copies && i < MAX_COPIES; i++) {
        n += card.copied_to[i] == m;
    }
    return n;
}

static void start(const char *name) {
    printf("%s\n", name);
    card = (typeof(card)){0};
}

// Every test ends with nothing waiting and nothing under way.
static void finish(void) {
    check(!io_busy(), "nothing under way at the end");
    check(!io_poll(), "nothing waiting at the end");
}

// The walker's own answer for path, walked straight on the image.
static fat32_status_t walk_directly(const char *path, card_file_t *file) {
    static fat32_volume_t vol;
    fat32_find_t f;
    sector_t sector;
    vol = (fat32_volume_t){0};
    fat32_status_t st = fat32_find_start(&f, &vol, path, file);
    while (st == FAT32_WANTS_SECTOR) {
        read_image(fat32_find_sector(&f), sector.bytes, 1);
        st = fat32_find_step(&f, sector.bytes);
    }
    return st;
}

static bool same_file(const card_file_t *a, const card_file_t *b) {
    if (a->size != b->size || a->cluster_sectors != b->cluster_sectors ||
        a->num_extents != b->num_extents) {
        return false;
    }
    for (int i = 0; i < a->num_extents; i++) {
        if (a->extent[i].offset != b->extent[i].offset ||
            a->extent[i].sector != b->extent[i].sector ||
            a->extent[i].count != b->extent[i].count) {
            return false;
        }
    }
    return true;
}

// --------------------------------------------------------------------------
// The tests

#define DEEP_FILE   "vines/2016/may/2016-05-01.ixWOBgjwE76.m1v"     // c8k-mbr-folders
#define TOP_FILE    "top.txt"
#define IN_PIECES   "vines/2016/may/in-pieces.bin"

static void test_find_life(void) {
    start("a find's life");
    card_file_t file, direct;
    sector_t sector;
    heard_t h;
    card_find_t f = make_find(DEEP_FILE, &file, &sector, &h);
    check(card_find_state(&f) == CARD_NEW, "new");
    card_find_submit(&f, 5);
    check(card_find_state(&f) == CARD_WAITING, "submitted: waiting");
    check(h.told == 0, "not told before the I/O layer runs");
    check(io_poll(), "admits its first sector");
    check(card_find_state(&f) == CARD_UNDER_WAY, "its sector on the card: under way");
    poll_until_idle();
    check(card_find_state(&f) == CARD_DONE, "done");
    check(h.told == 1 && h.found, "told once: found");
    check(walk_directly(DEEP_FILE, &direct) == FAT32_FOUND && same_file(&file, &direct),
        "the walker's own answer");
    check(card.copies > 3 && copies_into(sector.bytes) == card.copies,
        "every sector it asked for, into its memory, folders deep");
    finish();
}

static void test_find_missing(void) {
    start("a find of what isn't there");
    card_file_t file;
    sector_t sector;
    heard_t h;
    card_find_t f = make_find("vines/2016/june/nothing.m1v", &file, &sector, &h);
    card_find_submit(&f, 5);
    poll_until_idle();
    check(card_find_state(&f) == CARD_DONE && h.told == 1 && !h.found, "done, told once: not found");
    finish();
}

static void test_find_canceled(void) {
    start("a find canceled: waiting, on the card, between sectors");
    card_file_t file;
    sector_t sector;
    heard_t h;

    card_find_t a = make_find(DEEP_FILE, &file, &sector, &h);
    card_find_submit(&a, 5);
    card_find_cancel(&a);
    check(card_find_state(&a) == CARD_CANCELLED, "waiting: canceled");
    poll_until_idle();
    check(h.told == 0 && card.reads == 0, "never told, nothing read");

    card_find_t b = make_find(DEEP_FILE, &file, &sector, &h);
    card.held = true;
    card_find_submit(&b, 5);
    io_poll();
    check(card_find_state(&b) == CARD_UNDER_WAY, "its sector on the card");
    memset(sector.bytes, 0xA5, sizeof(sector.bytes));
    card_find_cancel(&b);
    check(card_find_state(&b) == CARD_CANCELLED, "on the card: canceled at once");
    card.held = false;
    poll_until_idle();
    check(h.told == 0, "never told");
    check(sector.bytes[0] == 0xA5 && sector.bytes[511] == 0xA5, "its memory untouched after");

    card_find_t c = make_find(DEEP_FILE, &file, &sector, &h);
    card_find_submit(&c, 5);
    int polls = 0;
    while (card.copies < 3 && polls++ < 100) {
        io_poll();
    }
    check(card_find_state(&c) == CARD_WAITING || card_find_state(&c) == CARD_UNDER_WAY,
        "a few sectors in, still walking");
    card_find_cancel(&c);
    poll_until_idle();
    check(card_find_state(&c) == CARD_CANCELLED && h.told == 0, "between sectors: canceled, never told");
    finish();
}

static void test_finds_and_keys(void) {
    start("two finds: the lower key's sectors go first; a new key, at once; key 0 goes next");
    card_file_t file_a, file_b;
    sector_t sector_a, sector_b;
    heard_t ha, hb;

    // B's key is lower: all of B, then all of A.
    card_find_t a = make_find(DEEP_FILE, &file_a, &sector_a, &ha);
    card_find_t b = make_find(TOP_FILE, &file_b, &sector_b, &hb);
    card_find_submit(&a, 20);
    card_find_submit(&b, 10);
    poll_until_idle();
    int b_sectors = copies_into(sector_b.bytes);
    bool b_first = true;
    for (int i = 0; i < b_sectors; i++) {
        b_first &= card.copied_to[i] == sector_b.bytes;
    }
    check(ha.found && hb.found && b_first, "both found, B's sectors first");

    // A first; after its first sector, B gets a lower key: B's go next.
    card = (typeof(card)){0};
    a = make_find(DEEP_FILE, &file_a, &sector_a, &ha);
    b = make_find(DEEP_FILE, &file_b, &sector_b, &hb);
    card_find_submit(&a, 10);
    card_find_submit(&b, 20);
    while (card.copies < 1) {
        io_poll();
    }
    card_find_set_key(&b, 5);
    poll_until_idle();
    int a_sectors = copies_into(sector_a.bytes);
    bool order = card.copied_to[0] == sector_a.bytes;
    // B's sectors all come right after A's first (A's second may already
    // have been waiting when B was re-keyed: B goes before it all the same).
    for (int i = 1; i <= copies_into(sector_b.bytes); i++) {
        order &= card.copied_to[i] == sector_b.bytes;
    }
    check(ha.found && hb.found && a_sectors > 1 && order, "re-keyed, B's sectors went next");

    // A, a should, walking; B at key 0 goes next, after A's sector under way.
    card = (typeof(card)){0};
    a = make_find(DEEP_FILE, &file_a, &sector_a, &ha);
    b = make_find(TOP_FILE, &file_b, &sector_b, &hb);
    card_find_submit(&a, (1ull << 63) | 100);
    io_poll();
    card_find_submit(&b, 0);
    poll_until_idle();
    order = card.copied_to[0] == sector_a.bytes;
    for (int i = 1; i <= copies_into(sector_b.bytes); i++) {
        order &= card.copied_to[i] == sector_b.bytes;
    }
    check(ha.found && hb.found && order, "key 0 went next, after the sector on the card");
    finish();
}

static void test_reads(void) {
    start("reads: a file in pieces, piece by piece, against FatFs's bytes");
    card_file_t file;
    sector_t sector;
    heard_t h;
    card_find_t f = make_find(IN_PIECES, &file, &sector, &h);
    card_find_submit(&f, 0);
    poll_until_idle();
    check(h.found && file.num_extents > 1, "found, in several pieces");

    static __attribute__((aligned(16))) uint8_t got[4096], want[4096];
    int pieces_crossed = 0;
    bool all_same = true;
    uint32_t piece_end = card_file_piece_end(&file, 0);
    for (uint32_t off = 0; off < file.size; ) {
        uint32_t len = file.size - off;
        if (len > sizeof(got)) len = sizeof(got);
        if (len > piece_end - off) len = piece_end - off;
        card_read_t r = { .file = &file, .offset = off, .len = len, .dst = got,
                          .done = on_read_done, .ctx = &h };
        h = (heard_t){0};
        card_read_submit(&r, 7);
        check(card_read_state(&r) == CARD_WAITING && card_read_key(&r) == 7, "a read waits, with its key");
        poll_until_idle();
        UINT n = fatfs_read(IN_PIECES, off, want, len);
        all_same &= card_read_state(&r) == CARD_DONE && h.told == 1 && n == len &&
            memcmp(got, want, len) == 0;
        off += len;
        if (off == piece_end && off < file.size) {
            piece_end = card_file_piece_end(&file, off);
            pieces_crossed++;
        }
    }
    check(all_same, "every read told once, FatFs's bytes");
    check(pieces_crossed == file.num_extents - 1, "the pieces' ends are where the extents end");

    card_read_t across = { .file = &file, .offset = card_file_piece_end(&file, 0) - 512, .len = 1024,
                           .dst = got, .done = on_read_done, .ctx = &h };
    EXPECT_ASSERT(card_read_submit(&across, 7), "a read across pieces");
    card_read_t past = { .file = &file, .offset = 0, .len = file.size + 1, .dst = got,
                         .done = on_read_done, .ctx = &h };
    EXPECT_ASSERT(card_read_submit(&past, 7), "a read past the file's end");
    card_read_t inside = { .file = &file, .offset = 100, .len = 10, .dst = got,
                           .done = on_read_done, .ctx = &h };
    EXPECT_ASSERT(card_read_submit(&inside, 7), "a read starting inside a sector");
    finish();
}

static void test_read_canceled(void) {
    start("a read canceled on the card: never told, its memory untouched");
    card_file_t file;
    sector_t sector;
    heard_t h;
    card_find_t f = make_find(IN_PIECES, &file, &sector, &h);
    card_find_submit(&f, 0);
    poll_until_idle();
    static __attribute__((aligned(16))) uint8_t got[4096];
    memset(got, 0x5A, sizeof(got));
    card_read_t r = { .file = &file, .offset = 0, .len = 4096, .dst = got,
                      .done = on_read_done, .ctx = &h };
    h = (heard_t){0};
    card.held = true;
    card_read_submit(&r, 7);
    io_poll();
    check(card_read_state(&r) == CARD_UNDER_WAY, "on the card");
    card_read_cancel(&r);
    check(card_read_state(&r) == CARD_CANCELLED, "canceled at once");
    card.held = false;
    poll_until_idle();
    check(h.told == 0 && got[0] == 0x5A && got[4095] == 0x5A, "never told, its memory untouched");
    finish();
}

int main(int argc, char **argv) {
    if (argc != 2) {
        printf("usage: card-file-test-host IMAGES_DIR\n");
        return 2;
    }
    use_image(argv[1], "c8k-mbr-folders.img");
    card_file_mount();                  // the card's volume, at boot: in an MBR here
    test_find_life();
    test_find_missing();
    test_find_canceled();
    test_finds_and_keys();
    test_reads();
    test_read_canceled();
    printf(failures ? "CARD FILE TEST FAILED (%d)\n" : "CARD FILE TEST PASSED\n", failures);
    return failures ? 1 : 0;
}
