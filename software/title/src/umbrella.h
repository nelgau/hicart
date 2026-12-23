// The umbrella: Alex's rainbow one, from his Vines of 2013-05-01 ("Beach
// ball of doom finds me a home!") and 2013-05-16. Fourteen panels, each a
// flat colour, as on the real one.
//
// Its shape is worked out here, once, as a list of triangles; whatever
// draws it (umbrella_gl.c, umbrella_t3d.c) turns that into its own form.
#ifndef UMBRELLA_H
#define UMBRELLA_H

#include <stdint.h>

#define UMBRELLA_PANELS 14

// Nine triangles a panel: three from the tip, six to the rim.
#define UMBRELLA_VERTICES (UMBRELLA_PANELS * 9 * 3)

// A point of the canopy: centred on the origin, facing +Z (its tip towards
// the viewer), one unit across. Its colour is the panel's, times `shade`
// (less than 1 at the ribs); its normal is for the light.
typedef struct {
    float x, y, z;
    float nx, ny, nz;
    uint8_t rgb[3];
    float shade;
} umbrella_vertex_t;

// The canopy, as triangles: each three vertices in a row are one.
void umbrella_mesh(umbrella_vertex_t vertices[UMBRELLA_VERTICES]);

// Drawing it: made ready once (the renderer must be up), then drawn in the
// current matrix.
void umbrella_open(void);
void umbrella_draw(void);
void umbrella_close(void);

#endif
