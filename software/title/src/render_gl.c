#include <libdragon.h>
#include <GL/gl.h>
#include <GL/gl_integration.h>

#include "render.h"
#include "scene_gl.h"
#include "umbrella.h"

const char *const RENDER_NAME = "GL";
const int RENDER_CAN = 0;

static const scene_t *scene;
static scene_ready_t ready;

void render_open(const scene_t *s)
{
    scene = s;
    gl_init();
    scene_open(&ready, scene);
    umbrella_open();
}

void render_frame(float sway, float bob, float spin, bool tiny, int parts, uint32_t now_ms)
{
    gl_context_begin();

    if (tiny) {
        glViewport(0, 0, RENDER_TINY_WIDTH, RENDER_TINY_HEIGHT);
        glScissor(0, 0, RENDER_TINY_WIDTH, RENDER_TINY_HEIGHT);
        glEnable(GL_SCISSOR_TEST);
    } else {
        glViewport(0, 0, 320, 240);
        glDisable(GL_SCISSOR_TEST);
    }

    glClearColor(RENDER_BACKGROUND[0], RENDER_BACKGROUND[1], RENDER_BACKGROUND[2], RENDER_BACKGROUND[3]);
    glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT);

    scene_look(&ready);

    // The drift: the world turned a little about the umbrella's centre is
    // the camera moved round it, still looking at it.
    const float *umbrella = scene->umbrella;
    glTranslatef(umbrella[12], umbrella[13], umbrella[14]);
    glRotatef(sway, 0.0f, 1.0f, 0.0f);
    glRotatef(bob, 1.0f, 0.0f, 0.0f);
    glTranslatef(-umbrella[12], -umbrella[13], -umbrella[14]);

    if (parts & RENDER_DEPTH) {
        glEnable(GL_DEPTH_TEST);
    }
    if (parts & RENDER_ROOM) {
        scene_draw(&ready, now_ms);
    }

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
    if ((parts & RENDER_UMBRELLA) && !scene->no_umbrella) {
        glPushMatrix();
        glMultMatrixf(scene->umbrella);
        glRotatef(spin, 0.0f, 0.0f, 1.0f);
        glShadeModel(GL_SMOOTH);
        umbrella_draw();
        glPopMatrix();
    }

    glDisable(GL_NORMALIZE);
    glDisable(GL_COLOR_MATERIAL);
    glDisable(GL_LIGHTING);

    glDisable(GL_DEPTH_TEST);

    gl_context_end();
}

void render_close(void)
{
    umbrella_close();
    scene_close(&ready);
    gl_close();
}
