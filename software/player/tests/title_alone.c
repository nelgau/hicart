#include <stdio.h>
#include <unistd.h>

#include <libdragon.h>

#include "title/perf.h"
#include "title/title.h"

// The title alone (hicart-title-alone, TITLE.md, "Step 6", part 6): straight to
// the 3D title, with the scenes a build names (make title SCENE=house/003b),
// C-right for the next; for working on scenes on the cart, and for the frame
// proofs (scripts/prove-frames.sh), which need the title drawn at once, at
// full strength, with nothing before it. Until 12-28 it was the title
// program, software/title/src/main.c, where the title was made on its own
// before it moved into the player.

// What the heap holds, as the player reports it: in use, free but
// stranded between blocks, and how far it reaches into RAM.
static void heap_line(const char *when)
{
    heap_stats_t s;
    sys_get_heap_stats(&s);
    uintptr_t top = (uintptr_t)sbrk(0) - (uintptr_t)KSEG0_START_ADDR;
    debugf("heap %s: used %d KB, fragmented %d KB, top %d KB\n",
           when, s.used / 1024, s.fragmented / 1024, (int)(top / 1024));
}

int main(void)
{
    debug_init_isviewer();
    debug_init_usblog();

    // The title opens and closes its own display (title_open, title_close).
    // newlib's own buffers, the first float it prints among them, come from
    // its pool (src/core/newlib_pool.c), so nothing is warmed up here.
    rdpq_init();
#ifdef RDP_LOG_FRAME
    rdpq_debug_start();
#endif
    joypad_init();
    // The ROM's filesystem: the scene's file (TITLE.md, "Step 2").
    dfs_init(DFS_DEFAULT_LOCATION);

    heap_line("before the title");
    title_open();
    heap_line("with the title open");

    for (;;) {
        joypad_poll();

        joypad_buttons_t pressed = joypad_get_buttons_pressed(JOYPAD_PORT_1);
        if (pressed.c_right)
            title_skip();

        perf_frame_begin();
        perf_wait_begin();
        surface_t *screen = display_get();
        perf_wait_end();
        title_frame(screen, NULL, NULL);
        perf_frame_end();

        // How fast it really draws, and where the time goes (an emulator's
        // count is the TV's 60 fields a second, whatever the program does):
        // every few seconds, in the log.
        perf_report_every(5000, " (capped)");

        if (pressed.start) {
            debugf("start pressed\n");
        }
    }
}
