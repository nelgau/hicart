#include <math.h>

#include <GL/gl.h>

#include "umbrella.h"

#define PANELS 14

// Clockwise as you face it, from the black panel on; sampled from a frame
// of the 2013-05-16 Vine, at each panel's middle.
static const unsigned char PANEL_RGB[PANELS][3] = {
    { 0x17, 0x1b, 0x23 },   // black
    { 0xaa, 0x45, 0x75 },   // pink
    { 0x3f, 0x0b, 0x18 },   // maroon
    { 0x49, 0x09, 0x14 },   // wine
    { 0xa1, 0x16, 0x18 },   // red
    { 0xbf, 0x6a, 0x10 },   // orange
    { 0xb7, 0xaf, 0x39 },   // ochre
    { 0xc5, 0xd1, 0x56 },   // pale yellow
    { 0xcd, 0xdb, 0x32 },   // lemon
    { 0x85, 0xd7, 0x7c },   // light green
    { 0x2d, 0x7b, 0x82 },   // teal
    { 0x8f, 0xc4, 0xe3 },   // light blue
    { 0x1d, 0x63, 0xbd },   // blue
    { 0x0b, 0x42, 0x9f },   // deep blue
};

// The canopy's profile, from the tip out: a shallow dome, as an umbrella
// is seen from the front. Radius, then height towards the viewer.
#define RINGS 3
static const float RING_RADIUS[RINGS] = { 0.0f, 0.30f, 0.50f };
static const float RING_HEIGHT[RINGS] = { 0.12f, 0.08f, 0.0f };

// How the light falls on it: the normals are bent more than the shallow
// dome itself, as if it were part of a sphere this big, so the panels turn
// lighter and darker as they go round.
#define SHADING_SPHERE_RADIUS 0.8f

// And across each panel: the cloth sags between two ribs, so near a rib it
// slopes down towards the panel's middle. This much, at the rim.
#define SAG_SLOPE 0.3f

// The normal at a point on rib angle a, ring radius r, for the panel that
// lies towards `side` (+1: increasing angle, -1: decreasing) of that rib.
static void normal(float r, float a, float side)
{
    float c = cosf(a), s = sinf(a);
    float up = sqrtf(SHADING_SPHERE_RADIUS * SHADING_SPHERE_RADIUS - r * r);
    float sag = SAG_SLOPE * r / RING_RADIUS[RINGS - 1];
    float nx = r * c + sag * side * -s;
    float ny = r * s + sag * side * c;
    float length = sqrtf(nx * nx + ny * ny + up * up);
    glNormal3f(nx / length, ny / length, up / length);
}

// Each panel spans its rib to the next, in one colour; the light shades it.
static void panel(int i)
{
    float a0 = -2.0f * (float)M_PI * i / PANELS;
    float a1 = -2.0f * (float)M_PI * (i + 1) / PANELS;
    float c0 = cosf(a0), s0 = sinf(a0);
    float c1 = cosf(a1), s1 = sinf(a1);

    glColor3ub(PANEL_RGB[i][0], PANEL_RGB[i][1], PANEL_RGB[i][2]);

    for (int r = 0; r < RINGS - 1; r++) {
        float ri = RING_RADIUS[r], ro = RING_RADIUS[r + 1];
        float hi = RING_HEIGHT[r], ho = RING_HEIGHT[r + 1];

        // The panel lies from rib a0 towards a1, at decreasing angles.
        normal(ri, a0, -1.0f);
        glVertex3f(ri * c0, ri * s0, hi);
        normal(ro, a0, -1.0f);
        glVertex3f(ro * c0, ro * s0, ho);
        normal(ro, a1, +1.0f);
        glVertex3f(ro * c1, ro * s1, ho);

        if (r > 0) {
            normal(ri, a0, -1.0f);
            glVertex3f(ri * c0, ri * s0, hi);
            normal(ro, a1, +1.0f);
            glVertex3f(ro * c1, ro * s1, ho);
            normal(ri, a1, +1.0f);
            glVertex3f(ri * c1, ri * s1, hi);
        }
    }
}

void umbrella_draw(void)
{
    glBegin(GL_TRIANGLES);
    for (int i = 0; i < PANELS; i++)
        panel(i);
    glEnd();
}
