#ifndef __MEM_PROBE_H
#define __MEM_PROBE_H

#include <stdbool.h>
#include <n64sys.h>

// Heap snapshots at labeled points, printed after playback. Taking a sample
// only records numbers (no printing), so it's cheap enough for the loop.
//
// Also records the largest "used" seen across all samples, so a probe at
// each loop point catches the peak during playback.

void mem_probe(const char *label);      // label must be a string literal
void mem_probe_print(void);

// Whether two heap snapshots (sys_get_heap_stats) are the same: used, free
// and the fragmented part alike. The tests' "the heap is the same" (VINES,
// rule 5: enter, leave, enter).
bool mem_probe_heap_same(const heap_stats_t *a, const heap_stats_t *b);

#endif
