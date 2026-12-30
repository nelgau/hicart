#ifndef __HOST_LIBDRAGON_H
#define __HOST_LIBDRAGON_H

// The pieces of libdragon the I/O layer uses (assertf, TICKS_READ, the PI's
// DMA and the data cache), for the
// host tests (make io-test-host). A test can expect an assert: the shim then
// jumps back to it instead of stopping (tests/io_test_host.c).

#include <stdbool.h>
#include <stdint.h>

void host_assert_failed(const char *file, int line, const char *cond, const char *fmt, ...);

#define assertf(cond, ...) \
    ((cond) ? (void)0 : host_assert_failed(__FILE__, __LINE__, #cond, __VA_ARGS__))

// The CPU's tick counter: the host tests don't measure time.
#define TICKS_READ() ((uint32_t)0)

// The PI's DMA from the ROM, and the data cache over its memory: the test
// stands in for them (tests/io_test_host.c), as it does for the card.
uint64_t dma_read_raw_async(void *ram_address, uint32_t pi_address, unsigned long len);
bool dma_finished(uint64_t ticket);
void dma_wait_finished(uint64_t ticket);
void data_cache_hit_writeback_invalidate(volatile void *addr, unsigned long len);

#endif
