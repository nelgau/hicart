#include <stdio.h>
#include <libdragon.h>

#include "tests/sync_test.h"

// The sync test on the console (build/hicart-sync-test.z64, make
// ares-test-sync): the same test as make sync-test-host, built with the
// console's own C library. It tests arithmetic, so nothing is booted but the
// debug output (ares's log) and the console to print on.
int main(void) {
    debug_init_emulog();
    debug_init_usblog();
    console_init();
    hi_sync_test();
    printf("DONE\n");
}
