#ifndef __SEED_H
#define __SEED_H

#include <stdbool.h>
#include <stdint.h>

// The launch's number, for the console's seed (PLAN, "A seed for each
// power-on"): a different one each time it's taken, so every launch, a
// reset too, starts somewhere new. That's all the console counts on, so
// where it comes from can change. Today it's a count kept in the EEPROM,
// one more each time; a TRNG could do as well.
//
// False if there's no EEPROM, or it didn't answer: no number this launch.
bool seed_take(uint32_t *seed);

#endif
