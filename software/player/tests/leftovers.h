#ifndef __LEFTOVERS_H
#define __LEFTOVERS_H

// What a screen leaves behind: the blocks it asked of the heap and didn't
// give back. A test's helper, never in the cart's ROM. The front door test
// links it, and it hears every block the heap hands out and takes back
// (core/newlib_pool.h: newlib_pool_heap_asked, newlib_pool_heap_given_back): each is kept in a
// table, with who asked for it, until it's freed. Only the heap's blocks:
// newlib's own come from its pool (core/newlib_pool.c), where they can't
// strand the heap.
//
// The rule it checks (VINES, rule 5; TITLE.md, "Step 6: into the player"):
// a screen gives back everything it made, so the heap is as it was after
// every screen. Things that live for good are made at boot, before any
// screen. A block a screen keeps, however small, lands wherever the heap
// had room at the time, and can cut in two the stretch a later screen
// needs whole (NOTES, 2026-12-27, "What the screens left behind").
//
// Not tests/alloc_count.h, the flip test's: that one counts what's held,
// and keeps no callers, so its table stays small.

// From now on, the blocks asked for are the screen's.
void leftovers_begin(void);

// The screen has returned: the blocks asked for since leftovers_begin and
// still held. Each is printed ("front door: <screen> left ..."), with its
// size and the functions that asked for it, innermost first. Returns their
// bytes, as asked: 0 if the screen gave back everything it made.
int leftovers_end(const char *screen);

#endif
