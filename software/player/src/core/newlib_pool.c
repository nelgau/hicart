#include <stdbool.h>
#include <stdint.h>
#include <string.h>
#include <libdragon.h>

#include "core/newlib_pool.h"

// newlib's own memory (NOTES, 2026-12-27, "newlib's own memory").
//
// newlib, the C library, allocates for itself: printf keeps working
// numbers for formatting floats, stdio a table of open files and their
// buffers, tzset the time zone. It makes them the first time it needs
// them, wherever the heap has room, and keeps them for good. Made inside a
// screen, a block like that cuts the heap where the next screen needs it
// whole (VINES, rule 5). So newlib gets memory of its own, a fixed pool
// here, and never touches the heap.
//
// Every allocation reaches newlib's allocator through the functions
// underneath (_malloc_r, _calloc_r, _realloc_r, _memalign_r, _free_r).
// The public ones (malloc, calloc, realloc, memalign) are one-line
// wrappers around them, each in a file of its own, and newlib's own code
// calls the ones underneath directly. The linker puts this file's
// functions in front of both (--wrap, Makefile.libdragon), and:
//
//   1. Allocating goes by the road. A call through a front door (malloc,
//      calloc, realloc, memalign: ours, libdragon's) raises a flag on its
//      way down, and gets heap memory. A call that arrives underneath with
//      the flag down came from newlib's own code, and gets pool memory.
//      (newlib functions that allocate for whoever called them, like
//      strdup or asprintf, would be front doors too; none is linked.)
//   2. Freeing goes by the address: a block inside the pool goes back to
//      the pool, any other to the heap, whichever free was called.
//      (newlib's setvbuf allocates through malloc and frees underneath;
//      its tzset the other way round.)
//   3. One thing allocates at a time. The player runs no threads; an
//      allocation inside an interrupt would find the flag as the code it
//      interrupted left it, so it asserts.
//
// What newlib keeps only grows to the most it has needed at once (the
// biggest float printed, the most files open at once), so the pool fills
// to a high-water mark and stops there (newlib_pool_most_used; the front
// door test prints it). If newlib ever wants more than the pool holds, it
// stops with an assertion: make NEWLIB_POOL_SIZE bigger.

// Measured (2026-12-27, in ares): 1,488 bytes after boot (stdio's table
// of files and a buffer); 2,624 after printing 20,000 random floats in the
// player's formats and the largest and smallest doubles; still 2,624 after
// the front door test's logo and five trips. About three times that:
#define NEWLIB_POOL_SIZE        8192

// --- The pool ----------------------------------------------------------------
//
// A row of blocks, each a header and then its bytes, end to end from the
// pool's start to its end. Taking finds the first free block big enough
// and splits off what's left over; giving back marks it free and merges
// free neighbors. Every block is a multiple of 16 bytes, so every block's
// bytes start 16-byte aligned, which is all newlib asks for.

#define ALIGN   16

typedef struct {
    uint32_t size;      // the whole block, header included
    uint32_t free;
    uint32_t unused[2]; // to 16 bytes, so the bytes after it are aligned
} block_t;

static uint8_t pool[NEWLIB_POOL_SIZE] __attribute__((aligned(ALIGN)));
static int used;        // bytes in blocks taken, headers included
static int most_used;

static block_t *first_block(void) {
    block_t *b = (block_t *)pool;
    if (b->size == 0) {             // the first use: one free block, all of it
        b->size = NEWLIB_POOL_SIZE;
        b->free = 1;
    }
    return b;
}

static block_t *next_block(block_t *b) {
    uint8_t *next = (uint8_t *)b + b->size;
    return next < pool + NEWLIB_POOL_SIZE ? (block_t *)next : NULL;
}

static bool in_pool(void *p) {
    return (uint8_t *)p >= pool && (uint8_t *)p < pool + NEWLIB_POOL_SIZE;
}

static void *pool_take(size_t size) {
    uint32_t need = sizeof(block_t) + ((size + ALIGN - 1) & ~(ALIGN - 1));
    for (block_t *b = first_block(); b != NULL; b = next_block(b)) {
        if (!b->free || b->size < need) {
            continue;
        }
        if (b->size - need >= 2 * sizeof(block_t)) {    // room left for a block of its own
            block_t *rest = (block_t *)((uint8_t *)b + need);
            rest->size = b->size - need;
            rest->free = 1;
            b->size = need;
        }
        b->free = 0;
        used += b->size;
        if (used > most_used) {
            most_used = used;
        }
        return b + 1;
    }
    assertf(0, "newlib's pool is full: asked for %u bytes, %d of %d in use (make NEWLIB_POOL_SIZE bigger, "
        "src/core/newlib_pool.c)", (unsigned)size, used, NEWLIB_POOL_SIZE);
    return NULL;
}

static void pool_give_back(void *p) {
    block_t *b = (block_t *)p - 1;
    assertf(!b->free, "newlib's pool: %p given back twice", p);
    b->free = 1;
    used -= b->size;
    // Merge every run of free blocks into one (the pool is small).
    for (block_t *a = first_block(); a != NULL; a = next_block(a)) {
        block_t *n;
        while (a->free && (n = next_block(a)) != NULL && n->free) {
            a->size += n->size;
        }
    }
}

static void *pool_resize(void *p, size_t size) {
    block_t *b = (block_t *)p - 1;
    if (b->size - sizeof(block_t) >= size) {
        return p;
    }
    void *q = pool_take(size);
    memcpy(q, p, b->size - sizeof(block_t));
    pool_give_back(p);
    return q;
}

int newlib_pool_most_used(void) {
    return most_used;
}

int newlib_pool_size(void) {
    return NEWLIB_POOL_SIZE;
}

// No one's watching the heap, unless a test defines its own.
__attribute__((weak)) void newlib_pool_heap_asked(void *p, size_t size, size_t align) {}
__attribute__((weak)) void newlib_pool_heap_given_back(void *p) {}

// --- The front doors -----------------------------------------------------------

void *__real_malloc(size_t size);
void *__real_calloc(size_t n, size_t size);
void *__real_realloc(void *old, size_t size);
void *__real_memalign(size_t align, size_t size);

// Raised while a front door's call is on its way down.
static int through_front_door;

void *__wrap_malloc(size_t size) {
    through_front_door++;
    void *p = __real_malloc(size);
    through_front_door--;
    return p;
}

void *__wrap_calloc(size_t n, size_t size) {
    through_front_door++;
    void *p = __real_calloc(n, size);
    through_front_door--;
    return p;
}

void *__wrap_realloc(void *old, size_t size) {
    through_front_door++;
    void *p = __real_realloc(old, size);
    through_front_door--;
    return p;
}

void *__wrap_memalign(size_t align, size_t size) {
    through_front_door++;
    void *p = __real_memalign(align, size);
    through_front_door--;
    return p;
}

// --- Underneath ----------------------------------------------------------------

struct _reent;
void *__real__malloc_r(struct _reent *r, size_t size);
void *__real__calloc_r(struct _reent *r, size_t n, size_t size);
void *__real__realloc_r(struct _reent *r, void *old, size_t size);
void *__real__memalign_r(struct _reent *r, size_t align, size_t size);
void __real__free_r(struct _reent *r, void *p);

// Set while newlib's allocator is working for a call that came underneath:
// the calls it makes itself then (its calloc calls its malloc, its
// memalign its malloc and free) are its own business, and go straight
// through.
static int underneath;

// A call arriving underneath: newlib's own, or through a front door?
static bool newlibs_own(void) {
    assertf(!exception_is_running(), "an allocation inside an interrupt: the newlib pool can't tell whose it is "
        "(src/core/newlib_pool.c, rule 3)");
    return through_front_door == 0;
}

void *__wrap__malloc_r(struct _reent *r, size_t size) {
    if (underneath) {
        return __real__malloc_r(r, size);
    }
    if (newlibs_own()) {
        return pool_take(size);
    }
    underneath++;
    void *p = __real__malloc_r(r, size);
    underneath--;
    if (p != NULL) {
        newlib_pool_heap_asked(p, size, 0);
    }
    return p;
}

void *__wrap__calloc_r(struct _reent *r, size_t n, size_t size) {
    if (underneath) {
        return __real__calloc_r(r, n, size);
    }
    if (newlibs_own()) {
        void *p = pool_take(n * size);
        memset(p, 0, n * size);
        return p;
    }
    underneath++;
    void *p = __real__calloc_r(r, n, size);
    underneath--;
    if (p != NULL) {
        newlib_pool_heap_asked(p, n * size, 0);
    }
    return p;
}

void *__wrap__realloc_r(struct _reent *r, void *old, size_t size) {
    if (underneath) {
        return __real__realloc_r(r, old, size);
    }
    // A block stays where it lives; a new one (old is NULL) goes by the road.
    if (old != NULL ? in_pool(old) : newlibs_own()) {
        return old != NULL ? pool_resize(old, size) : pool_take(size);
    }
    underneath++;
    void *p = __real__realloc_r(r, old, size);
    underneath--;
    if (p != NULL || size == 0) {
        if (old != NULL) {
            newlib_pool_heap_given_back(old);
        }
        if (p != NULL) {
            newlib_pool_heap_asked(p, size, 0);
        }
    }
    return p;
}

void *__wrap__memalign_r(struct _reent *r, size_t align, size_t size) {
    if (underneath) {
        return __real__memalign_r(r, align, size);
    }
    if (newlibs_own()) {
        assertf(align <= ALIGN, "newlib's pool: newlib asked for %u-byte alignment", (unsigned)align);
        return pool_take(size);
    }
    underneath++;
    void *p = __real__memalign_r(r, align, size);
    underneath--;
    if (p != NULL) {
        newlib_pool_heap_asked(p, size, align);
    }
    return p;
}

void __wrap__free_r(struct _reent *r, void *p) {
    if (underneath) {
        __real__free_r(r, p);
        return;
    }
    if (p == NULL) {
        return;
    }
    if (in_pool(p)) {
        pool_give_back(p);
        return;
    }
    newlib_pool_heap_given_back(p);
    underneath++;
    __real__free_r(r, p);
    underneath--;
}
