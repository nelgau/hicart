#ifndef __ALLOC_COUNT_H
#define __ALLOC_COUNT_H

#include <stdbool.h>
#include <stdint.h>

// What the program has asked of the heap and not yet given back: a test's
// helper, never in the cart's ROM. A test that links it hears every block
// the heap hands out and takes back (core/newlib_pool.h: newlib_pool_heap_asked,
// newlib_pool_heap_given_back), and keeps each in a table until it's freed.
//
// Why not the allocator's own totals (sys_get_heap_stats)? They count where
// the allocator put things, not what was asked: the same blocks at other
// addresses can count a few bytes more or less (a memalign's padding, a
// split's remainder too small to be a chunk of its own). The flip test met
// it (11-03, NOTES): the same 75 blocks, 8 bytes apart. What's asked moves
// only when the code asks differently.

typedef struct {
    int count;          // blocks asked for and not freed
    int bytes;          // their sizes, as asked
    uint32_t shape;     // their sizes and alignments, hashed in any order
} alloc_count_t;

// What's asked for now.
void alloc_count_now(alloc_count_t *out);

// The same blocks asked for (count, bytes and shape).
bool alloc_count_same(const alloc_count_t *a, const alloc_count_t *b);

#endif
