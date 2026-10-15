#ifndef __SD_CARD_H
#define __SD_CARD_H

#include <stdbool.h>
#include <stdint.h>

// The SD card, as the N64 sees it: init, status, and reads into the cart's
// SD buffer followed by DMA out of it. src/sd_card.c checks every rule below
// in one place, for every backend (sd_dev.h).
//
// Functions returning bool return true on ERROR.

// The SD buffer holds this many 512-byte sectors; a read fills it from the
// start.
#define SD_BUFFER_SECTORS       64

// sd_status() bits (same values as the MCU firmware).
#define SD_CARD_PRESENT         (1u << 0)
#define SD_CARD_READY           (1u << 1)

bool sd_init(void);
bool sd_status(uint32_t *status);

// A read of 1..SD_BUFFER_SECTORS sectors. One read can be in flight at a
// time, and only the most recently started read's data is in the buffer.
//
//   sd_read_t r;
//   sd_read_start(&r, sector, count);
//   ... other work, polling sd_read_ready(&r) if you like ...
//   if (sd_read_wait(&r)) { error }
//   sd_read_dma(&r, dst, 0, count);

typedef struct {
    uint32_t sector;    // first sector of the read
    uint32_t count;     // number of sectors (1..SD_BUFFER_SECTORS)
    uint32_t seq;       // which read this is; the buffer holds only the latest
    bool done;          // the read has finished
    bool error;         // ...and the card reported an error
} sd_read_t;

// Asserts that no read (or other card command) is in flight.
void sd_read_start(sd_read_t *r, uint32_t sector, uint32_t count);

// True once the read has finished (successfully or not). Never blocks.
bool sd_read_ready(sd_read_t *r);

// Block until the read has finished. Returns true on error.
bool sd_read_wait(sd_read_t *r);

// DMA sectors [first, first + n) of this read into dst (8-byte aligned).
// Asserts that the read finished without error, that it is still the latest
// read, that the range lies inside it, and dst's alignment.
void sd_read_dma(sd_read_t *r, void *dst, uint32_t first, uint32_t n);

#endif
