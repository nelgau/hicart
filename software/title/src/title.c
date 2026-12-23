#include <libdragon.h>
#include <GL/gl.h>
#include <GL/gl_integration.h>

#include "scene.h"
#include "title.h"
#include "umbrella.h"

// A first sketch: the umbrella spinning in the gallery, a box where the
// logo will go, and PRESS START blinking. The logo keeps its place whatever
// the scene, so scenes are composed around it.

// From art/title/scenes/gallery.glb (the build turns it into C).
extern const scene_t scene_gallery;

#define FONT_TEXT 1

// Behind everything, if the scene ever leaves a gap: the gallery's light
// grey, from the 2013-05-16 Vine's walls.
static const float GALLERY[4] = { 0.86f, 0.86f, 0.85f, 1.0f };

// Where the logo goes, and PRESS START.
#define LOGO_X0 40
#define LOGO_Y0 16
#define LOGO_X1 280
#define LOGO_Y1 60
#define PRESS_START_Y 216

// The light on the umbrella (the room's light is baked into the room): from
// above, a little in front and to the right, in the scene's world (+Y up,
// +Z towards the camera). Gentle, as the gallery's light was: a panel
// facing the camera keeps its full colour (GL's own ambient 0.2, plus 0.6,
// plus 0.37 of the light, which meets it at 0.55), and one facing away
// keeps 80% of it.
static const float LIGHT_DIRECTION[4] = { 0.4f, 1.0f, 0.7f, 0.0f };
static const float LIGHT_AMBIENT[4] = { 0.6f, 0.6f, 0.6f, 1.0f };
static const float LIGHT_DIFFUSE[4] = { 0.37f, 0.37f, 0.37f, 1.0f };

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

    scene_open(&scene_gallery);

    spin = 0.0f;
    frame = 0;
}

static void draw_scene(void)
{
    glClearColor(GALLERY[0], GALLERY[1], GALLERY[2], GALLERY[3]);
    glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT);

    scene_look(&scene_gallery);

    glEnable(GL_DEPTH_TEST);
    scene_draw(&scene_gallery);

    // The light, set where the camera has left the world, so it stays put
    // as the umbrella turns under it.
    glLightfv(GL_LIGHT0, GL_POSITION, LIGHT_DIRECTION);
    glLightfv(GL_LIGHT0, GL_AMBIENT, LIGHT_AMBIENT);
    glLightfv(GL_LIGHT0, GL_DIFFUSE, LIGHT_DIFFUSE);
    glEnable(GL_LIGHT0);
    glEnable(GL_LIGHTING);
    glEnable(GL_COLOR_MATERIAL);
    glColorMaterial(GL_FRONT_AND_BACK, GL_AMBIENT_AND_DIFFUSE);
    glEnable(GL_NORMALIZE);

    // The umbrella, where the scene puts it, turning about its own axis.
    glPushMatrix();
    glMultMatrixf(scene_gallery.umbrella);
    glRotatef(spin, 0.0f, 0.0f, 1.0f);
    glShadeModel(GL_SMOOTH);
    umbrella_draw();
    glPopMatrix();

    glDisable(GL_NORMALIZE);
    glDisable(GL_COLOR_MATERIAL);
    glDisable(GL_LIGHTING);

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
    scene_close(&scene_gallery);
    rdpq_text_unregister_font(FONT_TEXT);
    rdpq_font_free(font);
    font = NULL;
}
