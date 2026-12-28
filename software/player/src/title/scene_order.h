// The order the title shows its scenes in (TITLE.md, "Step 4c"), found
// rather than hoped for: so every change of scene works, a scene that must
// end live never followed by one that must start live, the last back round
// to the first included.
//
// The same search as the build's check (scripts/title/scene_order.py), step for
// step: the scenes shuffled from `seed` (Fisher-Yates, by xorshift32), then
// the order built one scene at a time, trying them in the shuffled order and
// backing up from a dead end. So it always finishes, finds an order whenever
// one exists, and, with the same seed, the same order the build printed.
#ifndef SCENE_ORDER_H
#define SCENE_ORDER_H

#include <stdbool.h>
#include <stdint.h>

#include "title/scene.h"

// The seed, until the EEPROM gives one (TITLE.md, "Later"): the build's too.
#define SCENE_ORDER_SEED 1

// Into `order`, `count` of the scenes' numbers (0 to count - 1), given each
// one's start and end; false if no order works (the build stops first).
bool scene_order_find(const scene_edge_t *starts, const scene_edge_t *ends, int count, uint32_t seed, int *order);

#endif
