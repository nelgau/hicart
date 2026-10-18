#ifndef __TWO_DECODERS_H
#define __TWO_DECODERS_H

// Two Vines' video decoders open at once, taking turns, for the
// two-decoders ROM (make two-decoders / make ares-test-two-decoders): is it
// safe, and what does it cost? Prints TD lines, then TWO DECODERS
// PASSED/FAILED; returns the number of failures. See tests/two_decoders.c.
int hi_two_decoders_test(void);

#endif
