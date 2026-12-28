// Layout padding, for measuring how code and data placement move timing
// (scripts/layout-sweep.sh, NOTES 2026-10-19 "the layout hunt"). Linked
// first into the playback and rewind tests only when a HI_PAD_* option is
// set, so ordinary builds don't contain it.
//
// Four paddings, each a run of zero bytes nothing ever reads or runs:
//   HI_PAD_TEXT      at the start of the program's own code: our code,
//                    libdragon's code, rodata and data move
//   HI_PAD_TEXT_END  at the end of all code: code stays put; rodata and
//                    data move
//   HI_PAD_DATA      at the start of our data (after the .data sections of
//                    libc and libdragon): our data moves
//   HI_PAD_BSS       at the start of .bss (after the small data): bss and
//                    the heap move, everything before them stays put
// Under the first three, what comes after the data keeps its cache slots:
// the fork's linker script starts the small data at a fixed point in the
// cache's 8 KB period (n64.ld), and bss and the heap follow it. (Before
// that line, they moved bss and the heap too.) The linker keeps the first,
// third and fourth because the build names their symbols as roots (-u); the
// second is in a keep.text section.
//
// "The heap moves" needs a footnote: the heap starts where bss ends, so a
// block allocated early moves with the padding, but a block aligned to more
// than the padding's step (the 64-byte aligned framebuffers, early on) only
// moves when the padding crosses that alignment, and the blocks after it
// with it. So a padding of 32 moves bss against most of the heap, and 64
// doesn't.
//
// A padded build also wraps player_play (the link's --wrap) to count, with
// ares's emulator extensions (emux.h, ares in homebrew mode: ARES_HOMEBREW=1
// for scripts/ares-test.sh), the CPU cycles, the cache hits and misses and
// the data cache's writebacks over the whole play, and print them as one
// "emux:" line. With an ares that has scripts/ares-dcache-trace.patch, the
// same profiler slot bounds its trace of which cache lines evict which.
// Two more windows, each its own line: "emux open:", around vine_open (the
// streams' opens, through FatFs; the codecs open later, once warm), and
// "emux pre-roll:", from the play's start to the first "ready" mark
// (frame_log_ready, what "pre-roll: ready ... ms after open" measures).
// Both wrap functions called from player.c.

#include <libdragon.h>
#include <emux.h>
#include <backtrace.h>
#include <string.h>

#include "vines/player.h"
#include "vines/vine.h"
#include "core/newlib_pool.h"

#ifndef HI_PAD_TEXT
#define HI_PAD_TEXT 0
#endif
#ifndef HI_PAD_TEXT_END
#define HI_PAD_TEXT_END 0
#endif
#ifndef HI_PAD_DATA
#define HI_PAD_DATA 0
#endif
#ifndef HI_PAD_BSS
#define HI_PAD_BSS 0
#endif

#define STR_(x) #x
#define STR(x) STR_(x)

__asm__(
    ".pushsection .text.hi_pad_text, \"ax\", @progbits\n"
    ".globl hi_pad_text\n"
    "hi_pad_text: .rept " STR(HI_PAD_TEXT) "\n.byte 0\n.endr\n"
    ".popsection\n"
    ".pushsection keep.text.hi_pad_text_end, \"ax\", @progbits\n"
    ".globl hi_pad_text_end\n"
    "hi_pad_text_end: .rept " STR(HI_PAD_TEXT_END) "\n.byte 0\n.endr\n"
    ".popsection\n"
    ".pushsection .data.hi_pad_data, \"aw\", @progbits\n"
    ".globl hi_pad_data\n"
    "hi_pad_data: .rept " STR(HI_PAD_DATA) "\n.byte 0\n.endr\n"
    ".popsection\n"
    ".pushsection .bss.hi_pad_bss, \"aw\", @nobits\n"
    ".globl hi_pad_bss\n"
    "hi_pad_bss: .skip " STR(HI_PAD_BSS) "\n"
    ".popsection\n"
);

#if HI_PAD_TRACE
// The heap, for naming what's where (scripts/dcache-conflicts.py): with
// HI_PAD_TRACE=1 the build records every block the heap hands out and
// takes back, from boot on (core/newlib_pool.h: newlib_pool_heap_asked,
// newlib_pool_heap_given_back), and prints them after the play, in order, as "alloc:
// ADDR SIZE align A from CALLER" and "free: ADDR from CALLER". CALLER is
// the first function on the stack that isn't the allocator's own (the
// newlib pool's wrappers, and newlib's malloc and the rest).

#define MAX_HEAP_EVENTS 2048
#define HEAP_CALLERS    6

typedef struct { void *p; uint32_t size, align; void *callers[HEAP_CALLERS]; int callers_count; } heap_event_t;   // size 0: a free
static heap_event_t heap_events[MAX_HEAP_EVENTS];
static int num_heap_events;

static void record(void *p, uint32_t size, uint32_t align)
{
    if (num_heap_events < MAX_HEAP_EVENTS) {
        heap_event_t *e = &heap_events[num_heap_events++];
        *e = (heap_event_t){ .p = p, .size = size, .align = align ? align : 8 };
        e->callers_count = backtrace(e->callers, HEAP_CALLERS);
    }
}

void newlib_pool_heap_asked(void *p, size_t size, size_t align)
{
    record(p, size, align);
}

void newlib_pool_heap_given_back(void *p)
{
    record(p, 0, 0);
}

// The first caller that isn't the allocator's own.
static void first_caller(void *arg, backtrace_frame_t *frame)
{
    static const char *const own[] = { "record", "newlib_pool_heap_asked", "newlib_pool_heap_given_back",
        "malloc", "calloc", "realloc", "memalign", "free" };
    uint32_t *caller = arg;
    if (*caller != 0 || strncmp(frame->func, "__wrap_", 7) == 0) {
        return;
    }
    for (size_t i = 0; i < sizeof(own) / sizeof(own[0]); i++) {
        if (strcmp(frame->func, own[i]) == 0) {
            return;
        }
    }
    *caller = frame->addr;
}

static void print_heap_events(void)
{
    for (int i = 0; i < num_heap_events; i++) {
        heap_event_t *e = &heap_events[i];
        uint32_t caller = 0;
        backtrace_symbols_cb(e->callers, e->callers_count, 0, first_caller, &caller);
        if (e->size) {
            debugf("alloc: %p %lu align %lu from %p\n", e->p, e->size, e->align, (void *)caller);
        } else {
            debugf("free: %p from %p\n", e->p, (void *)caller);
        }
    }
    if (num_heap_events == MAX_HEAP_EVENTS) {
        debugf("alloc: the trace is full; later calls aren't in it\n");
    }
}
#endif

// The profiler slot for the whole play: the first one libdragon leaves to
// applications (its audio and video code use the ones below, profile.h).
// ares's trace (scripts/ares-dcache-trace.patch) follows PROFILE_SLOT_USER:
// the play, or with HI_PAD_TRACE_PREROLL=1 the first pre-roll instead.
#if HI_PAD_TRACE_PREROLL
#define PLAY_SLOT       (PROFILE_SLOT_USER + 2)
#define PREROLL_SLOT    PROFILE_SLOT_USER
#else
#define PLAY_SLOT       PROFILE_SLOT_USER
#define PREROLL_SLOT    (PROFILE_SLOT_USER + 2)
#endif
#define OPEN_SLOT       (PROFILE_SLOT_USER + 1)

static bool prerolling;         // the first pre-roll's window is open

static void print_slot(const char *what, int slot)
{
    debugf("%s cycles %llu icache hits %llu misses %llu dcache hits %llu misses %llu writebacks %llu\n",
        what, emux_prof_read(slot, EMUX_PROF_CYCLES),
        emux_prof_read(slot, EMUX_PROF_ICACHE_HITS), emux_prof_read(slot, EMUX_PROF_ICACHE_MISSES),
        emux_prof_read(slot, EMUX_PROF_DCACHE_HITS), emux_prof_read(slot, EMUX_PROF_DCACHE_MISSES),
        emux_prof_read(slot, EMUX_PROF_DCACHE_WBS));
}

void __real_player_play(const player_parms_t *parms);

void __wrap_player_play(const player_parms_t *parms)
{
    emux_prof_reset();
    emux_prof_start(PLAY_SLOT);
    emux_prof_start(PREROLL_SLOT);
    prerolling = true;
    __real_player_play(parms);
    emux_prof_stop(PLAY_SLOT);

    print_slot("emux:", PLAY_SLOT);
    print_slot("emux open:", OPEN_SLOT);
    print_slot("emux pre-roll:", PREROLL_SLOT);
#if HI_PAD_TRACE
    print_heap_events();
#endif
}

void __real_vine_open(vine_t *v, vine_deck_t *deck, const char *clip);

void __wrap_vine_open(vine_t *v, vine_deck_t *deck, const char *clip)
{
    emux_prof_start(OPEN_SLOT);
    __real_vine_open(v, deck, clip);
    emux_prof_stop(OPEN_SLOT);
}

void __real_frame_log_ready(void);

void __wrap_frame_log_ready(void)
{
    __real_frame_log_ready();
    if (prerolling) {
        emux_prof_stop(PREROLL_SLOT);
        prerolling = false;
    }
}
