#include <stdbool.h>
#include <stdint.h>
#include "eeprom.h"
#include "seed.h"

// The count, four bytes, least significant first, in a page of its own
// (the chip's pages are 8 bytes): the region's record is at 0x00, and a
// write cut short by power-off can only touch the page it's in.
//
// No magic and no check, unlike the region's record: any four bytes are a
// good seed. A blank chip reads FFFFFFFF, and its next is 0; a torn write
// leaves some other number, which is as good.
#define SEED_ADDRESS    0x08
#define SEED_BYTES      4

bool seed_take(uint32_t *seed)
{
    uint8_t bytes[SEED_BYTES];
    for (int i = 0; i < SEED_BYTES; i++) {
        if (!eeprom_read(SEED_ADDRESS + i, &bytes[i]))
            return false;
    }

    uint32_t count = 0;
    for (int i = 0; i < SEED_BYTES; i++)
        count |= (uint32_t)bytes[i] << (8 * i);

    // The next launch's: only the bytes that change are written, so the
    // low byte takes a write each launch and the others one every 256,
    // 65,536 and so on: about one write a launch, of the million the chip
    // is rated for.
    // Low first: cut off between bytes, the count falls back by 256 at
    // most, and goes on from there. If a write fails, this launch still
    // has its number; the next may have it again.
    uint32_t next = count + 1;
    for (int i = 0; i < SEED_BYTES; i++) {
        uint8_t byte = next >> (8 * i);
        if (byte == bytes[i])
            continue;
        if (!eeprom_write(SEED_ADDRESS + i, byte))
            break;
    }

    *seed = count;
    return true;
}
