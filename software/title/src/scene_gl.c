#include <libdragon.h>
#include <GL/gl.h>
#include <GL/gl_integration.h>
#include <GL/glu.h>

#include "scene_gl.h"

static void draw_meshes(const scene_ready_t *ready, int mover, bool glass);

static rdpq_texparms_t texture_parms(const scene_texture_t *texture)
{
    rdpq_texparms_t parms = { 0 };
    parms.s.repeats = texture->repeat_s ? REPEAT_INFINITE : 1;
    parms.t.repeats = texture->repeat_t ? REPEAT_INFINITE : 1;
    parms.s.mirror = texture->mirror_s ? MIRROR_REPEAT : MIRROR_NONE;
    parms.t.mirror = texture->mirror_t ? MIRROR_REPEAT : MIRROR_NONE;
    return parms;
}

void scene_open(scene_ready_t *ready, const scene_t *scene)
{
    assertf(scene->texture_count <= SCENE_MAX_TEXTURES, "%d textures, more than %d",
            scene->texture_count, SCENE_MAX_TEXTURES);
    assertf(scene->mover_count <= SCENE_MAX_MOVERS, "%d movers, more than %d",
            scene->mover_count, SCENE_MAX_MOVERS);
    ready->scene = scene;
    if (scene->texture_count > 0) {
        glGenTextures(scene->texture_count, ready->textures);
    for (int i = 0; i < scene->texture_count; i++) {
        const scene_texture_t *texture = &scene->textures[i];
        // The texels stay where they are, in the program's data: GL keeps a
        // reference to them, not a copy.
        tex_format_t format = texture->colour ? FMT_RGBA16 : FMT_I8;
        surface_t surface = surface_make((void *)texture->texels, format, texture->width, texture->height,
                                         TEX_FORMAT_PIX2BYTES(format, texture->width));
        rdpq_texparms_t parms = texture_parms(texture);
        GLenum filter = texture->nearest ? GL_NEAREST : GL_LINEAR;

        glBindTexture(GL_TEXTURE_2D, ready->textures[i]);
        glSurfaceTexImageN64(GL_TEXTURE_2D, 0, &surface, &parms);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, filter);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, filter);
        }
    }

    // The room never changes, so its drawing is worked out once, into a
    // display list, and replayed each frame; and each mover's, in its own
    // frame, replayed where it is. Glass has lists of its own, drawn after
    // everything else, the movers too: drawn before them, it would be drawn
    // over by what moves behind it.
    for (int m = 0; m <= scene->mover_count; m++) {
        GLuint *lists = m == 0 ? ready->room_lists : ready->mover_lists[m - 1];
        for (int glass = 0; glass < 2; glass++) {
            lists[glass] = glGenLists(1);
            glNewList(lists[glass], GL_COMPILE);
            draw_meshes(ready, m, glass);
            glEndList();
        }
    }
}

void scene_look(const scene_ready_t *ready)
{
    const scene_t *scene = ready->scene;
    glMatrixMode(GL_PROJECTION);
    glLoadIdentity();
    gluPerspective(scene->yfov_degrees, scene->aspect, scene->znear, scene->zfar);

    glMatrixMode(GL_MODELVIEW);
    glLoadMatrixf(scene->view);
}

// The meshes on one mover (0: the room, still): its glass, or the rest.
static void draw_meshes(const scene_ready_t *ready, int mover, bool glass)
{
    const scene_t *scene = ready->scene;
    // Floors and walls seen at a slant need their textures in perspective.
    glHint(GL_PERSPECTIVE_CORRECTION_HINT, GL_NICEST);
    glShadeModel(GL_SMOOTH);
    glEnableClientState(GL_VERTEX_ARRAY);
    glEnableClientState(GL_COLOR_ARRAY);

    // Glass is blended with what's already drawn behind it, and writes no
    // depth, so it hides nothing.
    for (int i = 0; i < scene->mesh_count; i++) {
        const scene_mesh_t *mesh = &scene->meshes[i];
        if (mesh->mover != mover || mesh->glass != glass)
            continue;
        if (mesh->glass) {
            glEnable(GL_BLEND);
            glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA);
            glDepthMask(GL_FALSE);
        } else {
            glDisable(GL_BLEND);
            glDepthMask(GL_TRUE);
        }

        glVertexPointer(3, GL_FLOAT, 0, mesh->positions);
        glColorPointer(4, GL_UNSIGNED_BYTE, 0, mesh->colours);

        if (mesh->texture >= 0) {
            glEnable(GL_TEXTURE_2D);
            glBindTexture(GL_TEXTURE_2D, ready->textures[mesh->texture]);
            glEnableClientState(GL_TEXTURE_COORD_ARRAY);
            glTexCoordPointer(2, GL_FLOAT, 0, mesh->texcoords);
        } else {
            glDisable(GL_TEXTURE_2D);
            glDisableClientState(GL_TEXTURE_COORD_ARRAY);
        }
        // Cut out: where the texture isn't there, nothing is drawn.
        if (mesh->texture >= 0 && scene->textures[mesh->texture].cutout) {
            glEnable(GL_ALPHA_TEST);
            glAlphaFunc(GL_GREATER, 0.5f);
        } else {
            glDisable(GL_ALPHA_TEST);
        }

        glDrawElements(GL_TRIANGLES, mesh->index_count, GL_UNSIGNED_SHORT, mesh->indices);
    }

    glDisable(GL_BLEND);
    glDepthMask(GL_TRUE);
    glDisable(GL_ALPHA_TEST);
    glDisable(GL_TEXTURE_2D);
    glDisableClientState(GL_TEXTURE_COORD_ARRAY);
    glDisableClientState(GL_COLOR_ARRAY);
    glDisableClientState(GL_VERTEX_ARRAY);
}

void scene_draw(const scene_ready_t *ready, uint32_t now_ms)
{
    const scene_t *scene = ready->scene;
    // Everything but the glass, then the glass.
    for (int glass = 0; glass < 2; glass++) {
        glCallList(ready->room_lists[glass]);
        for (int m = 0; m < scene->mover_count; m++) {
            float degrees, roll, slide;
            scene_mover_pose(&scene->movers[m], now_ms, &degrees, &roll, &slide);
            glPushMatrix();
            glMultMatrixf(scene->movers[m].matrix);
            glTranslatef(slide, 0.0f, roll);
            glRotatef(degrees, 1.0f, 0.0f, 0.0f);
            glCallList(ready->mover_lists[m][glass]);
            glPopMatrix();
        }
    }
}

void scene_close(scene_ready_t *ready)
{
    const scene_t *scene = ready->scene;
    glDeleteLists(ready->room_lists[0], 1);
    glDeleteLists(ready->room_lists[1], 1);
    for (int m = 0; m < scene->mover_count; m++) {
        glDeleteLists(ready->mover_lists[m][0], 1);
        glDeleteLists(ready->mover_lists[m][1], 1);
    }
    if (scene->texture_count > 0) {
        glDeleteTextures(scene->texture_count, ready->textures);
    }
}
