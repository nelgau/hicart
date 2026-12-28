#include <stddef.h>
#include <libdragon.h>
#include <backtrace.h>

#include "leftovers.h"

// See leftovers.h.

// newlib's own functions, beneath malloc, calloc, realloc, memalign and
// free: wrapped here, rather than those, because newlib calls them itself
// too (printf's float formatting keeps blocks it makes with _calloc_r), and
// a block made there is as much a screen's as one it asked for.
struct _reent;
void *__real__malloc_r(struct _reent *r, size_t size);
void *__real__calloc_r(struct _reent *r, size_t n, size_t size);
void *__real__realloc_r(struct _reent *r, void *old, size_t size);
void *__real__memalign_r(struct _reent *r, size_t align, size_t size);
void __real__free_r(struct _reent *r, void *p);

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
// How deep in the wrapped functions we are: newlib's calloc and memalign
// call its malloc, and its realloc and memalign its free. Only the
// outermost call is the block asked for; the ones inside it aren't counted
// again.
static int depth;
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

void *__wrap__malloc_r(struct _reent *r, size_t size) {
    depth++;
    void *p = __real__malloc_r(r, size);
    if (--depth == 0) {
        record(p, size);
    }
    return p;
}

void *__wrap__calloc_r(struct _reent *r, size_t n, size_t size) {
    depth++;
    void *p = __real__calloc_r(r, n, size);
    if (--depth == 0) {
        record(p, n * size);
    }
    return p;
}

void *__wrap__realloc_r(struct _reent *r, void *old, size_t size) {
    depth++;
    void *p = __real__realloc_r(r, old, size);
    if (--depth == 0 && (p != NULL || size == 0)) {
        forget(old);
        record(p, size);
    }
    return p;
}

void *__wrap__memalign_r(struct _reent *r, size_t align, size_t size) {
    depth++;
    void *p = __real__memalign_r(r, align, size);
    if (--depth == 0) {
        record(p, size);
    }
    return p;
}

void __wrap__free_r(struct _reent *r, void *p) {
    depth++;
    if (depth == 1) {
        forget(p);
    }
    __real__free_r(r, p);
    depth--;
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
