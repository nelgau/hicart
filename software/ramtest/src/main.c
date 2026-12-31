// The RAM test: does the console's RDRAM give back what was written to it?
//
// Written for the crash in the -09 console (NOTES, "2026-12-30, late night:
// what the crash isn't"): our player fails there in ways the program can't
// produce, and the -09 has one RDRAM chip where the -03, which never fails,
// has two. This ROM uses the same libdragon (and so the same boot code,
// which sets the RDRAM up) as the player, and touches nothing on the cart
// after boot: no ROM reads, no SD, no audio, no RSP. So a failure here is
// the RAM, or its setup, and not our cart.
//
// It takes the largest block the heap will give (everything but the
// program, the screen and the stack) and runs, over and over:
//   address   each word holds its own address, then its complement, written
//             and read uncached. If two addresses land in the same cells
//             (an address line wrong), the later write shows up at the
//             earlier address, and the value read *is* the other address.
//   cached    random words written through the cache, written back, read
//             uncached: the cache's line writes.
//   fill      random words written uncached, read through the cache: the
//             cache's line fills, as when code is fetched or a stack read.
// Every pass and every error goes to the screen and to the log (make log).
//
// The RCP's part (NOTES, "what ran in the -09, and what didn't"): the
// first RCP_BYTES of the block are the RCP's, never touched through the
// cache. Each pass, the CPU fills source images there with random pixels,
// and the RDP, driven by the RSP's command queue, copies each one into
// its own destination image (reading RDRAM through TMEM, writing it back)
// and fills one more with a flat color, over and over, while the CPU runs
// its own tests on the rest of the block. Then every destination, every
// source and the fill are checked:
//   rdp copy   a destination pixel not its source's
//   rdp src    a source pixel changed while the RCP worked
//   rdp fill   a fill pixel not the color
// A hang shows as libdragon's RSP crash report, from rspq_wait.

#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <malloc.h>
#include <libdragon.h>

#define MAX_SHOWN 12            // errors kept in full, from the first

#define IMG_W 320               // the RCP's images: RGBA16, 160 KB each
#define IMG_H 256
#define IMG_BYTES (IMG_W * IMG_H * 2)
#define PAIRS 3                 // source and destination images
#define RCP_BYTES ((2 * PAIRS + 1) * IMG_BYTES)
#define REPEATS 8               // copies of each image, a pass

typedef struct {
    const char *test;
    uint32_t addr;              // physical
    uint32_t expected;
    uint32_t got;
} error_t;

static uint32_t *whole;         // the whole block
static uint32_t whole_words;
static uint32_t *block;         // the CPU's part of it, cached view
static uint32_t words;          // its length, in words
static uint16_t *src[PAIRS], *dst[PAIRS], *fill;   // the RCP's, uncached
static surface_t src_surf[PAIRS], dst_surf[PAIRS], fill_surf;

static uint32_t passes;
static uint32_t errors;
static uint32_t bits_flipped;   // OR of expected ^ got, every error
static uint32_t addr_or;        // OR of the error addresses
static uint32_t addr_and = 0xffffffff;
static error_t shown[MAX_SHOWN];

static uint32_t rng;

static inline uint32_t next_random(void) {
    uint32_t x = rng;
    x ^= x << 13;
    x ^= x >> 17;
    x ^= x << 5;
    return rng = x;
}

static void error(const char *test, volatile uint32_t *at, uint32_t expected, uint32_t got) {
    uint32_t addr = PhysicalAddr(at);
    if (errors < MAX_SHOWN) {
        shown[errors] = (error_t){ test, addr, expected, got };
    }
    if (errors < 64) {
        debugf("ram: %s error at %08lx: wrote %08lx, read %08lx (diff %08lx)\n",
            test, addr, expected, got, expected ^ got);
    }
    errors++;
    bits_flipped |= expected ^ got;
    addr_or |= addr;
    addr_and &= addr;
}

static void test_address(void) {
    volatile uint32_t *u = UncachedAddr(block);
    for (uint32_t i = 0; i < words; i++) {
        u[i] = PhysicalAddr(&u[i]);
    }
    for (uint32_t i = 0; i < words; i++) {
        uint32_t want = PhysicalAddr(&u[i]);
        uint32_t got = u[i];
        if (got != want) error("address", &u[i], want, got);
    }
    for (uint32_t i = 0; i < words; i++) {
        u[i] = ~PhysicalAddr(&u[i]);
    }
    for (uint32_t i = 0; i < words; i++) {
        uint32_t want = ~PhysicalAddr(&u[i]);
        uint32_t got = u[i];
        if (got != want) error("address~", &u[i], want, got);
    }
}

static void test_cached(uint32_t seed) {
    rng = seed;
    for (uint32_t i = 0; i < words; i++) {
        block[i] = next_random();
    }
    data_cache_hit_writeback_invalidate(block, words * 4);
    volatile uint32_t *u = UncachedAddr(block);
    rng = seed;
    for (uint32_t i = 0; i < words; i++) {
        uint32_t want = next_random();
        uint32_t got = u[i];
        if (got != want) error("cached", &u[i], want, got);
    }
}

static void test_fill(uint32_t seed) {
    volatile uint32_t *u = UncachedAddr(block);
    rng = seed;
    for (uint32_t i = 0; i < words; i++) {
        u[i] = next_random();
    }
    data_cache_hit_invalidate(block, words * 4);
    rng = seed;
    for (uint32_t i = 0; i < words; i++) {
        uint32_t want = next_random();
        uint32_t got = block[i];
        if (got != want) error("fill", &block[i], want, got);
    }
}

// Each image's pixels, from its seed: the source as written, and what its
// destination should become.
static void rcp_start(uint32_t seed, color_t color) {
    for (int p = 0; p < PAIRS; p++) {
        volatile uint32_t *s32 = (volatile uint32_t *)src[p];
        rng = seed + p;
        for (int i = 0; i < IMG_BYTES / 4; i++) s32[i] = next_random();
    }
    for (int r = 0; r < REPEATS; r++) {
        for (int p = 0; p < PAIRS; p++) {
            rdpq_attach(&dst_surf[p], NULL);
            rdpq_set_mode_copy(false);
            rdpq_tex_blit(&src_surf[p], 0, 0, NULL);
            rdpq_detach();
        }
        rdpq_attach(&fill_surf, NULL);
        rdpq_set_mode_fill(color);
        rdpq_fill_rectangle(0, 0, IMG_W, IMG_H);
        rdpq_detach();
    }
}

static void rcp_check(uint32_t seed, color_t color) {
    rspq_wait();
    for (int p = 0; p < PAIRS; p++) {
        volatile uint32_t *s32 = (volatile uint32_t *)src[p];
        volatile uint32_t *d32 = (volatile uint32_t *)dst[p];
        rng = seed + p;
        for (int i = 0; i < IMG_BYTES / 4; i++) {
            uint32_t want = next_random();
            uint32_t got = d32[i];
            if (got != want) error("rdp copy", &d32[i], want, got);
            got = s32[i];
            if (got != want) error("rdp src", &s32[i], want, got);
        }
    }
    uint16_t c = color_to_packed16(color);
    uint32_t want = ((uint32_t)c << 16) | c;
    volatile uint32_t *f32 = (volatile uint32_t *)fill;
    for (int i = 0; i < IMG_BYTES / 4; i++) {
        uint32_t got = f32[i];
        if (got != want) error("rdp fill", &f32[i], want, got);
    }
}

static void show(uint32_t ms) {
    console_clear();
    printf("RAM test (hicart)\n\n");
    printf("RDRAM %d KB\n", get_memory_size() / 1024);
    printf("RCP's  %08lx-%08lx\n", PhysicalAddr(whole), PhysicalAddr(block));
    printf("CPU's  %08lx-%08lx\n", PhysicalAddr(block), PhysicalAddr(block + words));
    printf("pass %lu (%lu ms each)\n", passes, ms);
    printf("errors %lu\n", errors);
    if (errors) {
        printf("bits %08lx\n", bits_flipped);
        printf("addr or %08lx and %08lx\n\n", addr_or, addr_and);
        for (int i = 0; i < MAX_SHOWN && i < (int)errors; i++) {
            error_t *e = &shown[i];
            printf("%-8s %08lx %08lx %08lx\n", e->test, e->addr, e->expected, e->got);
        }
    } else {
        printf("\nno errors\n");
    }
    console_render();
}

int main(void) {
    debug_init_isviewer();
    debug_init_usblog();
    console_init();
    console_set_render_mode(RENDER_MANUAL);
    rdpq_init();

    // The largest block the heap will give, in 64 KB steps.
    uint32_t size = get_memory_size();
    while (size > 0 && (whole = memalign(64, size)) == NULL) {
        size -= 64 * 1024;
    }
    whole_words = size / 4;

    // The RCP's images first, uncached; the CPU's part after them.
    uint8_t *at = UncachedAddr(whole);
    for (int p = 0; p < PAIRS; p++) {
        src[p] = (uint16_t *)at; at += IMG_BYTES;
        dst[p] = (uint16_t *)at; at += IMG_BYTES;
        src_surf[p] = surface_make_linear(src[p], FMT_RGBA16, IMG_W, IMG_H);
        dst_surf[p] = surface_make_linear(dst[p], FMT_RGBA16, IMG_W, IMG_H);
    }
    fill = (uint16_t *)at;
    fill_surf = surface_make_linear(fill, FMT_RGBA16, IMG_W, IMG_H);
    data_cache_hit_writeback_invalidate(whole, RCP_BYTES);
    block = whole + RCP_BYTES / 4;
    words = whole_words - RCP_BYTES / 4;

    debugf("ram: RDRAM %d KB; the RCP's %08lx-%08lx, the CPU's %08lx-%08lx\n",
        get_memory_size() / 1024, PhysicalAddr(whole), PhysicalAddr(block),
        PhysicalAddr(block), PhysicalAddr(block + words));

    show(0);
    while (true) {
        uint32_t start = get_ticks_ms();
        uint32_t seed = 0x9e3779b9 * (passes + 1);
        color_t color = color_from_packed16(seed >> 16);
        rcp_start(seed ^ 0x3c3c3c3c, color);    // the RCP works while...
        test_address();                         // ...the CPU tests its part
        test_cached(seed);
        test_fill(seed ^ 0x5a5a5a5a);
        rcp_check(seed ^ 0x3c3c3c3c, color);
        passes++;
        uint32_t ms = get_ticks_ms() - start;
        debugf("ram: pass %lu, %lu errors (%lu ms)\n", passes, errors, ms);
        show(ms);
    }
}
