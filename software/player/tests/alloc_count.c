#include <stddef.h>
#include <libdragon.h>

#include "alloc_count.h"

// See alloc_count.h.

void *__real_malloc(size_t size);
void *__real_calloc(size_t n, size_t size);
void *__real_realloc(void *old, size_t size);
void *__real_memalign(size_t align, size_t size);
void __real_free(void *p);

// The blocks asked for, by address: open addressing, a block's slot found
// from its address, the next free one on a clash. Far more slots than
// blocks (a few hundred at most); a full table asserts.
#define SLOTS 1024

typedef struct {
    void *p;
    uint32_t size;
    uint32_t align;     // 0: malloc's own
} block_t;

static block_t blocks[SLOTS];
static int count;
static int bytes;

static int slot_of(void *p) {
    int s = ((uintptr_t)p >> 3) % SLOTS;
    for (int tries = 0; tries < SLOTS; tries++) {
        if (blocks[s].p == NULL || blocks[s].p == p) {
            return s;
        }
        s = (s + 1) % SLOTS;
    }
    assertf(0, "alloc_count: more than %d blocks", SLOTS);
    return -1;
}

static void asked(void *p, size_t size, size_t align) {
    if (p == NULL) {
        return;
    }
    int s = slot_of(p);
    blocks[s] = (block_t){ p, size, align };
    count++;
    bytes += size;
}

// A block given back. One the table never saw (asked for before the wrap
// could see it, or by the C library's own calls) is let go.
static void given_back(void *p) {
    if (p == NULL) {
        return;
    }
    int s = slot_of(p);
    if (blocks[s].p != p) {
        return;
    }
    count--;
    bytes -= blocks[s].size;
    blocks[s].p = NULL;
    // The blocks after it in its run, put back where a lookup will find them.
    for (int i = (s + 1) % SLOTS; blocks[i].p != NULL; i = (i + 1) % SLOTS) {
        block_t b = blocks[i];
        blocks[i].p = NULL;
        blocks[slot_of(b.p)] = b;
    }
}

void *__wrap_malloc(size_t size) {
    void *p = __real_malloc(size);
    asked(p, size, 0);
    return p;
}

void *__wrap_calloc(size_t n, size_t size) {
    void *p = __real_calloc(n, size);
    asked(p, n * size, 0);
    return p;
}

void *__wrap_realloc(void *old, size_t size) {
    void *p = __real_realloc(old, size);
    if (p != NULL || size == 0) {
        given_back(old);
        asked(p, size, 0);
    }
    return p;
}

void *__wrap_memalign(size_t align, size_t size) {
    void *p = __real_memalign(align, size);
    asked(p, size, align);
    return p;
}

void __wrap_free(void *p) {
    given_back(p);
    __real_free(p);
}

// A block's size and alignment, mixed, so the sum over the blocks is the
// same in any order and unlikely to be the same for other blocks.
static uint32_t mixed(uint32_t size, uint32_t align) {
    uint32_t x = size * 2654435761u ^ (align + 1) * 0x9E3779B9u;
    x ^= x >> 15;
    x *= 0x85EBCA6Bu;
    x ^= x >> 13;
    return x;
}

void alloc_count_now(alloc_count_t *out) {
    uint32_t shape = 0;
    for (int i = 0; i < SLOTS; i++) {
        if (blocks[i].p != NULL) {
            shape += mixed(blocks[i].size, blocks[i].align);
        }
    }
    *out = (alloc_count_t){ .count = count, .bytes = bytes, .shape = shape };
}

bool alloc_count_same(const alloc_count_t *a, const alloc_count_t *b) {
    return a->count == b->count && a->bytes == b->bytes && a->shape == b->shape;
}
