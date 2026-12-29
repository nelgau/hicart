#ifndef __SEED_H
#define __SEED_H

#include <stdbool.h>
#include <stdint.h>

// The launch's number, for the console's seed (PLAN, "A seed for each
// power-on"): a different one each time it's taken, so every launch, a
// reset too, starts somewhere new. That's all the console counts on.
// It's drawn fresh each time from the ECP5's own oscillator, through the
// entropy block (seed.c), on every board: nothing is kept, and the
// EEPROM holds only the region.
//
// False if no randomness came (the oscillator not running): no number
// this launch, and the console does without.
bool seed_take(uint32_t *seed);

#endif
