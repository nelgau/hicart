#include <libdragon.h>

#include "core/seed.h"

// See seed.h.

static bool seed_given;
static uint32_t seed_value;

// Whatever the MCU's number is (random today; a count, once), this makes
// neighbors look unrelated, so a lap or a start drawn from it is as good
// as random.
// Chris Wellons' lowbias32 (from his hash prospector): every number to a
// different one, so different launches still give different seeds.
static uint32_t scramble(uint32_t x)
{
    x ^= x >> 16;
    x *= 0x7feb352d;
    x ^= x >> 15;
    x *= 0x846ca68b;
    x ^= x >> 16;
    return x;
}

void seed_ask(void)
{
    uint32_t number;
    seed_given = seed_dev_take(&number);
    if (seed_given) {
        seed_value = scramble(number);
        debugf("seed: %08lx from the cart, %08lx scrambled\n", (unsigned long)number, (unsigned long)seed_value);
    } else {
        debugf("seed: none from the cart; the screens use the clock\n");
    }
}

bool seed_get(uint32_t *seed)
{
    if (seed_given)
        *seed = seed_value;
    return seed_given;
}
