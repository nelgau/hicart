// SD card front end: the rules of sd_card.h, enforced here for every backend
// (sd_dev.h), so the cart and the fake can't drift apart.

#include <libdragon.h>
#include "sd/sd_card.h"
#include "sd/sd_dev.h"

// Sequence number of the latest read started. The SD buffer holds only that
// read's data, so DMA from an older handle is a bug.
static uint32_t sd_read_seq;

bool sd_init(void) {
    assertf(!sd_dev_dma_busy(), "sd_init while a DMA out of the SD buffer is under way");
    assertf(!sd_dev_busy(), "sd_init while a read is in flight");
    return sd_dev_init();
}

bool sd_status(uint32_t *status) {
    assertf(!sd_dev_dma_busy(), "sd_status while a DMA out of the SD buffer is under way");
    assertf(!sd_dev_busy(), "sd_status while a read is in flight");
    return sd_dev_status(status);
}

void sd_read_start(sd_read_t *r, uint32_t sector, uint32_t count) {
    assertf(count >= 1 && count <= SD_BUFFER_SECTORS,
        "SD read of %lu sectors (buffer holds %d)", count, SD_BUFFER_SECTORS);
    // The DMA check comes first: on the cart, sd_dev_busy reads a mailbox
    // register, and libdragon's io_read waits for any DMA to finish, so a
    // read started during a DMA would pass the busy check silently.
    assertf(!sd_dev_dma_busy(), "SD read started while a DMA out of the buffer is under way");
    assertf(!sd_dev_busy(), "SD read started while one is in flight");

    sd_dev_read_start(sector, count);

    *r = (sd_read_t){
        .sector = sector,
        .count = count,
        .seq = ++sd_read_seq,
    };
}

bool sd_read_ready(sd_read_t *r) {
    if (!r->done) {
        assertf(r->seq == sd_read_seq, "polling a superseded SD read");
        if (sd_dev_busy()) {
            return false;
        }
        r->error = sd_dev_read_error();
        r->done = true;
    }
    return true;
}

bool sd_read_wait(sd_read_t *r) {
    while (!sd_read_ready(r)) {}
    return r->error;
}

void sd_read_dma_start(sd_read_t *r, void *dst, uint32_t first, uint32_t n) {
    assertf(r->done && !r->error, "DMA from an SD read that has not succeeded");
    assertf(r->seq == sd_read_seq, "DMA from a superseded SD read");
    assertf(n >= 1 && first + n <= r->count,
        "DMA of sectors [%lu, %lu) from a read of %lu", first, first + n, r->count);
    assertf(((uintptr_t)dst & 7) == 0, "SD DMA to unaligned %p", dst);
    assertf(!sd_dev_dma_busy(), "SD DMA started while another is under way");

    data_cache_hit_writeback_invalidate(dst, 512 * n);
    sd_dev_dma_start(dst, 512 * first, 512 * n);
    r->copying = true;
}

bool sd_read_dma_ready(sd_read_t *r) {
    if (r->copying && !sd_dev_dma_busy()) {
        r->copying = false;
    }
    return !r->copying;
}

void sd_read_dma_wait(sd_read_t *r) {
    while (!sd_read_dma_ready(r)) {}
}

void sd_read_dma(sd_read_t *r, void *dst, uint32_t first, uint32_t n) {
    sd_read_dma_start(r, dst, first, n);
    sd_read_dma_wait(r);
}

void sd_report(void) {
    sd_dev_report();
}
