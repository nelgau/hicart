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

#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <malloc.h>
#include <libdragon.h>

#define MAX_SHOWN 12            // errors kept in full, from the first

typedef struct {
    const char *test;
    uint32_t addr;              // physical
    uint32_t expected;
    uint32_t got;
} error_t;

static uint32_t *block;         // the tested block, cached view
static uint32_t words;          // its length, in words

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

static void show(uint32_t ms) {
    console_clear();
    printf("RAM test (hicart)\n\n");
    printf("RDRAM %d KB\n", get_memory_size() / 1024);
    printf("tested %08lx-%08lx\n", PhysicalAddr(block), PhysicalAddr(block + words));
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

    // The largest block the heap will give, in 64 KB steps.
    uint32_t size = get_memory_size();
    while (size > 0 && (block = memalign(64, size)) == NULL) {
        size -= 64 * 1024;
    }
    words = size / 4;
    debugf("ram: RDRAM %d KB; testing %08lx-%08lx (%lu KB)\n", get_memory_size() / 1024,
        PhysicalAddr(block), PhysicalAddr(block + words), size / 1024);

    show(0);
    while (true) {
        uint32_t start = get_ticks_ms();
        uint32_t seed = 0x9e3779b9 * (passes + 1);
        test_address();
        test_cached(seed);
        test_fill(seed ^ 0x5a5a5a5a);
        passes++;
        uint32_t ms = get_ticks_ms() - start;
        debugf("ram: pass %lu, %lu errors (%lu ms)\n", passes, errors, ms);
        show(ms);
    }
}
