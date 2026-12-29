#ifndef __SEED_H
#define __SEED_H

#include <stdbool.h>
#include <stdint.h>

// The launch's seed (PLAN, "A seed for each power-on"): a number that's
// different every launch, power-on or reset, before anyone presses a
// button. The cart's MCU gives it (its seed command: today, a count kept
// in the EEPROM), boot asks once, and it's scrambled here, so one launch's
// looks nothing like the last's: the screens can take it as random. The
// title starts round its scenes from it; the Vines make their lap from it.

// At boot, once, with nothing else in the mailbox.
void seed_ask(void);

// The seed, if the cart gave one: none on a board without an EEPROM, or in
// ares. Without it, the screens do as they did before there was one.
bool seed_get(uint32_t *seed);

// The backend, one linked (Makefile.libdragon): src/core/seed_cart.c, the
// MCU's, or src/core/seed_fake.c, ares', which has none. The launch's
// number, as it comes; true if there is one.
bool seed_dev_take(uint32_t *number);

#endif
