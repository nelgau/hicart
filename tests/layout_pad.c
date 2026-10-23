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

#include "core/player.h"
#include "core/vine.h"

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
// HI_PAD_TRACE=1 the build also wraps malloc, calloc, realloc, memalign and
// free (calloc too: the compiler turns a malloc and a memset of zero into
// one), records every call from boot on, and prints them after the play, in
// order, as "alloc: ADDR SIZE align A from CALLER" and "free: ADDR from
// CALLER".

#define MAX_HEAP_EVENTS 2048

typedef struct { void *p; uint32_t size, align; void *caller; } heap_event_t;   // size 0: a free
static heap_event_t heap_events[MAX_HEAP_EVENTS];
static int num_heap_events;

static void record(void *p, uint32_t size, uint32_t align, void *caller)
{
    if (num_heap_events < MAX_HEAP_EVENTS) {
        heap_events[num_heap_events++] = (heap_event_t){ p, size, align, caller };
    }
}

void *__real_malloc(size_t size);
void *__real_calloc(size_t n, size_t size);
void *__real_realloc(void *old, size_t size);
void *__real_memalign(size_t align, size_t size);
void __real_free(void *p);

void *__wrap_malloc(size_t size)
{
    void *p = __real_malloc(size);
    record(p, size, 8, __builtin_return_address(0));
    return p;
}

void *__wrap_calloc(size_t n, size_t size)
{
    void *p = __real_calloc(n, size);
    record(p, n * size, 8, __builtin_return_address(0));
    return p;
}

void *__wrap_realloc(void *old, size_t size)
{
    void *p = __real_realloc(old, size);
    if (old) {
        record(old, 0, 0, __builtin_return_address(0));
    }
    record(p, size, 8, __builtin_return_address(0));
    return p;
}

void *__wrap_memalign(size_t align, size_t size)
{
    void *p = __real_memalign(align, size);
    record(p, size, align, __builtin_return_address(0));
    return p;
}

void __wrap_free(void *p)
{
    if (p) {
        record(p, 0, 0, __builtin_return_address(0));
    }
    __real_free(p);
}

static void print_heap_events(void)
{
    for (int i = 0; i < num_heap_events; i++) {
        heap_event_t *e = &heap_events[i];
        if (e->size) {
            debugf("alloc: %p %lu align %lu from %p\n", e->p, e->size, e->align, e->caller);
        } else {
            debugf("free: %p from %p\n", e->p, e->caller);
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

void __real_player_play(const char *const *clips, int count, int start, int fade_in_ms,
    player_callback_t callback, void *ctx);

void __wrap_player_play(const char *const *clips, int count, int start, int fade_in_ms,
    player_callback_t callback, void *ctx)
{
    emux_prof_reset();
    emux_prof_start(PLAY_SLOT);
    emux_prof_start(PREROLL_SLOT);
    prerolling = true;
    __real_player_play(clips, count, start, fade_in_ms, callback, ctx);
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
