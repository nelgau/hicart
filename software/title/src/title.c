#include <math.h>

#include <libdragon.h>
#include <GL/gl.h>
#include <GL/gl_integration.h>

#include "scene.h"
#include "title.h"
#include "umbrella.h"

// A first sketch: the umbrella spinning in the gallery, a box where the
// logo will go, and PRESS START blinking. The logo keeps its place whatever
// the scene, so scenes are composed around it.

// From art/title/scenes/ (the build turns each .glb into C): the gallery
// three ways, Claude's (Opus 5.5), Opus 5.6's and Fable 5.2's, from the
// same brief. Left and right on the D-pad go from one to the next, to
// compare them.
extern const scene_t scene_gallery;
extern const scene_t scene_gallery_opus;
extern const scene_t scene_gallery_fable;

static const scene_t *const SCENES[] = { &scene_gallery, &scene_gallery_opus, &scene_gallery_fable };
static const char *const SCENE_NAMES[] = { "Opus 5.5", "Opus 5.6", "Fable 5.2" };
#define SCENE_COUNT 3

// Which comes up first (the build can choose: make FIRST_SCENE=1).
#ifndef FIRST_SCENE
#define FIRST_SCENE 0
#endif

// For testing the change of scene: the build can make it happen by itself,
// every so many frames (make CFLAGS_EXTRA=-DSCENE_CYCLE_FRAMES=5).

// After a change of scene, its name shows for this many frames.
#define NAME_FRAMES 90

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

// The camera drifts, so the scene isn't still: it swings slowly from side
// to side round the umbrella, and a little up and down, at different
// rates. Degrees, and seconds for a whole swing.
#define SWAY_DEGREES 2.5f
#define SWAY_MS 14000
#define BOB_DEGREES 0.8f
#define BOB_MS 9000

// The umbrella's turn, once in this many milliseconds: by the clock, not
// the frame, so it turns at the same speed however fast the frames come.
// (It was 3 degrees a frame; at 60 frames a second, the speed first seen.)
#define SPIN_MS 2000

// How far through a cycle of `period` milliseconds the clock is, from 0 to
// 1. In whole milliseconds, so it stays exact however long the title runs.
static float phase(uint32_t now_ms, uint32_t period)
{
    return (float)(now_ms % period) / (float)period;
}

// PRESS START is shown for this many frames, then hidden as many.
#define BLINK_FRAMES 30

static rdpq_font_t *font;
static int frame;
static int scene_index;
static scene_ready_t ready[SCENE_COUNT];
static int name_frames_left;

void title_open(void)
{
    font = rdpq_font_load_builtin(FONT_BUILTIN_DEBUG_MONO);
    rdpq_font_style(font, 0, &(rdpq_fontstyle_t){ .color = RGBA32(0x30, 0x30, 0x30, 0xff) });
    rdpq_text_register_font(FONT_TEXT, font);

    // All of them made ready at once, and kept so: changing scene is then
    // only a matter of which is drawn. (Closing a scene and opening it
    // again hung the RSP, in ares, after a few changes; why is still open.)
    for (int i = 0; i < SCENE_COUNT; i++) {
        scene_open(&ready[i], SCENES[i]);
    }
    scene_index = FIRST_SCENE;
    name_frames_left = NAME_FRAMES;
    umbrella_open();

    frame = 0;
}

static void draw_scene(void)
{
    glClearColor(GALLERY[0], GALLERY[1], GALLERY[2], GALLERY[3]);
    glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT);

    scene_look(&ready[scene_index]);

    // The drift: the world turned a little about the umbrella's centre is
    // the camera moved round it, still looking at it.
    uint32_t now_ms = get_ticks_ms();
    const float *umbrella = SCENES[scene_index]->umbrella;
    glTranslatef(umbrella[12], umbrella[13], umbrella[14]);
    glRotatef(SWAY_DEGREES * sinf(2.0f * (float)M_PI * phase(now_ms, SWAY_MS)), 0.0f, 1.0f, 0.0f);
    glRotatef(BOB_DEGREES * sinf(2.0f * (float)M_PI * phase(now_ms, BOB_MS)), 1.0f, 0.0f, 0.0f);
    glTranslatef(-umbrella[12], -umbrella[13], -umbrella[14]);

    glEnable(GL_DEPTH_TEST);
    scene_draw(&ready[scene_index]);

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
    glMultMatrixf(SCENES[scene_index]->umbrella);
    glRotatef(360.0f * phase(now_ms, SPIN_MS), 0.0f, 0.0f, 1.0f);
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

    if (name_frames_left > 0) {
        rdpq_text_print(&(rdpq_textparms_t){ .width = 320, .align = ALIGN_CENTER },
                        FONT_TEXT, 0, PRESS_START_Y - 12, SCENE_NAMES[scene_index]);
    }

    bool shown = (frame / BLINK_FRAMES) % 2 == 0;
    if (shown) {
        rdpq_text_print(&(rdpq_textparms_t){ .width = 320, .align = ALIGN_CENTER },
                        FONT_TEXT, 0, PRESS_START_Y, "PRESS START");
    }
}

static void change_scene(int step)
{
    scene_index = (scene_index + step + SCENE_COUNT) % SCENE_COUNT;
    name_frames_left = NAME_FRAMES;
    debugf("scene: %s\n", SCENE_NAMES[scene_index]);
}

void title_frame(void)
{
    frame++;
    if (name_frames_left > 0) {
        name_frames_left--;
    }

    joypad_buttons_t pressed = joypad_get_buttons_pressed(JOYPAD_PORT_1);
    if (pressed.d_right) {
        change_scene(+1);
    }
    if (pressed.d_left) {
        change_scene(-1);
    }
#ifdef SCENE_CYCLE_FRAMES
    if (frame % SCENE_CYCLE_FRAMES == 0) {
        change_scene(+1);
    }
#endif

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
    umbrella_close();
    for (int i = 0; i < SCENE_COUNT; i++) {
        scene_close(&ready[i]);
    }
    rdpq_text_unregister_font(FONT_TEXT);
    rdpq_font_free(font);
    font = NULL;
}
