#include <libdragon.h>

#include "screens/bars.h"
#include "screens/input.h"
#include "screens/screen.h"

// See bars.h.

#define BAR_COUNT   8
#define BAR_WIDTH   40      // 320 / 8

// 75% bars, in the standard order.
static const color_t full[BAR_COUNT] = {
    {191, 191, 191, 255}, {191, 191, 0, 255}, {0, 191, 191, 255}, {0, 191, 0, 255},
    {191, 0, 191, 255},   {191, 0, 0, 255},   {0, 0, 191, 255},   {0, 0, 0, 255},
};

// The same bars with a quarter of their color, each keeping its brightness:
// Y + (C - Y) / 4, with Rec. 601's Y, rounded. For whether weak color is
// lost where strong color isn't (it wasn't, on 2027-01-01).
static const color_t pastel[BAR_COUNT] = {
    {191, 191, 191, 255}, {175, 175, 127, 255}, {100, 148, 148, 255}, {84, 132, 84, 255},
    {107, 59, 107, 255},  {91, 43, 43, 255},    {16, 16, 64, 255},    {0, 0, 0, 255},
};

// The VI's fourteen registers, as the hardware holds them (not libdragon's
// copy of what it meant to write).
static void log_vi(void)
{
    debugf("bars: TV %s\n", get_tv_type() == TV_PAL ? "PAL" : get_tv_type() == TV_MPAL ? "MPAL" : "NTSC");
    for (int i = 0; i < 14; i++)
        debugf("bars: VI[%2d] %08lx\n", i, (unsigned long)VI_REGISTERS[i]);
}

static void draw(const color_t *bars)
{
    surface_t *fb = screen_framebuffer();
    rdpq_attach(fb, NULL);
    rdpq_set_mode_fill(bars[0]);
    for (int i = 0; i < BAR_COUNT; i++) {
        rdpq_set_fill_color(bars[i]);
        rdpq_fill_rectangle(i * BAR_WIDTH, 0, (i + 1) * BAR_WIDTH, 240);
    }
    rdpq_detach_show();
}

void bars_play(void)
{
    // 32 bits, so the colors are exactly these (no dither), and no gamma,
    // as the Vines' display.
    display_init(RESOLUTION_320x240, DEPTH_32_BPP, 2, GAMMA_NONE, FILTERS_RESAMPLE);
    // The registers once the display's settings have reached the VI: a
    // frame or two after display_init.
    draw(full);
    draw(full);
    log_vi();

    bool pastels = false;
    for (;;) {
        joypad_buttons_t pressed = input_pressed();
        if (pressed.a) {
            pastels = !pastels;
            debugf("bars: %s\n", pastels ? "pastel" : "full");
        }
        draw(pastels ? pastel : full);
    }
}
