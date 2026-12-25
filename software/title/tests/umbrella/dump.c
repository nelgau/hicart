// umbrella.c's canopy, printed: each vertex's position and normal (as the
// floats umbrella.c makes them, exactly) and its colour as umbrella_t3d.c
// gives it to Tiny3D (the panel's, times its shade, rounded).
#include <stdint.h>
#include <stdio.h>

#include "umbrella.h"

int main(void)
{
    static umbrella_vertex_t v[UMBRELLA_VERTICES];
    umbrella_mesh(v);
    for (int i = 0; i < UMBRELLA_VERTICES; i++) {
        uint32_t r = (uint32_t)(v[i].rgb[0] * v[i].shade + 0.5f);
        uint32_t g = (uint32_t)(v[i].rgb[1] * v[i].shade + 0.5f);
        uint32_t b = (uint32_t)(v[i].rgb[2] * v[i].shade + 0.5f);
        printf("%a %a %a %a %a %a %u %u %u\n", v[i].x, v[i].y, v[i].z, v[i].nx, v[i].ny, v[i].nz, r, g, b);
    }
    return 0;
}
