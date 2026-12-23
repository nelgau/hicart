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

// How it's shaded, as in the Vine: each panel keeps its full colour, alive,
// across nearly all its width; the shade is a narrow band along each rib,
// where the cloth sags away. So each panel is a bright triangle inside it,
// with a thin dim strip down either side. On each ring, four points across
// the panel: its rib, the band's inner edge, the other band's, the next rib.
//
// The bands take this much of the panel's width, each side.
#define RIB_BAND 0.12f

// The ribs are darker by this much.
#define RIB_SHADE 0.8f

// And the light, kept gentle: the normals lean as if the dome were part of
// a sphere this big (a little rounder than it is), so the panels brighten
// and dim a little as they go round; at a rib, the cloth also slopes
// towards the panel's middle, this much at the rim.
#define SHADING_SPHERE_RADIUS 1.6f
#define SAG_SLOPE 0.35f

// The normal at (x, y) on the canopy; `sag` leans it sideways (towards
// increasing angle when positive), at a rib.
static void normal(float x, float y, float sag)
{
    float r = sqrtf(x * x + y * y);
    float up = sqrtf(SHADING_SPHERE_RADIUS * SHADING_SPHERE_RADIUS - r * r);
    float lean = sag / RING_RADIUS[RINGS - 1];
    float nx = x - lean * y;
    float ny = y + lean * x;
    float length = sqrtf(nx * nx + ny * ny + up * up);
    glNormal3f(nx / length, ny / length, up / length);
}

// A point on ring r of a panel, a fraction t of the way across it, on the
// straight line from its rib at a0 to its rib at a1 (the rim is a 14-sided
// polygon, as on the real one). On a rib (t = 0 or 1) it's in the shade.
static void vertex(const unsigned char *rgb, int r, float a0, float a1, float t)
{
    float x = RING_RADIUS[r] * ((1.0f - t) * cosf(a0) + t * cosf(a1));
    float y = RING_RADIUS[r] * ((1.0f - t) * sinf(a0) + t * sinf(a1));

    if (t == 0.0f || t == 1.0f) {
        // Leaning towards the panel's middle: from a0, towards decreasing
        // angle; from a1, towards increasing.
        float sag = (t == 0.0f ? -SAG_SLOPE : SAG_SLOPE) * RING_RADIUS[r];
        glColor3f(rgb[0] / 255.0f * RIB_SHADE, rgb[1] / 255.0f * RIB_SHADE, rgb[2] / 255.0f * RIB_SHADE);
        normal(x, y, sag);
    } else {
        glColor3ub(rgb[0], rgb[1], rgb[2]);
        normal(x, y, 0.0f);
    }
    glVertex3f(x, y, RING_HEIGHT[r]);
}

static void tip(const unsigned char *rgb)
{
    glColor3ub(rgb[0], rgb[1], rgb[2]);
    normal(0.0f, 0.0f, 0.0f);
    glVertex3f(0.0f, 0.0f, RING_HEIGHT[0]);
}

// The quad between rings r and r + 1, from t0 to t1 across the panel.
static void quad(const unsigned char *rgb, int r, float a0, float a1, float t0, float t1)
{
    vertex(rgb, r, a0, a1, t0);
    vertex(rgb, r + 1, a0, a1, t0);
    vertex(rgb, r + 1, a0, a1, t1);

    vertex(rgb, r, a0, a1, t0);
    vertex(rgb, r + 1, a0, a1, t1);
    vertex(rgb, r, a0, a1, t1);
}

// Each panel spans from its rib at a0 to the next at a1 (decreasing
// angles), in one colour: from the tip to the first ring, three triangles
// (band, bright, band); from there to the rim, three quads.
static void panel(int i)
{
    const unsigned char *rgb = PANEL_RGB[i];
    float a0 = -2.0f * (float)M_PI * i / PANELS;
    float a1 = -2.0f * (float)M_PI * (i + 1) / PANELS;
    const float across[4] = { 0.0f, RIB_BAND, 1.0f - RIB_BAND, 1.0f };

    for (int k = 0; k < 3; k++) {
        tip(rgb);
        vertex(rgb, 1, a0, a1, across[k]);
        vertex(rgb, 1, a0, a1, across[k + 1]);
    }
    for (int r = 1; r < RINGS - 1; r++) {
        for (int k = 0; k < 3; k++) {
            quad(rgb, r, a0, a1, across[k], across[k + 1]);
        }
    }
}

// The canopy never changes (it turns by the matrix it's drawn in), so its
// vertices, normals and colours are worked out once, into a display list.
static GLuint canopy_list;

void umbrella_open(void)
{
    canopy_list = glGenLists(1);
    glNewList(canopy_list, GL_COMPILE);
    glBegin(GL_TRIANGLES);
    for (int i = 0; i < PANELS; i++)
        panel(i);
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
