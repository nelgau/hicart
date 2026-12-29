// ares has no MCU, and so no number: the screens do as they did before
// there was one (seed.h).

#include "core/seed.h"

bool seed_dev_take(uint32_t *number)
{
    (void)number;
    return false;
}
