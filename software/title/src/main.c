#include <unistd.h>

#include <libdragon.h>
#include <GL/gl.h>
#include <GL/gl_integration.h>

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
    // juddered. Half the TV's rate: 30 on NTSC, 25 on PAL.
    display_set_fps_limit(get_tv_type() == TV_PAL ? 25.0f : 30.0f);
    rdpq_init();
    gl_init();
    joypad_init();

    heap_line("before the title");
    title_open();
    heap_line("with the title open");

    // How fast it really draws (an emulator's count is the TV's 60 fields a
    // second, whatever the program does): every few seconds, in the log.
    uint32_t since = get_ticks_ms();
    int frames = 0;

    for (;;) {
        joypad_poll();
        title_frame();

        frames++;
        uint32_t now = get_ticks_ms();
        if (now - since >= 5000) {
            debugf("%.1f frames a second\n", frames * 1000.0f / (now - since));
            since = now;
            frames = 0;
        }

        joypad_buttons_t pressed = joypad_get_buttons_pressed(JOYPAD_PORT_1);
        if (pressed.start) {
            debugf("start pressed\n");
        }
    }
}
