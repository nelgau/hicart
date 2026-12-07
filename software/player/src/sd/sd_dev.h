#ifndef __SD_DEV_H
#define __SD_DEV_H

#include <stdbool.h>
#include <stdint.h>

// The device under src/sd/sd_card.c. Exactly one backend is linked:
//
//   src/sd/sd_cart.c   the cart: MCU mailbox + SD buffer in PI space
//   src/sd/sd_fake.c   emulator builds: a behavioral simulation of the card
//
// Only sd_card.c calls these, after checking all the rules in sd_card.h, so
// backends implement behavior and leave the checking to it. Functions
// returning bool return true on error.

bool sd_dev_init(void);                     // blocking
bool sd_dev_status(uint32_t *status);       // blocking; SD_CARD_* bits

// Read count sectors starting at sector into the SD buffer, from offset 0.
void sd_dev_read_start(uint32_t sector, uint32_t count);
bool sd_dev_busy(void);
// Once not busy: whether the last read failed.
bool sd_dev_read_error(void);

// Start copying len bytes at offset in the SD buffer into dram by PI DMA
// (the caller has taken care of the cache), and whether it's still going.
void sd_dev_dma_start(void *dram, uint32_t offset, uint32_t len);
bool sd_dev_dma_busy(void);

// Print what the device saw during the run (sd_report).
void sd_dev_report(void);

#endif
