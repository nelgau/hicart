#ifndef __NEWLIB_POOL_H
#define __NEWLIB_POOL_H

#include <stddef.h>

// newlib's own memory: a fixed pool for what the C library allocates for
// itself, so it never touches the heap. The rule, and why, are at the top
// of newlib_pool.c. Nothing calls it: the linker puts it in front of the
// allocator (--wrap, Makefile.libdragon).

// The most of the pool newlib has had at once, in bytes, and the pool's
// size. If newlib ever needs more than the pool holds, it stops with an
// assertion: make NEWLIB_POOL_SIZE (newlib_pool.c) bigger.
int newlib_pool_most_used(void);
int newlib_pool_size(void);

// For tests that watch the heap (tests/alloc_count.h, tests/leftovers.h):
// called for every block the heap hands out and takes back, the program's
// and libdragon's (never newlib's, which come from the pool). The pool
// file has empty ones; a test that defines its own replaces them.
void newlib_pool_heap_asked(void *p, size_t size, size_t align);
void newlib_pool_heap_given_back(void *p);

#endif
