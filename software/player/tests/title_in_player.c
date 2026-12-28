#include <stdio.h>
#include <libdragon.h>

#include "core/boot.h"
#include "core/newlib_pool.h"
#include "tests/leftovers.h"
#include "title/title.h"

// The 3D title, inside the player (TITLE.md, "Step 6: into the player",
// part 3): the title's code built into a player ROM, with the
// cart's scenes in its filesystem, before the title screen uses it. Opened
// on the display it's made for, run through its scenes' changes (each
// skipped to as soon as the scene before is showing), and closed: it must
// give back everything it made, Tiny3D's memory included (VINES, rule 5;
// tests/leftovers.h). Prints TITLE IN PLAYER lines, then TITLE IN PLAYER
// TEST PASSED or FAILED.

// Frames to run: enough for every change round the cart's seven scenes and
// back to the first (each change loads the next scene behind the still
// over some frames, then dissolves for 1.5 s), with room to spare.
#define FRAMES 1500

int main(void) {
    boot();

    // The title opens and closes its own display (title_open, title_close),
    // so what's watched here, from before it opens to after it closes,
    // includes the display: its framebuffers and depth buffer given back too.
    heap_stats_t before, after;
    sys_get_heap_stats(&before);

    leftovers_begin();
    title_open();
    for (int frame = 0; frame < FRAMES; frame++) {
        title_skip();
        title_frame(display_get(), NULL, NULL);
    }
    title_close();
    int left = leftovers_end("the title");

    sys_get_heap_stats(&after);

    console_init();

    int failures = 0;
    printf("title in player: %d frames; the heap used %d before the title opened, %d after it closed\n",
        FRAMES, before.used, after.used);
    printf("title in player: newlib's pool: at most %d of %d bytes used\n", newlib_pool_most_used(), newlib_pool_size());
    printf("TITLE IN PLAYER the title gave back everything it made: %s\n", left == 0 ? "yes" : "NO");
    failures += left != 0;
    printf("TITLE IN PLAYER the heap as it was before the title opened: %s\n", after.used == before.used ? "yes" : "NO");
    failures += after.used != before.used;

    printf("TITLE IN PLAYER TEST %s\n", failures ? "FAILED" : "PASSED");
    printf("DONE\n");
}
