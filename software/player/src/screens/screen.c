#include <libdragon.h>

#include "screens/screen.h"
#include "screens/sound.h"
#include "screens/title.h"
#include "core/speaker.h"

// See screen.h.

const rdpq_textparms_t screen_centered = {
    .width = 320,
    .align = ALIGN_CENTER,
};

void screens_init(void) {
    rdpq_text_register_font(SCREEN_FONT, rdpq_font_load_builtin(FONT_BUILTIN_DEBUG_MONO));
    sound_init();
    title_init();
}

void screen_open(void) {
    display_init(RESOLUTION_320x240, DEPTH_32_BPP, 2, GAMMA_NONE, FILTERS_RESAMPLE);
}

void screen_close(void) {
    rspq_wait();
    display_close();
}

surface_t *screen_framebuffer(void) {
    surface_t *fb;
    do {
        speaker_mix();
        fb = display_try_get();
    } while (fb == NULL);
    return fb;
}
