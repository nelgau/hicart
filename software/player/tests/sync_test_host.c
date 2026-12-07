#include "tests/sync_test.h"

// The sync test on the host (make sync-test-host): the same test the
// sync-test ROM runs, as a plain program. Exit status 1 if any check failed.
int main(void) {
    return hi_sync_test() ? 1 : 0;
}
