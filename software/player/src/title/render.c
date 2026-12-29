#include <string.h>

#include <libdragon.h>
#include <t3d/t3d.h>
#include <t3d/t3dmath.h>

#include "title/perf.h"
#include "title/render.h"

const char *const TITLE_RENDER_NAME = "Tiny3D";

// Tiny3D's positions are 16-bit whole numbers, so the world here is in
// millimeters, the scene's meters times 1000, unless the scene reaches
// further than 32 m, or less than a meter: then in units as large, or as
// small, as it needs (title_render_load). Each scene has its own.
#define MM 1000.0f
#define REACH 32000.0f          // the largest coordinate, in units

// The RSP holds this many vertices at once (T3D_VERTEX_CACHE_SIZE).
#define CACHE_VERTICES 70

// As many as the requirements allow (art/scenes/REQUIREMENTS.md), which
// glb2scene checks too. Each costs a load a frame (about 50 µs), not memory.
#define MAX_TEXTURES 64

// The RSP reads a matrix when it reaches it, so each frame in flight gets
// its own (the display has three framebuffers).
#define FRAMES_IN_FLIGHT 3

// A draw list in pieces (TITLE.md, "Step 4b", part 3): blocks run one
// after another, so it can be built a few meshes at a time, between frames
// of a scene already showing.
typedef struct {
    rspq_block_t **blocks;
    bool *tlut_in;              // whether palettes are on where each starts
    int count;
} pieces_t;

// The room, as it's drawn. Its glass is a list of its own (or none), drawn
// after everything else, the movers too: drawn before them, it would be
// drawn over by what moves behind it.
typedef struct {
    T3DVertPacked *vertices;
    pieces_t block;
    pieces_t glass;
    pieces_t background;        // drawn first, without depth (or none)
    int vertex_count;           // in vertices, packed two to a T3DVertPacked
} room_t;

static void pieces_run(const pieces_t *pieces)
{
    for (int i = 0; i < pieces->count; i++)
        rspq_block_run(pieces->blocks[i]);
}

static T3DMat4FP *identity;     // (below, with the still)

// Part of a frame, for drawing one over several frames (TITLE.md, "Step
// 4b", part 4): only the pieces numbered `first` to `end` (not including
// it), counted through the frame as they come (`at`).
typedef struct {
    int first, end;
    int at;
} span_t;

// Whether a list of `count` pieces, starting where the span has got to, has
// any in it.
static bool span_touches(const span_t *span, int count)
{
    return span == NULL || (span->at + count > span->first && span->at < span->end);
}

// A pass's pieces, or those of them in the span. A run that starts after
// the pass's first piece sets up what that piece would have (the identity,
// the background's modes, palettes as they were); one that ends before its
// last puts it back, as the last would have.
static void pieces_run_in(const pieces_t *pieces, bool background, span_t *span)
{
    if (span == NULL) {
        pieces_run(pieces);
        return;
    }
    int lo = span->first - span->at, hi = span->end - span->at;
    span->at += pieces->count;
    if (lo < 0)
        lo = 0;
    if (hi > pieces->count)
        hi = pieces->count;
    if (lo >= hi)
        return;
    if (lo > 0) {
        t3d_matrix_push(identity);
        if (background) {
            rdpq_mode_push();
            rdpq_mode_zbuf(false, false);
        }
        if (pieces->tlut_in[lo])
            rdpq_mode_tlut(TLUT_RGBA16);
    }
    for (int i = lo; i < hi; i++)
        rspq_block_run(pieces->blocks[i]);
    if (hi < pieces->count) {
        if (pieces->tlut_in[hi])
            rdpq_mode_tlut(TLUT_NONE);
        if (background)
            rdpq_mode_pop();
        t3d_matrix_pop(1);
    }
}

// Two colors (a mesh's two_color): its texture blends from its shade
// color, in the environment color, where texels are dark, to the vertex
// color where they're light: (SHADE - ENV) x TEX0 + ENV. One cycle a pixel,
// like the multiply, and measured as free (NOTES).
#define RDPQ_COMBINER_LERP RDPQ_COMBINER1((SHADE, ENV, TEX0, ENV), (TEX0, 0, SHADE, 0))

// What moves (scene.h): each mover's meshes, in its own frame, and its
// matrix for each frame in flight (title_render_scene).
#define MAX_MOVERS 8

// A mover with a wave (scene.h, scene_mover_t): its cloth's vertices move, not
// just its frame. Its draw list is built once for each frame in flight, each
// with its own vertices; before one is drawn, the CPU moves its vertices to
// where the wave has them now. The RSP reads a copy only a few frames after
// it was written, as with the movers' matrices.
//
// The wave at a vertex is its height h times sin(kx - phase), which is
// h sin(kx) cos(phase) - h cos(kx) sin(phase): so each vertex keeps its two
// h sin(kx) and h cos(kx), worked out once, and a frame costs two sines in
// all and two multiplies a vertex.
typedef struct {
    room_t rooms[FRAMES_IN_FLIGHT];
    int count;                  // vertices, the same in each copy
    int16_t *rest_z;            // where each rests, along Z
    float *along_sin;           // its h sin(kx)
    float *along_cos;           // its h cos(kx)
    // When its folds catch the light (wave_shade): each vertex's color at
    // rest, and what turns h cos(kx - phase) into how much brighter it is,
    // in 256ths.
    uint32_t *rest_rgba;
    float shade;
} wave_t;

// Building a room's draw lists (only the meshes on `mover`; 0: the room,
// still), a piece at a time. The passes: the background, drawn first; the
// rest; and the glass, drawn last: blended with what's already drawn behind
// it, writing no depth, so it hides nothing.
enum { PASS_BACKGROUND, PASS_REST, PASS_GLASS, PASSES };

typedef struct {
    title_render_scene_t *rs;
    int mover;
    room_t room;
    int capacity;               // vertices the room has room for
    int16_t *slot_of;           // each vertex's place in the batch being built
    int used;                   // vertices packed so far (always even between batches)
    int pass;                   // the pass being built (PASSES: done)
    int next;                   // the next mesh to look at
    bool tlut;                  // palettes on, where the last piece left them
    int loads;                  // texture loads a frame
} builder_t;

// A scene, as the renderer holds it (render.h): everything that's its own.
struct title_render_scene {
    const scene_t *scene;
    float units;                // in a meter
    T3DViewport viewport;       // its lens
    surface_t texture_surfaces[MAX_TEXTURES];
    room_t room;
    room_t movers[MAX_MOVERS];
    wave_t waves[MAX_MOVERS];
    // Its movers' matrices, one set for each frame in flight, and which
    // set the next frame writes: the RSP may still be reading the last.
    T3DMat4FP *mover_matrices;
    int frame_slot;
    // The slowest mesh to build, for the log: how a scene's building can be
    // spread over frames depends on it.
    uint32_t slowest_us;
    int slowest_mesh;
    // Its loading, over frames (title_render_load_poll): the draw lists it needs,
    // in order (the room, then each mover's, and each wave's copies), which
    // is being built, and how.
    struct {
        room_t *room;
        int mover;              // whose meshes (0: the room, still)
        int wave;               // after it, this mover's wave is finished (-1: none)
    } lists[1 + MAX_MOVERS * (1 + FRAMES_IN_FLIGHT)];
    int list_count;
    int list;                   // the one being built (list_count: all built)
    bool building;
    builder_t builder;
    int loads;                  // the room's texture loads a frame
    int polls;                  // calls it took, for the log
};

// The renderer's own, for its whole life (title_render_open): the still, for the
// dissolve between scenes (TITLE.md, "Step 4b"): the next scene's first
// frame, drawn into it a run of pieces a frame while the old scene plays,
// then blended in over the old one; its depth buffer, which keeps its depth
// from frame to frame; and the identity, which every draw list starts
// from.
static surface_t still;
static surface_t still_depth;
static T3DMat4FP *identity;

// ---------------------------------------------------------------------------
// Matrices: T3DMat4 is column-major, m[column][row], as GL's are.

static T3DMat4 from_gl(const float m[16], float units)
{
    T3DMat4 out;
    for (int c = 0; c < 4; c++)
        for (int r = 0; r < 4; r++)
            out.m[c][r] = m[c * 4 + r];
    // meters to millimeters: the translation, which carries the units
    for (int r = 0; r < 3; r++)
        out.m[3][r] *= units;
    return out;
}

static T3DMat4 translation(float x, float y, float z)
{
    T3DMat4 out;
    t3d_mat4_identity(&out);
    out.m[3][0] = x;
    out.m[3][1] = y;
    out.m[3][2] = z;
    return out;
}

// About an axis, as glRotatef turns, in degrees.
static T3DMat4 rotation(float degrees, int axis)
{
    float a = T3D_DEG_TO_RAD(degrees);
    float c = cosf(a), s = sinf(a);
    T3DMat4 out;
    t3d_mat4_identity(&out);
    if (axis == 0) {            // x: y towards z
        out.m[1][1] = c; out.m[1][2] = s;
        out.m[2][1] = -s; out.m[2][2] = c;
    } else if (axis == 1) {     // y: z towards x
        out.m[0][0] = c; out.m[0][2] = -s;
        out.m[2][0] = s; out.m[2][2] = c;
    } else {                    // z: x towards y
        out.m[0][0] = c; out.m[0][1] = s;
        out.m[1][0] = -s; out.m[1][1] = c;
    }
    return out;
}

static T3DMat4 times(const T3DMat4 *a, const T3DMat4 *b)
{
    T3DMat4 out;
    t3d_mat4_mul(&out, a, b);
    return out;
}

// How far through a cycle of `seconds` the clock is, `phase` of the way
// ahead (0 to 1), from 0 to 1. In whole milliseconds, so it stays exact
// however long the title runs.
static float cycle(uint32_t now_ms, float seconds, float phase)
{
    uint32_t period = (uint32_t)(seconds * 1000.0f);
    uint32_t ahead = (uint32_t)(phase * (float)period);
    return period ? (float)((now_ms + ahead) % period) / (float)period : 0.0f;
}

// Looking around (SCENE_LOOK): a slot's place to look comes from the slot
// and the seed, mixed (lowbias32), so it's the same every run and the same
// for every look with that seed; glb2scene's preview does the same.
static uint32_t look_hash(uint32_t x)
{
    x ^= x >> 16;
    x *= 0x7feb352du;
    x ^= x >> 15;
    x *= 0x846ca68bu;
    x ^= x >> 16;
    return x;
}

// Each slot's direction turns by the golden angle (137.5 degrees, which
// never settles into a pattern), give or take up to 20, so every new look
// is clearly somewhere else: 97 to 178 degrees round from the last (Nelson,
// 2026-12-27: random places were sometimes too near each other). How far
// out, from 60% of the way to all of it, is mixed from the slot and seed.
#define LOOK_JITTER_DEGREES 20.0f
static void look_target(uint32_t slot, float seed, float *across, float *up)
{
    uint32_t h = look_hash(slot ^ ((uint32_t)seed * 0x9e3779b9u));
    uint32_t v = look_hash(h);
    uint32_t turn = slot * 0x61c88647u + (uint32_t)seed * 0x9e3779b9u;     // the golden angle, in 2^32ths of a turn
    float angle = (float)(turn >> 8) / 16777216.0f * 2.0f * (float)M_PI
                  + ((float)(h >> 8) / 8388608.0f - 1.0f) * T3D_DEG_TO_RAD(LOOK_JITTER_DEGREES);
    float out = 0.6f + 0.4f * (float)(v >> 8) / 16777216.0f;
    *across = out * cosf(angle);
    *up = out * sinf(angle);
}

// One behavior (scene.h), at `now_ms`: what it does to `model`, the frame
// of everything inside it. One case per kind; a new kind is a record in
// scene.h, a case here, and its numbers in glb2scene.py (TITLE.md, "Step 5",
// the behaviors split). A wave moves its cloth's vertices, not the frame
// (wave_move).
//
// A swing or a rock starts at the widest of its arc, still, as a pendulum
// let go from the side (cos, not sin: until 2026-12-28 it started at the
// middle, moving its fastest, and easing in from still felt wrong: Nelson).
static void behavior_move(const scene_behavior_t *b, uint32_t now_ms, float units, T3DMat4 *model)
{
    switch (b->kind) {
    case SCENE_SWING: {
        float degrees = b->swing.degrees * cosf(2.0f * (float)M_PI * cycle(now_ms, b->swing.seconds, b->swing.phase));
        T3DMat4 turned = rotation(degrees, 0);
        *model = times(model, &turned);
        break;
    }
    case SCENE_ROCK: {
        // Rolled as far along the floor as its curve has turned.
        float degrees = b->rock.degrees * cosf(2.0f * (float)M_PI * cycle(now_ms, b->rock.seconds, b->rock.phase));
        float roll = b->rock.radius * degrees * (float)M_PI / 180.0f;
        T3DMat4 rolled = translation(0.0f, 0.0f, roll * units);
        T3DMat4 turned = rotation(degrees, 0);
        *model = times(model, &rolled);
        *model = times(model, &turned);
        break;
    }
    case SCENE_SLIDE: {
        float slide = b->slide.meters * cycle(now_ms, b->slide.seconds, b->slide.phase);
        T3DMat4 slid = translation(slide * units, 0.0f, 0.0f);
        *model = times(model, &slid);
        break;
    }
    case SCENE_SPIN: {
        uint32_t period = (uint32_t)(b->spin.seconds * 1000.0f);
        float spun = period ? 360.0f * (float)(now_ms % period) / (float)period : 0.0f;
        T3DMat4 spinning = rotation(spun, 2);
        *model = times(model, &spinning);
        break;
    }
    case SCENE_LOOK: {
        // Where it looked before, eased towards where it looks now: what's
        // left of the way shrinks by e every `ease` seconds, so by the next
        // slot it has long since arrived (the pure form of the viewer's 35%
        // of what's left each frame, which the jacket's maker wrote down).
        uint32_t period = (uint32_t)(b->look.seconds * 1000.0f);
        uint32_t slot = period ? now_ms / period : 0;
        uint32_t into = period ? now_ms % period : 0;
        float to_across, to_up, was_across, was_up;
        look_target(slot, b->look.seed, &to_across, &to_up);
        look_target(slot - 1, b->look.seed, &was_across, &was_up);
        float left = expf(-(float)into / (b->look.ease * 1000.0f));
        T3DMat4 across = rotation(b->look.across * (to_across + (was_across - to_across) * left), 1);
        T3DMat4 up = rotation(b->look.up * (to_up + (was_up - to_up) * left), 0);
        *model = times(model, &across);
        *model = times(model, &up);
        break;
    }
    case SCENE_WAVE:
        break;
    }
}

// ---------------------------------------------------------------------------
// The room, once: its triangles in batches the RSP can hold, each with the
// vertices it needs, packed; and the loads and draws in a display list.

static int16_t to_mm(float meters, float units)
{
    return (int16_t)roundf(meters * units);
}

static uint32_t mesh_rgba(const scene_mesh_t *mesh, int i)
{
    const uint8_t *c = &mesh->colors[i * 4];
    return ((uint32_t)c[0] << 24) | ((uint32_t)c[1] << 16) | ((uint32_t)c[2] << 8) | c[3];
}

// Texture coordinates for Tiny3D are in texels, 10.5 fixed point.
static int16_t to_texels(float coordinate, int size)
{
    return (int16_t)roundf(coordinate * size * 32.0f);
}

static void pack(T3DVertPacked *pair, int half, const scene_mesh_t *mesh, int i, const scene_texture_t *texture,
                 float units)
{
    const float *p = &mesh->positions[i * 3];
    int16_t pos[3] = { to_mm(p[0], units), to_mm(p[1], units), to_mm(p[2], units) };
    int16_t st[2] = { 0, 0 };
    if (texture != NULL) {
        st[0] = to_texels(mesh->texcoords[i * 2], texture->width);
        st[1] = to_texels(mesh->texcoords[i * 2 + 1], texture->height);
    }
    if (half == 0) {
        pair->posA[0] = pos[0]; pair->posA[1] = pos[1]; pair->posA[2] = pos[2];
        pair->rgbaA = mesh_rgba(mesh, i);
        pair->stA[0] = st[0]; pair->stA[1] = st[1];
        pair->normA = mesh->normals ? t3d_vert_pack_normal(&(T3DVec3){{ mesh->normals[i * 3], mesh->normals[i * 3 + 1],
                                                                        mesh->normals[i * 3 + 2] }})
                                    : 0;
    } else {
        pair->posB[0] = pos[0]; pair->posB[1] = pos[1]; pair->posB[2] = pos[2];
        pair->rgbaB = mesh_rgba(mesh, i);
        pair->stB[0] = st[0]; pair->stB[1] = st[1];
        pair->normB = mesh->normals ? t3d_vert_pack_normal(&(T3DVec3){{ mesh->normals[i * 3], mesh->normals[i * 3 + 1],
                                                                        mesh->normals[i * 3 + 2] }})
                                    : 0;
    }
}

// Palettes are on (the RDP's TLUT mode) only around textures with one, so
// a scene without any sends what it always did. The blocks track it while
// they're built, and turn it off again at their end.
static void set_palette_mode(bool *tlut, bool wanted)
{
    if (*tlut != wanted) {
        rdpq_mode_tlut(wanted ? TLUT_RGBA16 : TLUT_NONE);
        *tlut = wanted;
    }
}

static void set_texture(const scene_texture_t *texture, surface_t *surface)
{
    if (texture->palette != NULL)
        rdpq_tex_upload_tlut((uint16_t *)texture->palette, 0, texture->palette_colors);
    rdpq_texparms_t parms = { 0 };
    parms.s.repeats = texture->repeat_s ? REPEAT_INFINITE : 1;
    parms.t.repeats = texture->repeat_t ? REPEAT_INFINITE : 1;
    parms.s.mirror = texture->mirror_s ? MIRROR_REPEAT : MIRROR_NONE;
    parms.t.mirror = texture->mirror_t ? MIRROR_REPEAT : MIRROR_NONE;
    rdpq_mode_filter(texture->nearest ? FILTER_POINT : FILTER_BILINEAR);
    rdpq_tex_upload(TILE0, surface, &parms);
}

// How many meshes a piece holds: one. A scene comes in the same pieces
// every time, whatever the timing (title_render_load_poll's budget says only how
// many are built in a call), so its memory is the same every time too, and
// the title's heap check can be exact. (Pieces sized by time, as many
// meshes as fit in the budget, came out a few more or fewer as frames ran
// faster or slower, and the heap with them.) A build can ask for more
// (make CFLAGS_EXTRA=-DPIECE_MESHES=4), or none (0: a pass in one piece).
#ifndef PIECE_MESHES
#define PIECE_MESHES 1
#endif


static bool in_pass(const scene_mesh_t *mesh, int mover, int pass)
{
    return mesh->mover == mover && mesh->glass == (pass == PASS_GLASS) && mesh->background == (pass == PASS_BACKGROUND);
}

static pieces_t *pass_pieces(room_t *room, int pass)
{
    return pass == PASS_BACKGROUND ? &room->background : pass == PASS_REST ? &room->block : &room->glass;
}

static void builder_begin(builder_t *b, title_render_scene_t *rs, int mover)
{
    const scene_mesh_t *meshes = rs->scene->meshes;
    int mesh_count = rs->scene->mesh_count;
    *b = (builder_t){ .rs = rs, .mover = mover };
    // At most three vertices a triangle, plus one to pad each batch: for the
    // meshes on this mover only (sized for the whole scene, each mover's,
    // and each wave's three copies, ran a scene with four waves out of
    // memory: house 003b).
    int largest_mesh = 0;
    int in_each[PASSES] = { 0 };
    for (int m = 0; m < mesh_count; m++) {
        if (meshes[m].mover != mover)
            continue;
        b->capacity += meshes[m].index_count + meshes[m].index_count / 3 + 2;
        if (meshes[m].vertex_count > largest_mesh)
            largest_mesh = meshes[m].vertex_count;
        for (int pass = 0; pass < PASSES; pass++)
            in_each[pass] += in_pass(&meshes[m], mover, pass);
    }
    b->room.vertices = malloc_uncached(sizeof(T3DVertPacked) * (b->capacity / 2 + 1));
    b->slot_of = malloc(sizeof(int16_t) * (largest_mesh + 1));
    assertf(b->room.vertices != NULL && b->slot_of != NULL, "out of memory for %d vertices (mover %d)", b->capacity,
            mover);
    // At most a piece a mesh; and the rest's list always has one, even
    // with nothing in it (as it always did).
    for (int pass = 0; pass < PASSES; pass++) {
        int most = pass == PASS_REST && in_each[pass] == 0 ? 1 : in_each[pass];
        pieces_t *pieces = pass_pieces(&b->room, pass);
        pieces->blocks = most ? malloc(sizeof(rspq_block_t *) * most) : NULL;
        pieces->tlut_in = most ? malloc(sizeof(bool) * most) : NULL;
    }
}

// One mesh's loads and draws, into the block being recorded.
static void build_mesh(builder_t *b, int m, bool *tlut)
{
    const scene_mesh_t *mesh = &b->rs->scene->meshes[m];
    T3DVertPacked *room_vertices = b->room.vertices;
    int16_t *slot_of = b->slot_of;
    int used = b->used;

    bool tlut_outside = *tlut;  // a glass mesh's modes are popped at its end
    if (mesh->glass) {
        rdpq_mode_push();
        rdpq_mode_blender(RDPQ_BLENDER_MULTIPLY);
        rdpq_mode_zbuf(true, false);
    }
    const scene_texture_t *texture = NULL;
    if (mesh->texture >= 0)
        texture = &b->rs->scene->textures[mesh->texture];
    // Cut out: where the texture isn't there, nothing is drawn.
    rdpq_mode_alphacompare(texture != NULL && texture->cutout ? 128 : 0);

    // The room's light is in its colors: nothing is lit here.
    bool two_color = texture != NULL && mesh->two_color;
    if (two_color) {
        rdpq_mode_combiner(RDPQ_COMBINER_LERP);
        rdpq_set_env_color(RGBA32(mesh->shade_color[0], mesh->shade_color[1], mesh->shade_color[2], 0xFF));
    }
    if (texture != NULL) {
        if (!two_color)
            rdpq_mode_combiner(RDPQ_COMBINER_TEX_SHADE);
        set_palette_mode(tlut, texture->palette != NULL);
        set_texture(texture, &b->rs->texture_surfaces[mesh->texture]);
        b->loads++;
        t3d_state_set_drawflags(T3D_FLAG_SHADED | T3D_FLAG_TEXTURED | T3D_FLAG_DEPTH | T3D_FLAG_NO_LIGHT);
    } else if (mesh->normals) {
        // Lit, by the scene's light (title_render_frame sets it).
        rdpq_mode_combiner(RDPQ_COMBINER_SHADE);
        t3d_state_set_drawflags(T3D_FLAG_SHADED | T3D_FLAG_DEPTH);
    } else {
        rdpq_mode_combiner(RDPQ_COMBINER_SHADE);
        t3d_state_set_drawflags(T3D_FLAG_SHADED | T3D_FLAG_DEPTH | T3D_FLAG_NO_LIGHT);
    }

#ifdef RDP_LOG_MESH
    // One mesh's triangles in the log, every frame (with RDP_LOG_FRAME
    // set past the end, to start the debugger): for looking at cracks.
    extern int __rdpq_debug_log_flags;
    __rdpq_debug_log_flags = 1;     // RDPQ_LOG_FLAG_SHOWTRIS
    if (m == RDP_LOG_MESH)
        rdpq_debug_log(true);
#endif
    for (int v = 0; v < mesh->vertex_count; v++)
        slot_of[v] = -1;
    int batch_first = used;     // where this batch's vertices start
    int batch_size = 0;
    int batch_start_index = 0;  // its first triangle, in the mesh's indices

    for (int i = 0; i <= mesh->index_count; i += 3) {
        bool last = i == mesh->index_count;
        int needed = 0;
        if (!last) {
            for (int k = 0; k < 3; k++) {
                int v = mesh->indices[i + k];
                bool repeated = (k > 0 && mesh->indices[i] == v) || (k > 1 && mesh->indices[i + 1] == v);
                if (slot_of[v] < 0 && !repeated)
                    needed++;
            }
        }
        // The batch is full (or the mesh is done): load it and draw it.
        if (last || batch_size + needed > CACHE_VERTICES) {
            if (batch_size > 0) {
                t3d_vert_load(room_vertices + batch_first / 2, 0, batch_size);
                for (int j = batch_start_index; j < i; j += 3)
                    t3d_tri_draw(slot_of[mesh->indices[j]], slot_of[mesh->indices[j + 1]], slot_of[mesh->indices[j + 2]]);
                t3d_tri_sync();
            }
            if (last)
                break;
            // The next batch: vertices in this one start over.
            for (int j = batch_start_index; j < i; j++)
                slot_of[mesh->indices[j]] = -1;
            used = batch_first + ((batch_size + 1) & ~1);
            batch_first = used;
            batch_size = 0;
            batch_start_index = i;
        }
        for (int k = 0; k < 3; k++) {
            int v = mesh->indices[i + k];
            if (slot_of[v] < 0) {
                slot_of[v] = batch_size;
                int at = batch_first + batch_size;
                pack(&room_vertices[at / 2], at % 2, mesh, v, texture, b->rs->units);
                batch_size++;
            }
        }
    }
    used = batch_first + ((batch_size + 1) & ~1);
#ifdef RDP_LOG_MESH
    if (m == RDP_LOG_MESH)
        rdpq_debug_log(false);
#endif
    if (mesh->glass) {
        rdpq_mode_pop();
        *tlut = tlut_outside;
    }
    b->used = used;
}

// The next piece: up to `max_meshes` meshes (0: no limit). Returns true
// once the room is built.
static bool builder_step(builder_t *b, int max_meshes)
{
    const scene_t *scene = b->rs->scene;
    while (b->pass < PASSES) {
        pieces_t *pieces = pass_pieces(&b->room, b->pass);
        while (b->next < scene->mesh_count && !in_pass(&scene->meshes[b->next], b->mover, b->pass))
            b->next++;
        if (b->next < scene->mesh_count || (b->pass == PASS_REST && pieces->count == 0))
            break;
        b->pass++;
        b->next = 0;
    }
    if (b->pass == PASSES)
        return true;

    // A pass's pieces always run in order, one after another, so only its
    // first sets up what the pass needs, and only its last puts it back;
    // between them, each piece starts where the last left off (palettes on
    // or off). So the RSP and the RDP get the same commands as they would
    // from the pass in one piece, but for the jumps from block to block.
    // (Each piece set up and put back on its own cost the cart up to 2 ms a
    // frame of the RDP's time, a piece a mesh: the identity pushed again,
    // the palettes turned off and on again.)
    pieces_t *pieces = pass_pieces(&b->room, b->pass);
    bool first = pieces->count == 0;
    rspq_block_begin();
    if (first) {
        t3d_matrix_push(identity);
        b->tlut = false;
    }
    pieces->tlut_in[pieces->count] = b->tlut;
    if (first && b->pass == PASS_BACKGROUND) {
        // Behind everything else, so it needs no depth test and writes no
        // depth, which is most of what its pixels and rows would cost
        // (NOTES, "the depth buffer is most of a scene's time"); what's
        // drawn after it, with depth, lands in front.
        rdpq_mode_push();
        rdpq_mode_zbuf(false, false);
    }
    int built = 0;
    for (; b->next < scene->mesh_count; b->next++) {
        if (!in_pass(&scene->meshes[b->next], b->mover, b->pass))
            continue;
        if (max_meshes && built == max_meshes)
            break;
        uint64_t start = get_ticks();
        build_mesh(b, b->next, &b->tlut);
        uint32_t us = TICKS_TO_US(get_ticks() - start);
        if (us > b->rs->slowest_us) {
            b->rs->slowest_us = us;
            b->rs->slowest_mesh = b->next;
        }
        built++;
    }
    // The pass's last piece, if no mesh of it is left.
    if (b->next == scene->mesh_count) {
        set_palette_mode(&b->tlut, false);
        if (b->pass == PASS_BACKGROUND)
            rdpq_mode_pop();
        t3d_matrix_pop(1);
    }
    pieces->blocks[pieces->count++] = rspq_block_end();
    return false;
}

static room_t builder_finish(builder_t *b, int *loads)
{
    assertf(b->used <= b->capacity, "the room's vertices overran: %d of %d", b->used, b->capacity);
    free(b->slot_of);
    b->room.vertex_count = b->used;
    *loads = b->loads;
    return b->room;
}

static void free_pieces(pieces_t *pieces)
{
    for (int i = 0; i < pieces->count; i++)
        rspq_block_free(pieces->blocks[i]);
    free(pieces->blocks);
    free(pieces->tlut_in);
}

static void free_room(room_t *r)
{
    free_pieces(&r->block);
    free_pieces(&r->background);
    free_pieces(&r->glass);
    free_uncached(r->vertices);
}

static int16_t *position_of(T3DVertPacked *vertices, int i)
{
    return (i & 1) ? vertices[i >> 1].posB : vertices[i >> 1].posA;
}

static uint32_t *color_of(T3DVertPacked *vertices, int i)
{
    return (i & 1) ? &vertices[i >> 1].rgbaB : &vertices[i >> 1].rgbaA;
}

// rgba's red, green and blue times `times`, in 256ths (256 leaves it as it is).
static uint32_t brighter(uint32_t rgba, int32_t times)
{
    uint32_t out = rgba & 0xFF;     // alpha
    for (int shift = 8; shift < 32; shift += 8) {
        int32_t channel = (int32_t)((rgba >> shift) & 0xFF) * times >> 8;
        out |= (uint32_t)(channel > 255 ? 255 : channel) << shift;
    }
    return out;
}

// A wave's rest, once its copies are built (title_render_load_poll).
static void wave_finish(title_render_scene_t *rs, int m)
{
    const scene_behavior_t *w = scene_mover_wave(&rs->scene->movers[m]);
    wave_t *wave = &rs->waves[m];
    float units = rs->units;
    wave->count = wave->rooms[0].vertex_count;
    wave->rest_z = malloc(sizeof(int16_t) * wave->count);
    wave->along_sin = malloc(sizeof(float) * wave->count);
    wave->along_cos = malloc(sizeof(float) * wave->count);
    for (int i = 0; i < wave->count; i++) {
        const int16_t *rest = position_of(wave->rooms[0].vertices, i);
        float hang = -rest[1] / (w->wave.depth * units);
        hang = hang < 0.0f ? 0.0f : (hang > 1.0f ? 1.0f : hang);
        float height = w->wave.meters * units * hang;
        float kx = 2.0f * (float)M_PI * rest[0] / (w->wave.length * units);
        wave->rest_z[i] = rest[2];
        wave->along_sin[i] = height * sinf(kx);
        wave->along_cos[i] = height * cosf(kx);
    }
    wave->rest_rgba = NULL;
    if (w->wave.shade > 0.0f) {
        wave->rest_rgba = malloc(sizeof(uint32_t) * wave->count);
        for (int i = 0; i < wave->count; i++)
            wave->rest_rgba[i] = *color_of(wave->rooms[0].vertices, i);
        wave->shade = 256.0f * w->wave.shade / (w->wave.meters * units);
    }
}

static void wave_close(wave_t *wave)
{
    for (int s = 0; s < FRAMES_IN_FLIGHT; s++)
        free_room(&wave->rooms[s]);
    free(wave->rest_z);
    free(wave->along_sin);
    free(wave->along_cos);
    free(wave->rest_rgba);
}

static void wave_move(const scene_behavior_t *w, wave_t *wave, T3DVertPacked *vertices, uint32_t now_ms)
{
    uint64_t start = get_ticks();
    uint32_t period = (uint32_t)(w->wave.seconds * 1000.0f);
    float phase = period ? 2.0f * (float)M_PI * (float)(now_ms % period) / (float)period : 0.0f;
    float c = cosf(phase), s = sinf(phase);
    for (int i = 0; i < wave->count; i++) {
        float push = wave->along_sin[i] * c - wave->along_cos[i] * s;
        position_of(vertices, i)[2] = (int16_t)(wave->rest_z[i] + push);
        if (wave->rest_rgba) {
            // The slope: h cos(kx - phase) = h cos(kx) cos(phase) + h sin(kx) sin(phase).
            float slope = wave->along_cos[i] * c + wave->along_sin[i] * s;
            *color_of(vertices, i) = brighter(wave->rest_rgba[i], (int32_t)(256.0f + wave->shade * slope));
        }
    }
    perf_wave(get_ticks() - start, wave->count);
}

// ---------------------------------------------------------------------------
// The renderer, for the title's whole life (TITLE.md, "Step 4": its two jobs
// apart): Tiny3D, the identity matrix, the still.

void title_render_open(void)
{
    t3d_init((T3DInitParams){});

    identity = malloc_uncached(sizeof(T3DMat4FP));
    T3DMat4 one;
    t3d_mat4_identity(&one);
    t3d_mat4_to_fixed(identity, &one);

    still = surface_alloc(FMT_RGBA16, 320, 240);
    still_depth = surface_alloc(FMT_RGBA16, 320, 240);
    assertf(still.buffer != NULL && still_depth.buffer != NULL, "render: no memory for the still");
}

void title_render_close(void)
{
    // The RSP and the RDP may still be drawing the last frames (up to
    // FRAMES_IN_FLIGHT of them), with Tiny3D about to go: wait for them.
    rspq_wait();
    surface_free(&still);
    still = (surface_t){ 0 };
    surface_free(&still_depth);
    still_depth = (surface_t){ 0 };
    free_uncached(identity);
    t3d_destroy();
}

// ---------------------------------------------------------------------------
// The dissolve's still (TITLE.md, "Step 4b"), blended over what's drawn.

void title_render_still_show(void)
{
    rdpq_set_mode_copy(false);
    rdpq_tex_blit(&still, 0, 0, NULL);
    rdpq_set_mode_standard();
}

void title_render_still_over(float amount)
{
    if (amount <= 0.0f)
        return;
    // The still's texels blended over what's drawn, by the fog color's
    // alpha (measured on the cart: about 4.6 ms of the RDP's time).
    rdpq_set_mode_standard();
    rdpq_mode_combiner(RDPQ_COMBINER_TEX);
    rdpq_mode_blender(RDPQ_BLENDER_MULTIPLY_CONST);
    int alpha = (int)(amount * 255.0f + 0.5f);
    rdpq_set_fog_color(RGBA32(0, 0, 0, alpha > 255 ? 255 : alpha));
    rdpq_tex_blit(&still, 0, 0, NULL);
    rdpq_set_mode_standard();
}

// ---------------------------------------------------------------------------
// A scene, as it comes and goes: its units and lens, its textures, its draw
// lists, all in its handle.

title_render_scene_t *title_render_load_begin(const scene_t *scene)
{
    title_render_scene_t *rs = calloc(1, sizeof(title_render_scene_t));
    assertf(rs != NULL, "render: no memory for a scene");
    rs->scene = scene;

    float reach = 0.0f;
    for (int m = 0; m < scene->mesh_count; m++)
        for (int i = 0; i < scene->meshes[m].vertex_count * 3; i++)
            reach = fmaxf(reach, fabsf(scene->meshes[m].positions[i]));
    // A mover's meshes are in its frame: they reach as far as its place,
    // and further.
    float mover_reach = 0.0f;
    for (int m = 0; m < scene->mover_count; m++)
        for (int r = 12; r < 15; r++)
            mover_reach = fmaxf(mover_reach, fabsf(scene->movers[m].matrix[r]));
    reach += mover_reach;
    // A scene reaching further than 32 m gets larger units; one smaller
    // than a meter (a desk top, close up), smaller ones, so its millimeters
    // aren't its whole detail. Everything between stays in millimeters.
    // The camera too: the view's translation is in units, and must fit.
    // (The view is a rotation and a translation: the camera is at -R^T t.)
    const float *v = scene->view;
    for (int r = 0; r < 3; r++) {
        float c = -(v[r * 4 + 0] * v[12] + v[r * 4 + 1] * v[13] + v[r * 4 + 2] * v[14]);
        reach = fmaxf(reach, fabsf(c));
    }
    float units;
    if (reach * MM > REACH || reach < 1.0f)
        units = REACH / reach;
    else
        units = MM;
    // The projection holds a depth term, 2 far near / (far - near), in
    // units, and goes to the RSP in fixed point too: a small scene's fine
    // units can overflow it (a mask close up, its far plane a meter away),
    // so they're held to what it can take.
    float depth_term = 2.0f * scene->zfar * scene->znear / (scene->zfar - scene->znear);
    if (depth_term * units > REACH)
        units = REACH / depth_term;
    // And what the camera sees, as deep as the far plane: in front of the
    // camera, depth (w, and z, both up to the far plane's distance) is in
    // units in fixed point too, and past 32767 it overflows, and triangles
    // vanish, more or fewer as the camera drifts. House 003b's sky, 131 m
    // out at 291 units a meter, flickered away triangle by triangle on the
    // cart; drawn at 200 or so, it holds.
    if (scene->zfar * units > REACH)
        units = REACH / scene->zfar;
    rs->units = units;

    rs->viewport = t3d_viewport_create();
    t3d_viewport_set_projection(&rs->viewport, T3D_DEG_TO_RAD(scene->yfov_degrees), scene->znear * units,
                                scene->zfar * units);

    assertf(scene->texture_count <= MAX_TEXTURES, "%d textures, more than %d", scene->texture_count, MAX_TEXTURES);
    for (int t = 0; t < scene->texture_count; t++) {
        const scene_texture_t *texture = &scene->textures[t];
        tex_format_t format = texture->soft_alpha ? (texture->color ? FMT_RGBA32
                                                     : texture->soft_alpha == 8 ? FMT_IA16 : FMT_IA8)
                            : texture->palette != NULL ? (texture->index_bits == 4 ? FMT_CI4 : FMT_CI8)
                            : texture->color ? FMT_RGBA16 : FMT_I8;
        rs->texture_surfaces[t] = surface_make((void *)texture->texels, format, texture->width, texture->height,
                                               TEX_FORMAT_PIX2BYTES(format, texture->width));
    }
    assertf(scene->mover_count <= MAX_MOVERS, "%d movers, more than %d", scene->mover_count, MAX_MOVERS);
    rs->mover_matrices = malloc_uncached(sizeof(T3DMat4FP) * FRAMES_IN_FLIGHT * MAX_MOVERS);
    assertf(rs->mover_matrices != NULL, "render: no memory for the movers' matrices");

    // The draw lists to build, in the order they always were.
    rs->lists[rs->list_count++] = (typeof(rs->lists[0])){ &rs->room, 0, -1 };
    for (int m = 0; m < scene->mover_count; m++) {
        rs->lists[rs->list_count++] = (typeof(rs->lists[0])){ &rs->movers[m], m + 1, -1 };
        if (scene_mover_wave(&scene->movers[m]) != NULL)
            for (int c = 0; c < FRAMES_IN_FLIGHT; c++)
                rs->lists[rs->list_count++] =
                    (typeof(rs->lists[0])){ &rs->waves[m].rooms[c], m + 1, c == FRAMES_IN_FLIGHT - 1 ? m : -1 };
    }
    return rs;
}

bool title_render_load_poll(title_render_scene_t *rs, uint32_t budget_us)
{
    uint64_t deadline = budget_us ? get_ticks() + TICKS_FROM_US(budget_us) : 0;
    rs->polls++;
    // A piece at least, then pieces until the budget is spent.
    bool first = true;
    while (rs->list < rs->list_count) {
        if (!first && deadline && get_ticks() >= deadline)
            return false;
        first = false;
        if (!rs->building) {
            builder_begin(&rs->builder, rs, rs->lists[rs->list].mover);
            rs->building = true;
        }
        if (!builder_step(&rs->builder, PIECE_MESHES))
            continue;
        int loads;
        *rs->lists[rs->list].room = builder_finish(&rs->builder, &loads);
        if (rs->lists[rs->list].mover == 0)
            rs->loads = loads;
        if (rs->lists[rs->list].wave >= 0)
            wave_finish(rs, rs->lists[rs->list].wave);
        rs->building = false;
        rs->list++;
        if (rs->list == rs->list_count)
            debugf("the room loads %d textures a frame; its slowest mesh built in %lu us (mesh %d); built in %d %s\n",
                   rs->loads, (unsigned long)rs->slowest_us, rs->slowest_mesh, rs->polls,
                   rs->polls == 1 ? "go" : "goes");
    }
    return true;
}

title_render_scene_t *title_render_load(const scene_t *scene)
{
    title_render_scene_t *rs = title_render_load_begin(scene);
    title_render_load_poll(rs, 0);
    return rs;
}

// The frame, or a band of it, rows `top` to `bottom` (the whole: 0 to 240).
static void draw(title_render_scene_t *rs, float sway, float bob, uint32_t now_ms, span_t *span)
{
    const scene_t *scene = rs->scene;
    float units = rs->units;
    T3DViewport *vp = &rs->viewport;

    // The camera, and its drift: the world turned a little about the
    // scene's focus.
    T3DMat4 view = from_gl(scene->view, units);
    float cx = scene->focus[0] * units, cy = scene->focus[1] * units, cz = scene->focus[2] * units;
    T3DMat4 to_center = translation(cx, cy, cz);
    T3DMat4 from_center = translation(-cx, -cy, -cz);
    T3DMat4 turn_y = rotation(sway, 1);
    T3DMat4 turn_x = rotation(bob, 0);
    T3DMat4 drift = times(&to_center, &turn_y);
    drift = times(&drift, &turn_x);
    drift = times(&drift, &from_center);
    view = times(&view, &drift);
    t3d_viewport_set_view_matrix(vp, &view);

    t3d_frame_start();
    rdpq_mode_antialias(AA_NONE);   // as GL draws: no coverage
    t3d_viewport_attach(vp);

    // The light on the scene's lit meshes, if it has any (scene.h).
    if (scene->has_light) {
        uint8_t ambient[4] = { scene->light_ambient[0], scene->light_ambient[1], scene->light_ambient[2], 0xFF };
        uint8_t color[4] = { scene->light_color[0], scene->light_color[1], scene->light_color[2], 0xFF };
        T3DVec3 direction = {{ scene->light_direction[0], scene->light_direction[1], scene->light_direction[2] }};
        t3d_vec3_norm(&direction);
        t3d_light_set_ambient(ambient);
        t3d_light_set_directional(0, color, &direction);
        t3d_light_set_count(1);
    }

    // Fog: Tiny3D puts each vertex's distance into its alpha, between the
    // scene's near and far, and the RDP's blender fades the pixel to the
    // fog's color by it (one pass, so still one cycle a pixel).
    if (scene->fog_far > 0.0f) {
        t3d_fog_set_range(scene->fog_near * units, scene->fog_far * units);
        t3d_fog_set_enabled(true);
        rdpq_mode_fog(RDPQ_FOG_STANDARD);
        rdpq_set_fog_color(RGBA32(scene->fog_color[0], scene->fog_color[1], scene->fog_color[2], 0xFF));
    }

    color_t background = scene->has_background
        ? RGBA32(scene->background[0], scene->background[1], scene->background[2], 0xFF)
        : RGBA32((uint8_t)(TITLE_RENDER_BACKGROUND[0] * 255), (uint8_t)(TITLE_RENDER_BACKGROUND[1] * 255),
                 (uint8_t)(TITLE_RENDER_BACKGROUND[2] * 255), 0xFF);
    if (span == NULL || span->first == 0) {
        t3d_screen_clear_color(background);
        t3d_screen_clear_depth();
    }

    const room_t *drawn = &rs->room;
    pieces_run_in(&drawn->background, true, span);
    pieces_run_in(&drawn->block, false, span);
    // What moves: each in its frame, turned and rolled to where it is; one
    // inside another, in that one's as it is this frame (TITLE.md, "Step 5",
    // the tree).
    T3DMat4 models[MAX_MOVERS];
    for (int m = 0; m < scene->mover_count; m++) {
        const scene_mover_t *mover = &scene->movers[m];
        const scene_behavior_t *w = scene_mover_wave(mover);
        const pieces_t *pieces = w ? &rs->waves[m].rooms[rs->frame_slot].block : &rs->movers[m].block;
        // Its matrix, for this frame's slot, whatever's drawn of it: its
        // glass, below, uses it too, and may be in the span when the
        // rest isn't (TITLE.md, "Step 4b", part 4: a still part with
        // only a mover's glass drew it with a matrix never written).
        // Its frame, then what it does, outermost first, each moving
        // everything inside it.
        T3DMat4 model;
        if (mover->parent < 0) {
            model = from_gl(mover->matrix, units);
        } else {
            T3DMat4 local = from_gl(mover->local, units);
            model = times(&models[mover->parent], &local);
        }
        for (int b = mover->behavior_count - 1; b >= 0; b--)
            behavior_move(&mover->behaviors[b], now_ms, units, &model);
        models[m] = model;
        T3DMat4FP *matrix = &rs->mover_matrices[rs->frame_slot * MAX_MOVERS + m];
        t3d_mat4_to_fixed(matrix, &model);
        if (!span_touches(span, pieces->count)) {
            span->at += pieces->count;
            continue;
        }
        t3d_matrix_push(matrix);
        if (w) {
            wave_t *wave = &rs->waves[m];
            wave_move(w, wave, wave->rooms[rs->frame_slot].vertices, now_ms);
        }
        pieces_run_in(pieces, false, span);
        t3d_matrix_pop(1);
    }
    // Then the glass, the room's and the movers', over all of it.
    pieces_run_in(&drawn->glass, false, span);
    for (int m = 0; m < scene->mover_count; m++) {
        if (rs->movers[m].glass.count == 0)
            continue;
        if (!span_touches(span, rs->movers[m].glass.count)) {
            span->at += rs->movers[m].glass.count;
            continue;
        }
        t3d_matrix_push(&rs->mover_matrices[rs->frame_slot * MAX_MOVERS + m]);
        pieces_run_in(&rs->movers[m].glass, false, span);
        t3d_matrix_pop(1);
    }

    // The next frame's matrices go in the next slot: the RSP may still be
    // reading this one's.
    rs->frame_slot = (rs->frame_slot + 1) % FRAMES_IN_FLIGHT;

    // Back to the whole screen, for what's drawn over it.
    rdpq_set_scissor(0, 0, 320, 240);
    rdpq_set_mode_standard();
}

void title_render_frame(title_render_scene_t *rs, float sway, float bob, uint32_t now_ms)
{
    draw(rs, sway, bob, now_ms, NULL);
}

// The still, drawn a run of the frame's pieces at a time: part `part` of
// `parts`, its depth buffer keeping the depth from part to part. Drawn
// whole, in one go, a still costs about a frame (some 20 ms of the RDP's
// time); in strips instead, each strip all the scene's triangles again,
// they cost about 5 ms each, however thin (TITLE.md, "Step 4b", part 4,
// the cart's numbers).
static int frame_pieces(const title_render_scene_t *rs)
{
    int count = rs->room.background.count + rs->room.block.count + rs->room.glass.count;
    for (int m = 0; m < rs->scene->mover_count; m++)
        count += rs->movers[m].block.count + rs->movers[m].glass.count;
    return count;
}

void title_render_still_part(title_render_scene_t *rs, float sway, float bob, uint32_t now_ms, int part, int parts)
{
    int count = frame_pieces(rs);
    span_t span = { count * part / parts, count * (part + 1) / parts, 0 };
    rdpq_attach(&still, &still_depth);
    draw(rs, sway, bob, now_ms, &span);
    rdpq_detach();
}

void title_render_unload(title_render_scene_t *rs)
{
    // The RSP and the RDP may still be drawing the last frames (up to
    // FRAMES_IN_FLIGHT of them) from the blocks and vertices about to be
    // freed: wait for them first. (Unloading mid-run, to step to the next
    // scene, is TITLE.md's step 3.)
    rspq_wait();
    const scene_t *scene = rs->scene;
    free_room(&rs->room);
    for (int m = 0; m < scene->mover_count; m++) {
        free_room(&rs->movers[m]);
        if (scene_mover_wave(&scene->movers[m]) != NULL)
            wave_close(&rs->waves[m]);
    }
    free_uncached(rs->mover_matrices);
    free(rs);
}
