#ifndef __ORDER_H
#define __ORDER_H

#include <stdint.h>

// The order the cart shows the Vines in (DESIGN, "Ratings, and the order"):
// a lap, from each Vine's rating, the weights, and a seed. A Vine rated r
// comes up weights[r - 1] times a lap, its showings spread round it; the lap
// is a circle (after its last flip, its first), and starts on a Vine of the
// best rating there is. One seed is always one order, so flipping back shows
// what was shown.
//
// mastering/mastering/order.py is the spec, step by step; this is the same,
// in C, and must give the same order for the same inputs, as the review
// page's JavaScript must (mastering/tests/test_order.py runs all three). So
// it's all 32-bit integers and a hand-written xorshift32, in the spec's
// order of steps. Plain C, no libdragon: the test builds it on the host.

#define ORDER_RATINGS   5           // ratings 1 to 5, weights[0] to weights[4]
#define ORDER_U         1024        // sub-ticks a flip: pins are placed finer than flips
#define ORDER_LIMIT     (1u << 30)  // the lap times ORDER_U stays under this: 32 bits, signed

// The flips in a lap: the sum of every Vine's weight.
int order_lap(const uint8_t *ratings, int count, const int weights[ORDER_RATINGS]);

// The lap, flip by flip, each a Vine's index (into ratings): order_lap's
// many of them, into out. The inputs as the feed checks them (media.c):
// three Vines or more, each rated 1 to 5, each weight 1 or more, the lap
// under ORDER_LIMIT / ORDER_U; asserted. Takes a moment's memory, 8 bytes
// a flip, given back before it returns.
void order_make(const uint8_t *ratings, int count, const int weights[ORDER_RATINGS], uint32_t seed,
                uint16_t *out);

#endif
