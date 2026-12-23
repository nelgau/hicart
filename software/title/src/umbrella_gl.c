#include <GL/gl.h>

#include "umbrella.h"

// The canopy never changes (it turns by the matrix it's drawn in), so its
// vertices, normals and colours are worked out once, into a display list.
static GLuint canopy_list;

void umbrella_open(void)
{
    static umbrella_vertex_t vertices[UMBRELLA_VERTICES];
    umbrella_mesh(vertices);

    canopy_list = glGenLists(1);
    glNewList(canopy_list, GL_COMPILE);
    glBegin(GL_TRIANGLES);
    for (int i = 0; i < UMBRELLA_VERTICES; i++) {
        const umbrella_vertex_t *v = &vertices[i];
        if (v->shade == 1.0f) {
            glColor3ub(v->rgb[0], v->rgb[1], v->rgb[2]);
        } else {
            glColor3f(v->rgb[0] / 255.0f * v->shade, v->rgb[1] / 255.0f * v->shade, v->rgb[2] / 255.0f * v->shade);
        }
        glNormal3f(v->nx, v->ny, v->nz);
        glVertex3f(v->x, v->y, v->z);
    }
    glEnd();
    glEndList();
}

void umbrella_draw(void)
{
    glCallList(canopy_list);
}

void umbrella_close(void)
{
    glDeleteLists(canopy_list, 1);
}
