#include <math.h>

#include <libdragon.h>
#include <GL/gl.h>
#include <GL/gl_integration.h>

#include "title.h"
#include "umbrella.h"

// A first sketch: the umbrella spinning in a light grey room, a box where
// the logo will go, and PRESS START blinking. The logo keeps its place
// whatever the scene, so scenes are composed around it.

#define FONT_TEXT 1

// The gallery's light grey, from the 2013-05-16 Vine's walls.
static const float GALLERY[4] = { 0.86f, 0.86f, 0.85f, 1.0f };

// Where the logo goes, and PRESS START.
#define LOGO_X0 40
#define LOGO_Y0 16
#define LOGO_X1 280
#define LOGO_Y1 60
#define PRESS_START_Y 216

// The umbrella's turn each frame, in degrees.
#define SPIN_PER_FRAME 3.0f

// PRESS START is shown for this many frames, then hidden as many.
#define BLINK_FRAMES 30

static rdpq_font_t *font;
static float spin;
static int frame;

void title_open(void)
{
    font = rdpq_font_load_builtin(FONT_BUILTIN_DEBUG_MONO);
    rdpq_font_style(font, 0, &(rdpq_fontstyle_t){ .color = RGBA32(0x30, 0x30, 0x30, 0xff) });
    rdpq_text_register_font(FONT_TEXT, font);

    spin = 0.0f;
    frame = 0;
}

static void draw_scene(void)
{
    glClearColor(GALLERY[0], GALLERY[1], GALLERY[2], GALLERY[3]);
    glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT);

    // A 50-degree lens, the screen's 4:3.
    float near = 1.0f, far = 20.0f;
    float half_h = near * tanf(25.0f * (float)M_PI / 180.0f);
    float half_w = half_h * 4.0f / 3.0f;
    glMatrixMode(GL_PROJECTION);
    glLoadIdentity();
    glFrustum(-half_w, half_w, -half_h, half_h, near, far);

    // The camera a little below the umbrella's middle, looking at it.
    glMatrixMode(GL_MODELVIEW);
    glLoadIdentity();
    glTranslatef(0.0f, -0.12f, -2.2f);
    glRotatef(-8.0f, 1.0f, 0.0f, 0.0f);
    glScalef(1.15f, 1.15f, 1.15f);
    glRotatef(spin, 0.0f, 0.0f, 1.0f);

    glEnable(GL_DEPTH_TEST);
    glShadeModel(GL_FLAT);
    umbrella_draw();
    glDisable(GL_DEPTH_TEST);
}

static void draw_overlay(void)
{
    // The logo's place, outlined until there's a logo.
    rdpq_set_mode_fill(RGBA32(0x90, 0x90, 0x90, 0xff));
    rdpq_fill_rectangle(LOGO_X0, LOGO_Y0, LOGO_X1, LOGO_Y0 + 1);
    rdpq_fill_rectangle(LOGO_X0, LOGO_Y1 - 1, LOGO_X1, LOGO_Y1);
    rdpq_fill_rectangle(LOGO_X0, LOGO_Y0, LOGO_X0 + 1, LOGO_Y1);
    rdpq_fill_rectangle(LOGO_X1 - 1, LOGO_Y0, LOGO_X1, LOGO_Y1);

    bool shown = (frame / BLINK_FRAMES) % 2 == 0;
    if (shown) {
        rdpq_text_print(&(rdpq_textparms_t){ .width = 320, .align = ALIGN_CENTER },
                        FONT_TEXT, 0, PRESS_START_Y, "PRESS START");
    }
}

void title_frame(void)
{
    spin += SPIN_PER_FRAME;
    frame++;

    surface_t *disp = display_get();
    rdpq_attach(disp, display_get_zbuf());

    gl_context_begin();
    draw_scene();
    gl_context_end();

    draw_overlay();

    rdpq_detach_show();
}

void title_close(void)
{
    rdpq_text_unregister_font(FONT_TEXT);
    rdpq_font_free(font);
    font = NULL;
}
