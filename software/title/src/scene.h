// A scene for the title screen: a room, made elsewhere as a .glb and turned
// into C by scripts/glb2c.py (the rules are art/scenes/REQUIREMENTS.md). Its
// triangles are already in world space, coloured with their shading baked
// in; a few carry a grey texture, multiplied by those colours. The scene
// brings its camera, and the place where the umbrella goes.
#ifndef SCENE_H
#define SCENE_H

#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>

#include <GL/gl.h>

typedef struct {
    int width, height;
    const uint8_t *texels;      // grey, 0 to 255, row by row (I8)
    bool repeat_s, repeat_t;
    bool mirror_s, mirror_t;
    bool nearest;               // nearest texel, not the N64's bilinear
} scene_texture_t;

typedef struct {
    const float *positions;     // x, y, z for each vertex, in metres
    const uint8_t *colours;     // r, g, b, a for each vertex (sRGB)
    const float *texcoords;     // s, t for each vertex, or NULL
    const uint16_t *indices;    // three for each triangle
    int vertex_count;
    int index_count;
    int texture;                // in the scene's textures, or -1 for none
} scene_mesh_t;

typedef struct {
    const scene_mesh_t *meshes;
    int mesh_count;
    const scene_texture_t *textures;
    int texture_count;

    // The camera: its lens, and the world as it sees it (column-major, for
    // glLoadMatrixf).
    float yfov_degrees;
    float aspect;
    float znear, zfar;
    float view[16];

    // Where the umbrella goes: the canopy's centre, facing its local +Z
    // (column-major, for glMultMatrixf).
    float umbrella[16];
} scene_t;

// Enough for any scene the brief allows (at most 4).
#define SCENE_MAX_TEXTURES 8

// A scene made ready to draw: its textures loaded, its room worked out
// once into a display list.
typedef struct {
    const scene_t *scene;
    GLuint textures[SCENE_MAX_TEXTURES];
    GLuint room_list;
} scene_ready_t;

// Makes a scene ready (the GL context must be up).
void scene_open(scene_ready_t *ready, const scene_t *scene);

// Sets the projection and the camera, leaving the modelview matrix at the
// world's origin.
void scene_look(const scene_ready_t *ready);

// Draws the room, in the world as scene_look left it.
void scene_draw(const scene_ready_t *ready);

void scene_close(scene_ready_t *ready);

#endif
