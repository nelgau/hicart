#include <stddef.h>
#include <string.h>
#include <libdragon.h>
#include <backtrace.h>

#include "leftovers.h"
#include "core/newlib_pool.h"

// See leftovers.h.


// The blocks held, in no order; a freed block's place is taken by the last.
// More places than the blocks ever held at once (a few hundred, in the
// Vines); a full table asserts.
#define BLOCKS_MAX  1024

// Who asked: the return addresses on the stack, innermost first. The
// allocator's own frames (this file's, core/newlib_pool.c's and newlib's
// malloc and the rest) aren't printed: the first is whoever asked.
#define CALLERS     12

typedef struct {
    void *p;
    uint32_t size;
    uint32_t number;            // the how-manyth block asked for
    int callers_count;
    void *callers[CALLERS];
} block_t;

static block_t blocks[BLOCKS_MAX];
static int held;

static uint32_t asked;          // blocks asked for, ever
static uint32_t begun_at;       // asked, at leftovers_begin

static void record(void *p, size_t size) {
    if (p == NULL) {
        return;
    }
    assertf(held < BLOCKS_MAX, "leftovers: more than %d blocks held", BLOCKS_MAX);
    block_t *b = &blocks[held++];
    b->p = p;
    b->size = size;
    b->number = ++asked;
    b->callers_count = backtrace(b->callers, CALLERS);     // doesn't allocate
}

static void forget(void *p) {
    if (p == NULL) {
        return;
    }
    for (int i = held - 1; i >= 0; i--) {
        if (blocks[i].p == p) {
            blocks[i] = blocks[--held];
            return;
        }
    }
}

// The heap's events (core/newlib_pool.h).
void newlib_pool_heap_asked(void *p, size_t size, size_t align) {
    record(p, size);
}

void newlib_pool_heap_given_back(void *p) {
    forget(p);
}

void leftovers_begin(void) {
    begun_at = asked;
}

// The allocator's own frames: the pool file's, and newlib's front doors.
static bool allocators(const char *func) {
    static const char *const own[] = { "record", "newlib_pool_heap_asked", "malloc", "calloc", "realloc", "memalign" };
    if (strncmp(func, "__wrap_", 7) == 0) {
        return true;
    }
    for (size_t i = 0; i < sizeof(own) / sizeof(own[0]); i++) {
        if (strcmp(func, own[i]) == 0) {
            return true;
        }
    }
    return false;
}

static void print_caller(void *arg, backtrace_frame_t *frame) {
    if (allocators(frame->func)) {
        return;
    }
    debugf("front door:     %s (%s:%d)\n", frame->func, frame->source_file, frame->source_line);
}

int leftovers_end(const char *screen) {
    int bytes = 0;
    for (int i = 0; i < held; i++) {
        block_t *b = &blocks[i];
        if (b->number <= begun_at) {
            continue;
        }
        bytes += b->size;
        debugf("front door: %s left %lu bytes, asked for by:\n", screen, (unsigned long)b->size);
        backtrace_symbols_cb(b->callers, b->callers_count, 0, print_caller, NULL);
    }
    return bytes;
}
