#include <libdragon.h>
#include <GL/gl.h>
#include <GL/gl_integration.h>
#include <GL/glu.h>

#include "scene.h"

// Enough for any scene the brief allows (at most 4).
#define MAX_TEXTURES 8

static GLuint texture_names[MAX_TEXTURES];

// The room never changes, so its drawing is worked out once, into a display
// list, and replayed each frame.
static GLuint room_list;

static void draw_meshes(const scene_t *scene);

static rdpq_texparms_t texture_parms(const scene_texture_t *texture)
{
    rdpq_texparms_t parms = { 0 };
    parms.s.repeats = texture->repeat_s ? REPEAT_INFINITE : 1;
    parms.t.repeats = texture->repeat_t ? REPEAT_INFINITE : 1;
    parms.s.mirror = texture->mirror_s ? MIRROR_REPEAT : MIRROR_NONE;
    parms.t.mirror = texture->mirror_t ? MIRROR_REPEAT : MIRROR_NONE;
    return parms;
}

void scene_open(const scene_t *scene)
{
    assertf(scene->texture_count <= MAX_TEXTURES, "%d textures, more than %d",
            scene->texture_count, MAX_TEXTURES);
    if (scene->texture_count > 0) {
        glGenTextures(scene->texture_count, texture_names);
    for (int i = 0; i < scene->texture_count; i++) {
        const scene_texture_t *texture = &scene->textures[i];
        // The texels stay where they are, in the program's data: GL keeps a
        // reference to them, not a copy.
        surface_t surface = surface_make((void *)texture->texels, FMT_I8,
                                         texture->width, texture->height, texture->width);
        rdpq_texparms_t parms = texture_parms(texture);
        GLenum filter = texture->nearest ? GL_NEAREST : GL_LINEAR;

        glBindTexture(GL_TEXTURE_2D, texture_names[i]);
        glSurfaceTexImageN64(GL_TEXTURE_2D, 0, &surface, &parms);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, filter);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, filter);
        }
    }

    room_list = glGenLists(1);
    glNewList(room_list, GL_COMPILE);
    draw_meshes(scene);
    glEndList();
}

void scene_look(const scene_t *scene)
{
    glMatrixMode(GL_PROJECTION);
    glLoadIdentity();
    gluPerspective(scene->yfov_degrees, scene->aspect, scene->znear, scene->zfar);

    glMatrixMode(GL_MODELVIEW);
    glLoadMatrixf(scene->view);
}

static void draw_meshes(const scene_t *scene)
{
    // Floors and walls seen at a slant need their textures in perspective.
    glHint(GL_PERSPECTIVE_CORRECTION_HINT, GL_NICEST);
    glShadeModel(GL_SMOOTH);
    glEnableClientState(GL_VERTEX_ARRAY);
    glEnableClientState(GL_COLOR_ARRAY);

    for (int i = 0; i < scene->mesh_count; i++) {
        const scene_mesh_t *mesh = &scene->meshes[i];

        glVertexPointer(3, GL_FLOAT, 0, mesh->positions);
        glColorPointer(4, GL_UNSIGNED_BYTE, 0, mesh->colours);

        if (mesh->texture >= 0) {
            glEnable(GL_TEXTURE_2D);
            glBindTexture(GL_TEXTURE_2D, texture_names[mesh->texture]);
            glEnableClientState(GL_TEXTURE_COORD_ARRAY);
            glTexCoordPointer(2, GL_FLOAT, 0, mesh->texcoords);
        } else {
            glDisable(GL_TEXTURE_2D);
            glDisableClientState(GL_TEXTURE_COORD_ARRAY);
        }

        glDrawElements(GL_TRIANGLES, mesh->index_count, GL_UNSIGNED_SHORT, mesh->indices);
    }

    glDisable(GL_TEXTURE_2D);
    glDisableClientState(GL_TEXTURE_COORD_ARRAY);
    glDisableClientState(GL_COLOR_ARRAY);
    glDisableClientState(GL_VERTEX_ARRAY);
}

void scene_draw(const scene_t *scene)
{
    glCallList(room_list);
}

void scene_close(const scene_t *scene)
{
    glDeleteLists(room_list, 1);
    if (scene->texture_count > 0) {
        glDeleteTextures(scene->texture_count, texture_names);
    }
}
