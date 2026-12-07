#ifndef __HOST_LIBDRAGON_H
#define __HOST_LIBDRAGON_H

// The pieces of libdragon the I/O layer uses (assertf, TICKS_READ), for the
// host tests (make io-test-host). A test can expect an assert: the shim then
// jumps back to it instead of stopping (tests/io_test_host.c).

#include <stdint.h>

void host_assert_failed(const char *file, int line, const char *cond, const char *fmt, ...);

#define assertf(cond, ...) \
    ((cond) ? (void)0 : host_assert_failed(__FILE__, __LINE__, #cond, __VA_ARGS__))

// The CPU's tick counter: the host tests don't measure time.
#define TICKS_READ() ((uint32_t)0)

#endif
