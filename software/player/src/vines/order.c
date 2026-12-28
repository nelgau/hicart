#include <assert.h>
#include <stdlib.h>

#include "vines/order.h"

// See order.h. The steps are mastering/mastering/order.py's, in its order,
// with its names: read the two side by side.

#define GOLDEN 0x9E3779B9u      // a seed of 0 becomes this: xorshift never leaves 0

// xorshift32, Marsaglia's 13, 17, 5.
static uint32_t next(uint32_t *x) {
    *x ^= *x << 13;
    *x ^= *x >> 17;
    *x ^= *x << 5;
    return *x;
}

// A pin: where on the clock (0 <= pin < clock), and whose (clip i, its
// j-th showing). Sorted by all three, as the spec's tuples are.
typedef struct {
    uint32_t pin;
    uint16_t i;
    uint16_t j;
} pin_t;

static int by_place(const void *pa, const void *pb) {
    const pin_t *a = pa, *b = pb;
    if (a->pin != b->pin) {
        return a->pin < b->pin ? -1 : 1;
    }
    if (a->i != b->i) {
        return a->i < b->i ? -1 : 1;
    }
    return a->j < b->j ? -1 : a->j > b->j;
}

int order_lap(const uint8_t *ratings, int count, const int weights[ORDER_RATINGS]) {
    int lap = 0;
    for (int i = 0; i < count; i++) {
        assert(ratings[i] >= 1 && ratings[i] <= ORDER_RATINGS);
        lap += weights[ratings[i] - 1];
    }
    return lap;
}

void order_make(const uint8_t *ratings, int count, const int weights[ORDER_RATINGS], uint32_t seed,
                uint16_t *out) {
    assert(count >= 1 && count <= UINT16_MAX);
    for (int r = 0; r < ORDER_RATINGS; r++) {
        assert(weights[r] >= 1);
    }
    int lap = order_lap(ratings, count, weights);
    assert((uint32_t)lap < ORDER_LIMIT / ORDER_U);

    uint32_t rng = seed ? seed : GOLDEN;
    uint32_t clock = (uint32_t)lap * ORDER_U;
    pin_t *pins = malloc(lap * sizeof(pins[0]));
    assert(pins);

    int n = 0;
    for (int i = 0; i < count; i++) {
        int k = weights[ratings[i] - 1];
        uint32_t slice = clock / k;
        uint32_t phase = next(&rng) % slice;
        for (int j = 0; j < k; j++) {
            uint32_t q = slice / 2;
            int32_t jitter = q ? (int32_t)(next(&rng) % q) - (int32_t)(q / 2) : 0;
            int64_t at = ((int64_t)j * slice + phase + jitter) % clock;     // the spec's mod: 0 <= pin < clock
            if (at < 0) {
                at += clock;
            }
            pins[n++] = (pin_t){ .pin = (uint32_t)at, .i = (uint16_t)i, .j = (uint16_t)j };
        }
    }
    qsort(pins, lap, sizeof(pins[0]), by_place);

    // The start: a random place where a clip of the best rating is.
    int top = 0;
    for (int i = 0; i < count; i++) {
        top = ratings[i] > top ? ratings[i] : top;
    }
    int starts = 0;
    for (int p = 0; p < lap; p++) {
        starts += ratings[pins[p].i] == top;
    }
    uint32_t pick = next(&rng) % (uint32_t)starts;
    int s = 0;
    for (int p = 0; p < lap; p++) {
        if (ratings[pins[p].i] == top && pick-- == 0) {
            s = p;
            break;
        }
    }

    // The order, turned to start there.
    for (int p = 0; p < lap; p++) {
        out[p] = pins[(s + p) % lap].i;
    }
    free(pins);
}
