#include <stdio.h>
#include <libdragon.h>

#include "logging/mem_probe.h"

#define MEM_PROBE_MAX   32

typedef struct {
    const char *label;
    heap_stats_t stats;
} mem_sample_t;

static mem_sample_t samples[MEM_PROBE_MAX];
static int num_samples;
static int peak_used;
static const char *peak_label;

void mem_probe(const char *label) {
    heap_stats_t s;
    sys_get_heap_stats(&s);

    if (s.used > peak_used) {
        peak_used = s.used;
        peak_label = label;
    }

    // Keep the first sample of each label (repeated probes, like one per
    // loop, only feed the peak).
    for (int i = 0; i < num_samples; i++) {
        if (samples[i].label == label) {
            return;
        }
    }
    if (num_samples < MEM_PROBE_MAX) {
        samples[num_samples++] = (mem_sample_t){ label, s };
    }
}

void mem_probe_print(void) {
    if (num_samples == 0) {
        return;
    }
    printf("mem: heap total %d KB (RDRAM %d KB)\n",
        samples[0].stats.total / 1024, get_memory_size() / 1024);
    for (int i = 0; i < num_samples; i++) {
        heap_stats_t *s = &samples[i].stats;
        printf("mem: %-14s used %5d KB  free %5d KB  frag %3d KB\n",
            samples[i].label, s->used / 1024, s->free / 1024, s->fragmented / 1024);
    }
    printf("mem: peak used %d KB (at %s)\n", peak_used / 1024, peak_label);
}

bool mem_probe_heap_same(const heap_stats_t *a, const heap_stats_t *b) {
    return a->used == b->used && a->free == b->free && a->fragmented == b->fragmented;
}
