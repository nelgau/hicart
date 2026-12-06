#ifndef __SD_CARD_H
#define __SD_CARD_H

#include <stdbool.h>
#include <stdint.h>

// The SD card, as the N64 sees it: init, status, and reads into the cart's
// SD buffer followed by DMA out of it. src/sd/sd_card.c checks every rule below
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
// Then a DMA copies it out of the buffer:
//
//   sd_read_t r;
//   sd_read_start(&r, sector, count);
//   ... other work, polling sd_read_ready(&r) if you like ...
//   if (sd_read_wait(&r)) { error }
//   sd_read_dma(&r, dst, 0, count);
//
// The DMA can run in the background too, like the read:
//
//   sd_read_dma_start(&r, dst, 0, count);
//   ... other work, polling sd_read_dma_ready(&r) if you like ...
//   sd_read_dma_wait(&r);
//
// While a DMA out of the buffer is under way, the card is off limits: no
// read may start (it would overwrite the buffer being copied), and no status
// or init. These assert. (Any other PI access just waits for the DMA:
// libdragon's io_read/io_write and DMAs queue behind it.)

typedef struct {
    uint32_t sector;    // first sector of the read
    uint32_t count;     // number of sectors (1..SD_BUFFER_SECTORS)
    uint32_t seq;       // which read this is; the buffer holds only the latest
    bool done;          // the read has finished
    bool error;         // ...and the card reported an error
    bool copying;       // a DMA out of the buffer, for this read, is under way
} sd_read_t;

// Asserts that no read (or other card command) is in flight.
void sd_read_start(sd_read_t *r, uint32_t sector, uint32_t count);

// True once the read has finished (successfully or not). Never blocks.
bool sd_read_ready(sd_read_t *r);

// Block until the read has finished. Returns true on error.
bool sd_read_wait(sd_read_t *r);

// Start a DMA of sectors [first, first + n) of this read into dst (8-byte
// aligned). Asserts that the read finished without error, that it is still
// the latest read, that the range lies inside it, dst's alignment, and that
// no other DMA out of the buffer is under way. dst's cache lines are
// written back and invalidated here; the CPU must not touch them (nor
// anything sharing a cache line with them) until the DMA is done.
void sd_read_dma_start(sd_read_t *r, void *dst, uint32_t first, uint32_t n);

// True once the DMA started on this read is done. Never blocks.
bool sd_read_dma_ready(sd_read_t *r);

// Block until the DMA started on this read is done.
void sd_read_dma_wait(sd_read_t *r);

// The same, start to finish: sd_read_dma_start, then sd_read_dma_wait.
void sd_read_dma(sd_read_t *r, void *dst, uint32_t first, uint32_t n);

// Print what the card saw during the run, for a summary (once a console is
// up). The simulated card (src/sd/sd_fake.c) prints its reads, sectors, busy
// time, DMAs and a trace of them; the cart has nothing to add yet.
void sd_report(void);

#endif
