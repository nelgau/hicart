#include <stdbool.h>
#include <stdint.h>
#include "regs.h"
#include "seed.h"

// From the entropy block (gateware: sys/entropy.py): the ECP5's own
// oscillator, counted over windows of this clock, each window giving 4
// bits as fair as coins, nothing carried from one to the next (gateware/
// experiments/trng/README.md). Eight windows make the seed's 32 bits: a
// window is 1.6 ms, and the first after run is thrown away, so about 15 ms.
#define SEED_NIBBLES        8

// A window is 65,536 of this clock's ticks, a poll a handful: this many
// polls is several windows. If none comes in that time, the oscillator
// isn't running, and there's no seed rather than a hang.
#define POLLS_PER_NIBBLE    200000

bool seed_take(uint32_t *seed)
{
    reg_write(REG_ENTROPY_CONTROL, ENTROPY_CONTROL_RUN);

    uint32_t value = 0;
    for (int i = 0; i < SEED_NIBBLES; i++) {
        uint32_t data = 0;
        for (int polls = 0; polls < POLLS_PER_NIBBLE; polls++) {
            data = reg_read(REG_ENTROPY_DATA);
            if (data & ENTROPY_DATA_FRESH)
                break;
        }
        if (!(data & ENTROPY_DATA_FRESH)) {
            reg_write(REG_ENTROPY_CONTROL, 0);
            return false;
        }
        value = (value << 4) | (data & ENTROPY_DATA_NIBBLE);
    }

    reg_write(REG_ENTROPY_CONTROL, 0);
    *seed = value;
    return true;
}
