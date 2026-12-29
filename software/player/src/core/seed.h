#ifndef __SEED_H
#define __SEED_H

#include <stdbool.h>
#include <stdint.h>

// The launch's seed (PLAN, "A seed for each power-on"): a number that's
// different every launch, power-on or reset, before anyone presses a
// button. The cart's MCU gives it (its seed command: drawn fresh from the
// ECP5's own oscillator), boot asks once, and it's scrambled here, so it
// looks random whatever the MCU's source: the screens can take it as such. The
// title starts round its scenes from it; the Vines make their lap from it.

// At boot, once, with nothing else in the mailbox.
void seed_ask(void);

// The seed, if the cart gave one: none in ares, or if the cart's
// randomness didn't come. Without it, the screens do as they did before
// there was one.
bool seed_get(uint32_t *seed);

// The backend, one linked (Makefile.libdragon): src/core/seed_cart.c, the
// MCU's, or src/core/seed_fake.c, ares', which has none. The launch's
// number, as it comes; true if there is one.
bool seed_dev_take(uint32_t *number);

#endif
