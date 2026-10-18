#ifndef __MEM_PROBE_H
#define __MEM_PROBE_H

// Heap snapshots at labeled points, printed after playback. Taking a sample
// only records numbers (no printing), so it's cheap enough for the loop.
//
// Also records the largest "used" seen across all samples, so a probe at
// each loop point catches the peak during playback.

void mem_probe(const char *label);      // label must be a string literal
void mem_probe_print(void);

#endif
