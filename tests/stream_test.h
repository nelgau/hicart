#ifndef __STREAM_TEST_H
#define __STREAM_TEST_H

// Byte-for-byte check of streams (hi_stream.h) against FatFs, for the
// stream-test ROM (make stream-test / make ares-test-stream). Prints STREAM
// lines; returns the number of failures.
int hi_stream_selftest(const char **names, int count);

#endif
