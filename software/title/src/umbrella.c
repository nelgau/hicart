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

// How it's shaded, as in the Vine: each panel's middle keeps its full
// colour, alive; the shade is at the ribs, where the cloth sags away. So
// each panel has a line of points down its middle as well as its two ribs.
//
// The ribs are darker by this much, always.
#define RIB_SHADE 0.82f

// And the light, kept gentle: the normals lean as if the dome were part of
// a sphere this big (a little rounder than it is), so the panels brighten
// and dim a little as they go round; at a rib, the cloth also slopes
// towards the panel's middle, this much at the rim.
#define SHADING_SPHERE_RADIUS 1.6f
#define SAG_SLOPE 0.35f

// The normal at radius r, angle a; `sag` leans it sideways (towards
// increasing angle when positive), at a rib.
static void normal(float r, float a, float sag)
{
    float c = cosf(a), s = sinf(a);
    float up = sqrtf(SHADING_SPHERE_RADIUS * SHADING_SPHERE_RADIUS - r * r);
    float lean = sag * r / RING_RADIUS[RINGS - 1];
    float nx = r * c - lean * s;
    float ny = r * s + lean * c;
    float length = sqrtf(nx * nx + ny * ny + up * up);
    glNormal3f(nx / length, ny / length, up / length);
}

typedef struct {
    float x, y, z;
} point_t;

// A point of panel i on ring r: on its rib at angle a, or in its middle.
static point_t at(int r, float a)
{
    point_t p = { RING_RADIUS[r] * cosf(a), RING_RADIUS[r] * sinf(a), RING_HEIGHT[r] };
    return p;
}

static void rib_vertex(const unsigned char *rgb, int r, float a, float sag)
{
    glColor3f(rgb[0] / 255.0f * RIB_SHADE, rgb[1] / 255.0f * RIB_SHADE, rgb[2] / 255.0f * RIB_SHADE);
    normal(RING_RADIUS[r], a, sag);
    point_t p = at(r, a);
    glVertex3f(p.x, p.y, p.z);
}

// The middle of a panel's edge is on the straight line between its ribs
// (the rim is a 14-sided polygon, as on the real one).
static void middle_vertex(const unsigned char *rgb, int r, float a_middle)
{
    glColor3ub(rgb[0], rgb[1], rgb[2]);
    normal(RING_RADIUS[r], a_middle, 0.0f);
    float inward = cosf((float)M_PI / PANELS);
    point_t p = at(r, a_middle);
    glVertex3f(p.x * inward, p.y * inward, p.z);
}

static void tip_vertex(const unsigned char *rgb)
{
    glColor3ub(rgb[0], rgb[1], rgb[2]);
    normal(0.0f, 0.0f, 0.0f);
    glVertex3f(0.0f, 0.0f, RING_HEIGHT[0]);
}

// Each panel spans from its rib at a0 to the next at a1 (decreasing
// angles), in one colour: two triangles from the tip to the first ring,
// four from there to the rim.
static void panel(int i)
{
    const unsigned char *rgb = PANEL_RGB[i];
    float a0 = -2.0f * (float)M_PI * i / PANELS;
    float a1 = -2.0f * (float)M_PI * (i + 1) / PANELS;
    float am = (a0 + a1) / 2.0f;

    // Leaning towards the panel's middle: from a0, towards decreasing angle.
    float sag0 = -SAG_SLOPE, sag1 = +SAG_SLOPE;

    tip_vertex(rgb);
    rib_vertex(rgb, 1, a0, sag0);
    middle_vertex(rgb, 1, am);

    tip_vertex(rgb);
    middle_vertex(rgb, 1, am);
    rib_vertex(rgb, 1, a1, sag1);

    rib_vertex(rgb, 1, a0, sag0);
    rib_vertex(rgb, 2, a0, sag0);
    middle_vertex(rgb, 2, am);

    rib_vertex(rgb, 1, a0, sag0);
    middle_vertex(rgb, 2, am);
    middle_vertex(rgb, 1, am);

    middle_vertex(rgb, 1, am);
    middle_vertex(rgb, 2, am);
    rib_vertex(rgb, 2, a1, sag1);

    middle_vertex(rgb, 1, am);
    rib_vertex(rgb, 2, a1, sag1);
    rib_vertex(rgb, 1, a1, sag1);
}

void umbrella_draw(void)
{
    glBegin(GL_TRIANGLES);
    for (int i = 0; i < PANELS; i++)
        panel(i);
    glEnd();
}
