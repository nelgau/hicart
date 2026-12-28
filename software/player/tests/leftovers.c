#include <stddef.h>
#include <libdragon.h>
#include <backtrace.h>

#include "leftovers.h"

// See leftovers.h.

void *__real_malloc(size_t size);
void *__real_calloc(size_t n, size_t size);
void *__real_realloc(void *old, size_t size);
void *__real_memalign(size_t align, size_t size);
void __real_free(void *p);

// The blocks held, in no order; a freed block's place is taken by the last.
// More places than the blocks ever held at once (a few hundred, in the
// Vines); a full table asserts.
#define BLOCKS_MAX  1024

// Who asked: the return addresses on the stack, innermost first. The first
// two are this file's (record, and the __wrap_ function); the rest are
// printed.
#define CALLERS     8
#define CALLERS_OWN 2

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

void *__wrap_malloc(size_t size) {
    void *p = __real_malloc(size);
    record(p, size);
    return p;
}

void *__wrap_calloc(size_t n, size_t size) {
    void *p = __real_calloc(n, size);
    record(p, n * size);
    return p;
}

void *__wrap_realloc(void *old, size_t size) {
    void *p = __real_realloc(old, size);
    if (p != NULL || size == 0) {
        forget(old);
        record(p, size);
    }
    return p;
}

void *__wrap_memalign(size_t align, size_t size) {
    void *p = __real_memalign(align, size);
    record(p, size);
    return p;
}

void __wrap_free(void *p) {
    forget(p);
    __real_free(p);
}

void leftovers_begin(void) {
    begun_at = asked;
}

static void print_caller(void *arg, backtrace_frame_t *frame) {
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
        int own = b->callers_count < CALLERS_OWN ? b->callers_count : CALLERS_OWN;
        backtrace_symbols_cb(b->callers + own, b->callers_count - own, 0, print_caller, NULL);
    }
    return bytes;
}
