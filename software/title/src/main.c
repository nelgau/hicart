#include <unistd.h>

#include <libdragon.h>
#include <GL/gl.h>
#include <GL/gl_integration.h>

#include "perf.h"
#include "title.h"

// The title screen, on its own, so it can be made without the player's
// constraints (memory first), and then moved into the player.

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
    // juddered. Half the TV's rate: 30 on NTSC, 25 on PAL. Z lifts the cap
    // and puts it back, to measure how fast it can go.
    float fps_cap = get_tv_type() == TV_PAL ? 25.0f : 30.0f;
    bool capped = true;
    display_set_fps_limit(fps_cap);
    rdpq_init();
    gl_init();
    joypad_init();

    heap_line("before the title");
    title_open();
    heap_line("with the title open");

    for (;;) {
        joypad_poll();

        perf_frame_begin();
        title_frame();
        perf_frame_end();

        // How fast it really draws, and where the time goes (an emulator's
        // count is the TV's 60 fields a second, whatever the program does):
        // every few seconds, in the log.
        perf_report_every(5000, capped ? " (capped)" : " (uncapped)");

        joypad_buttons_t pressed = joypad_get_buttons_pressed(JOYPAD_PORT_1);
        if (pressed.z) {
            capped = !capped;
            display_set_fps_limit(capped ? fps_cap : 0.0f);
            debugf("frame-rate cap %s\n", capped ? "on" : "off");
        }
        if (pressed.start) {
            debugf("start pressed\n");
        }
    }
}
