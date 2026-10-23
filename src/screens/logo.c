#include <libdragon.h>

#include "screens/logo.h"
#include "screens/screen.h"

// See logo.h.

#define LOGO_MS     2000    // how long the logo is up
#define LOGO_Y      124     // the mark's baseline: the middle of 240 lines

void logo_play(void) {
    uint64_t shown_at = get_ticks_ms();
    while (get_ticks_ms() - shown_at < LOGO_MS) {
        surface_t *fb = screen_framebuffer();
        rdpq_attach_clear(fb, NULL);
        rdpq_text_print(&screen_centered, SCREEN_FONT, 0, LOGO_Y, "nelgau");
        rdpq_detach_show();
    }
}
