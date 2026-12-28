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

    display_init(RESOLUTION_320x240, DEPTH_16_BPP, 3, GAMMA_NONE,
                 FILTERS_RESAMPLE_ANTIALIAS_DEDITHER);

    // Every frame on screen for two of the TV's fields, evenly: on the cart
    // the galleries draw at 35 to 40 frames a second, so unlimited, some
    // frames stayed up for one field and some for two, and the motion
    // juddered. Half the TV's rate: 30 on NTSC, 25 on PAL.
    display_set_fps_limit(get_tv_type() == TV_PAL ? 25.0f : 30.0f);
    // A float printed once, now: the first time newlib prints one, it makes
    // the buffers its conversion needs and keeps them for good (200 bytes),
    // and the first is the frame-rate report, inside the title's memory
    // (VINES, rule 5; TITLE.md, "Step 3").
    char warm[16];
    snprintf(warm, sizeof warm, "%.1f", 30.5);

    // The depth buffer, now, with the display: libdragon makes it the first
    // time it's asked for, which would be the title's first frame, inside
    // the title's memory, and never given back (VINES, rule 5: lazy
    // allocations land inside a screen's memory; TITLE.md, "Step 3").
    display_get_zbuf();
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
        title_frame(screen, 1.0f);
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
