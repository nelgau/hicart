#ifndef __HOST_LIBDRAGON_H
#define __HOST_LIBDRAGON_H

// The one piece of libdragon the I/O layer uses (assertf), for the host
// tests (make io-test-host). A test can expect an assert: the shim then
// jumps back to it instead of stopping (tests/io_test_host.c).

void host_assert_failed(const char *file, int line, const char *cond, const char *fmt, ...);

#define assertf(cond, ...) \
    ((cond) ? (void)0 : host_assert_failed(__FILE__, __LINE__, #cond, __VA_ARGS__))

#endif
