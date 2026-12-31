// The RAM test: does the console's RDRAM give back what was written to it?
//
// Written for the crash in the -09 console (NOTES, "2026-12-30, late night:
// what the crash isn't"): our player fails there in ways the program can't
// produce, and the -09 has one RDRAM chip where the -03, which never fails,
// has two. This ROM uses the same libdragon (and so the same boot code,
// which sets the RDRAM up) as the player, and touches nothing on the cart
// after boot: no ROM reads, no SD, no audio. So a failure here is the RAM,
// its setup, or the RCP's path to it, and not our cart.
//
// The block is the largest the heap will give (everything but the program,
// the screen and the stack). Its two ends are the RCP's, one end a pass,
// so that both of the -09's dies are under the RCP in turn (its one
// package holds two 2 MiB dies, 0-2 MiB and 2-4 MiB); the middle is the
// CPU's. Each pass:
//
// The RCP (NOTES, "what ran in the -09, and what didn't"): the CPU fills
// source images with random pixels, uncached, and the RDP, driven by the
// RSP's command queue, copies each one into its own destination image
// (reading RDRAM through TMEM, writing it back) and fills one more with a
// flat color, over and over, while the CPU runs its own tests. Then every
// destination, every source and the fill are checked:
//   rdp copy   a destination pixel not its source's
//   rdp src    a source pixel changed while the RCP worked
//   rdp fill   a fill pixel not the color
// A hang shows as libdragon's RSP crash report, from rspq_wait.
//
// The CPU, on the middle:
//   address   each word holds its own address, then its complement, written
//             and read uncached. If two addresses land in the same cells
//             (an address line wrong), the later write shows up at the
//             earlier address, and the value read *is* the other address.
//   cached    random words written through the cache, written back, read
//             uncached: the cache's line writes.
//   fill      random words written uncached, read through the cache: the
//             cache's line fills, as when code is fetched or a stack read.
//
// What the boot code left in the RI and the RDRAM chips is shown first,
// and RI_CONFIG=0x.. at build time sets the RI's own drive current before
// anything else (0x40: the automatic mode, which libdragon's boot code
// avoids; below it, manual, 0x20 being libdragon's choice). Every pass and
// every error goes to the screen and to the log (make log), with the
// errors counted by their place in a 16-byte block, by bit, by direction
// and by die.

#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <malloc.h>
#include <libdragon.h>

#define MAX_SHOWN 10            // errors kept in full, from the first

#define IMG_W 320               // the RCP's images: RGBA16, 160 KB each
#define IMG_H 256
#define IMG_BYTES (IMG_W * IMG_H * 2)
#define PAIRS 3                 // source and destination images
#define RCP_BYTES ((2 * PAIRS + 1) * IMG_BYTES)
#define REPEATS 8               // copies of each image, a pass

// The RI and the RDRAM chips' registers (n64brew, "RDRAM Interface" and
// "RDRAM"; libdragon's boot/rdram.c and minidragon.h).
#define RI_MODE         ((volatile uint32_t *)0xA4700000)
#define RI_CONFIG_REG   ((volatile uint32_t *)0xA4700004)
#define RI_CURRENT_LOAD ((volatile uint32_t *)0xA4700008)
#define RI_SELECT       ((volatile uint32_t *)0xA470000C)
#define RI_REFRESH      ((volatile uint32_t *)0xA4700010)
#define RI_LATENCY      ((volatile uint32_t *)0xA4700014)
#define MI_MODE_REG     ((volatile uint32_t *)0xA4300000)
#define MI_SET_UPPER    0x2000
#define MI_CLEAR_UPPER  0x1000
#define RDRAM_REGS      ((volatile uint32_t *)0xA3F00000)
enum { REG_DEVICE_TYPE = 0, REG_DELAY = 2, REG_MODE = 3, REG_RAS = 6, REG_MANUFACTURER = 9 };

typedef struct {
    const char *test;
    uint32_t addr;              // physical
    uint32_t expected;
    uint32_t got;
} error_t;

static uint32_t *block;         // the CPU's part, cached view
static uint32_t words;          // its length, in words
static uint8_t *rcp_end[2];     // the RCP's two ends, uncached
static uint16_t *src[PAIRS], *dst[PAIRS], *fill;   // this pass's images
static surface_t src_surf[PAIRS], dst_surf[PAIRS], fill_surf;

static uint32_t passes;
static uint32_t errors;
static uint32_t bits_flipped;   // OR of expected ^ got, every error
static uint32_t at_offset[16];  // flipped bits by their byte's place in a 16-byte block
static uint32_t at_bit[32];     // flipped bits, by bit
static uint32_t ups, downs;     // flipped bits: 0 read as 1, 1 read as 0
static uint32_t at_die[2];      // errors below 2 MiB, and above
static error_t shown[MAX_SHOWN];
static char settings[6][48];    // what the boot code left, as shown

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
    uint32_t diff = expected ^ got;
    if (errors < MAX_SHOWN) {
        shown[errors] = (error_t){ test, addr, expected, got };
    }
    if (errors < 256) {
        debugf("ram: %s error at %08lx: wrote %08lx, read %08lx (diff %08lx)\n",
            test, addr, expected, got, diff);
    }
    errors++;
    bits_flipped |= diff;
    at_die[addr >= 0x200000]++;
    for (int b = 0; b < 32; b++) {
        if (diff & (1u << b)) {
            at_bit[b]++;
            // Bit b of the word is in its byte 3 - b/8 (big-endian).
            at_offset[(addr & 0xc) + 3 - b / 8]++;
            if (got & (1u << b)) ups++; else downs++;
        }
    }
}

// --- What the boot code left ------------------------------------------------

static uint32_t rdram_reg(int chip, int reg) {
    disable_interrupts();
    if (reg & 1) *MI_MODE_REG = MI_SET_UPPER;
    uint32_t value = RDRAM_REGS[(chip << 8) + reg];
    if (reg & 1) *MI_MODE_REG = MI_CLEAR_UPPER;
    enable_interrupts();
    return __builtin_bswap32(value);   // the chips' registers are little-endian
}

// The chip's current, as rdram.c's rdram_reg_r_mode reads it (0-63), and
// whether it's in the automatic mode.
static int rdram_current(uint32_t mode, bool *automatic) {
    *automatic = (mode >> 7) & 1;
    return ((mode >> 30) & 1) | ((mode >> 21) & 2) | ((mode >> 12) & 4) |
           ((mode >> 28) & 8) | ((mode >> 19) & 16) | ((mode >> 10) & 32);
}

static void read_settings(void) {
    snprintf(settings[0], sizeof settings[0], "RI config %08lx (read back)", *RI_CONFIG_REG);
    snprintf(settings[1], sizeof settings[1], "RI mode %08lx select %08lx", *RI_MODE, *RI_SELECT);
    snprintf(settings[2], sizeof settings[2], "RI refresh %08lx latency %08lx", *RI_REFRESH, *RI_LATENCY);
    // Chips are mapped at even IDs, one per 2 MiB (rdram.c).
    for (int c = 0; c < 2; c++) {
        int chip = c * 2;
        bool automatic;
        uint32_t mode = rdram_reg(chip, REG_MODE);
        int cc = rdram_current(mode, &automatic);
        uint32_t manu = rdram_reg(chip, REG_MANUFACTURER);
        snprintf(settings[3 + c], sizeof settings[3 + c], "chip %d: manu %04lx current %d%s",
            chip, manu >> 16, cc, automatic ? " auto" : "");
        debugf("ram: chip %d: mode %08lx manufacturer %08lx delay %08lx ras %08lx type %08lx\n",
            chip, mode, manu, rdram_reg(chip, REG_DELAY), rdram_reg(chip, REG_RAS),
            rdram_reg(chip, REG_DEVICE_TYPE));
    }
#ifdef RI_CONFIG
    snprintf(settings[5], sizeof settings[5], "RI config set to %02x at start", RI_CONFIG);
#else
    snprintf(settings[5], sizeof settings[5], "RI config as the boot code left it");
#endif
    for (int i = 0; i < 6; i++) debugf("ram: %s\n", settings[i]);
}

// --- The CPU's tests ---------------------------------------------------------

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

// --- The RCP's test ----------------------------------------------------------

static void rcp_place(int end) {
    uint8_t *at = rcp_end[end];
    for (int p = 0; p < PAIRS; p++) {
        src[p] = (uint16_t *)at; at += IMG_BYTES;
        dst[p] = (uint16_t *)at; at += IMG_BYTES;
        src_surf[p] = surface_make_linear(src[p], FMT_RGBA16, IMG_W, IMG_H);
        dst_surf[p] = surface_make_linear(dst[p], FMT_RGBA16, IMG_W, IMG_H);
    }
    fill = (uint16_t *)at;
    fill_surf = surface_make_linear(fill, FMT_RGBA16, IMG_W, IMG_H);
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

// --- The screen --------------------------------------------------------------

static void show(uint32_t ms) {
    console_clear();
    printf("RAM test (hicart)   RDRAM %d KB\n", get_memory_size() / 1024);
    for (int i = 0; i < 6; i++) printf("%s\n", settings[i]);
    printf("RCP's %06lx-%06lx, %06lx-%06lx\n",
        PhysicalAddr(rcp_end[0]), PhysicalAddr(rcp_end[0] + RCP_BYTES),
        PhysicalAddr(rcp_end[1]), PhysicalAddr(rcp_end[1] + RCP_BYTES));
    printf("CPU's %06lx-%06lx\n", PhysicalAddr(block), PhysicalAddr(block + words));
    printf("pass %lu (%lu ms each), errors %lu\n", passes, ms, errors);
    if (errors) {
        printf("bits %08lx; 0->1 %lu, 1->0 %lu\n", bits_flipped, ups, downs);
        printf("die 0 %lu, die 1 %lu\n", at_die[0], at_die[1]);
        printf("byte of 16:");
        for (int i = 0; i < 16; i++) if (at_offset[i]) printf(" %d:%lu", i, at_offset[i]);
        printf("\nbit:");
        for (int b = 31; b >= 0; b--) if (at_bit[b]) printf(" %d:%lu", b, at_bit[b]);
        printf("\n");
        for (int i = 0; i < MAX_SHOWN && i < (int)errors; i++) {
            error_t *e = &shown[i];
            printf("%-8s %08lx %08lx %08lx\n", e->test, e->addr, e->expected, e->got);
        }
    } else {
        printf("no errors\n");
    }
    console_render();
}

int main(void) {
#ifdef RI_CONFIG
    // The RI's own drive current, before anything else uses the RDRAM
    // much, as the IPL3s do it at boot: the value, a wait (Nintendo's
    // counts 8000 loops, a few hundred microseconds; this waits longer),
    // then the load.
    disable_interrupts();
    *RI_CONFIG_REG = RI_CONFIG;
    wait_ticks(TICKS_FROM_US(1000));
    *RI_CURRENT_LOAD = 0;
    wait_ticks(TICKS_FROM_US(100));
    enable_interrupts();
#endif
    debug_init_isviewer();
    debug_init_usblog();
    console_init();
    console_set_render_mode(RENDER_MANUAL);
    rdpq_init();
    read_settings();

    // The largest block the heap will give, in 64 KB steps.
    uint32_t size = get_memory_size();
    uint32_t *whole = NULL;
    while (size > 0 && (whole = memalign(64, size)) == NULL) {
        size -= 64 * 1024;
    }
    // Its two ends the RCP's (uncached; never in the cache), the middle the CPU's.
    data_cache_hit_writeback_invalidate(whole, size);
    rcp_end[0] = UncachedAddr(whole);
    rcp_end[1] = (uint8_t *)UncachedAddr(whole) + size - RCP_BYTES;
    block = whole + RCP_BYTES / 4;
    words = (size - 2 * RCP_BYTES) / 4;

    debugf("ram: RDRAM %d KB; the RCP's %08lx and %08lx (%d KB each), the CPU's %08lx-%08lx\n",
        get_memory_size() / 1024, PhysicalAddr(rcp_end[0]), PhysicalAddr(rcp_end[1]),
        RCP_BYTES / 1024, PhysicalAddr(block), PhysicalAddr(block + words));

    show(0);
    while (true) {
        uint32_t start = get_ticks_ms();
        uint32_t seed = 0x9e3779b9 * (passes + 1);
        color_t color = color_from_packed16(seed >> 16);
        rcp_place(passes & 1);                  // one end, then the other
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
