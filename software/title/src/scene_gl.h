// A scene drawn with libdragon's GL (scene_gl.c).
#ifndef SCENE_GL_H
#define SCENE_GL_H

#include <GL/gl.h>

#include "scene.h"

// Enough for any scene the brief allows (at most 4).
#define SCENE_MAX_TEXTURES 8
#define SCENE_MAX_MOVERS 4

// A scene made ready to draw: its textures loaded, its room worked out
// once into a display list.
typedef struct {
    const scene_t *scene;
    GLuint textures[SCENE_MAX_TEXTURES];
    GLuint room_lists[2];       // everything but the glass; the glass
    GLuint mover_lists[SCENE_MAX_MOVERS][2];
} scene_ready_t;

// Makes a scene ready (the GL context must be up).
void scene_open(scene_ready_t *ready, const scene_t *scene);

// Sets the projection and the camera, leaving the modelview matrix at the
// world's origin.
void scene_look(const scene_ready_t *ready);

// Draws the room, in the world as scene_look left it, and what moves in
// it, where it is at `now_ms`.
void scene_draw(const scene_ready_t *ready, uint32_t now_ms);

void scene_close(scene_ready_t *ready);

#endif
