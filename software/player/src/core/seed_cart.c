// The launch's number on the cart: the MCU's seed command (seed.h). It
// answers an error if no randomness came, and so does firmware too old to
// know the command.

#include <libdragon.h>

#include "core/seed.h"
#include "sd/cmd.h"

bool seed_dev_take(uint32_t *number)
{
    bool error = cmd_send(CMD_SEED, 0, 0, number);
    return !error;
}
