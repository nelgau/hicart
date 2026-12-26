#include <string.h>

#include <libdragon.h>
#include <t3d/t3d.h>
#include <t3d/t3dmath.h>

#include "perf.h"
#include "render.h"

const char *const RENDER_NAME = "Tiny3D";
const int RENDER_CAN = RENDER_PLAIN | RENDER_SPLIT | RENDER_RELOAD | RENDER_LERP | RENDER_DISSOLVE;

// Tiny3D's positions are 16-bit whole numbers, so the world here is in
// millimetres, the scene's metres times 1000, unless the scene reaches
// further than 32 m, or less than a metre: then in units as large, or as
// small, as it needs (render_open).
#define MM 1000.0f
#define REACH 32000.0f          // the largest coordinate, in units
static float units = MM;        // units in a metre

// The RSP holds this many vertices at once (T3D_VERTEX_CACHE_SIZE).
#define CACHE_VERTICES 70

// As many as the requirements allow (art/scenes/REQUIREMENTS.md), which
// glb2scene checks too. Each costs a load a frame (about 50 µs), not memory.
#define MAX_TEXTURES 64

// The RSP reads a matrix when it reaches it, so each frame in flight gets
// its own (the display has three framebuffers).
#define FRAMES_IN_FLIGHT 3

static const scene_t *scene;
static T3DViewport viewport;
static T3DViewport tiny_viewport;

// The room, as it's drawn; and for the experiments (render.h), without its
// textures, and with each triangle cut into four. Its glass is a block of
// its own (or none), drawn after everything else, the movers too: drawn
// before them, it would be drawn over by what moves behind it.
typedef struct {
    T3DVertPacked *vertices;
    rspq_block_t *block;
    rspq_block_t *glass;
    rspq_block_t *background;   // drawn first, without depth (or NULL)
    int vertex_count;           // in vertices, packed two to a T3DVertPacked
} room_t;

static room_t room;
static room_t room_plain;
static room_t room_split;
static room_t room_reload;
static room_t room_lerp;

// Two colours (a mesh's two_colour): its texture blends from its shade
// colour, in the environment colour, where texels are dark, to the vertex
// colour where they're light: (SHADE - ENV) x TEX0 + ENV. One cycle a pixel,
// like the multiply, and measured as free (NOTES). And for timing it on
// every textured mesh (RENDER_LERP): while room_lerp is built, all of them
// blend so, to a stand-in colour.
static bool building_lerp;
#define RDPQ_COMBINER_LERP RDPQ_COMBINER1((SHADE, ENV, TEX0, ENV), (TEX0, 0, SHADE, 0))

// For timing a crossfade (RENDER_DISSOLVE): a snapshot the size of the
// screen, blended half over the frame, as a dissolve from the scene before
// would be. Made the first time it's wanted.
static surface_t dissolve_snapshot;

// What moves (scene.h): each mover's meshes, in its own frame, and its
// matrix for each frame in flight.
#define MAX_MOVERS 8
static room_t movers[MAX_MOVERS];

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
    // When its folds catch the light (wave_shade): each vertex's colour at
    // rest, and what turns h cos(kx - phase) into how much brighter it is,
    // in 256ths.
    uint32_t *rest_rgba;
    float shade;
} wave_t;
static wave_t waves[MAX_MOVERS];

// The still, for the dissolve between scenes (TITLE.md, "Step 4"): the last
// scene's frame, drawn once more, kept while the next arrives and blended
// away over it. The size of the screen, for the renderer's whole life.
static surface_t still;

static T3DMat4FP *mover_matrices;
static T3DMat4FP *identity;
static int frame_slot;

// ---------------------------------------------------------------------------
// Matrices: T3DMat4 is column-major, m[column][row], as GL's are.

static T3DMat4 from_gl(const float m[16])
{
    T3DMat4 out;
    for (int c = 0; c < 4; c++)
        for (int r = 0; r < 4; r++)
            out.m[c][r] = m[c * 4 + r];
    // metres to millimetres: the translation, which carries the units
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

// ---------------------------------------------------------------------------
// The room, once: its triangles in batches the RSP can hold, each with the
// vertices it needs, packed; and the loads and draws in a display list.

static int16_t to_mm(float metres)
{
    return (int16_t)roundf(metres * units);
}

static uint32_t mesh_rgba(const scene_mesh_t *mesh, int i)
{
    const uint8_t *c = &mesh->colours[i * 4];
    return ((uint32_t)c[0] << 24) | ((uint32_t)c[1] << 16) | ((uint32_t)c[2] << 8) | c[3];
}

// Texture coordinates for Tiny3D are in texels, 10.5 fixed point.
static int16_t to_texels(float coordinate, int size)
{
    return (int16_t)roundf(coordinate * size * 32.0f);
}

static void pack(T3DVertPacked *pair, int half, const scene_mesh_t *mesh, int i, const scene_texture_t *texture)
{
    const float *p = &mesh->positions[i * 3];
    int16_t pos[3] = { to_mm(p[0]), to_mm(p[1]), to_mm(p[2]) };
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

static surface_t texture_surfaces[MAX_TEXTURES];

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
        rdpq_tex_upload_tlut((uint16_t *)texture->palette, 0, texture->palette_colours);
    rdpq_texparms_t parms = { 0 };
    parms.s.repeats = texture->repeat_s ? REPEAT_INFINITE : 1;
    parms.t.repeats = texture->repeat_t ? REPEAT_INFINITE : 1;
    parms.s.mirror = texture->mirror_s ? MIRROR_REPEAT : MIRROR_NONE;
    parms.t.mirror = texture->mirror_t ? MIRROR_REPEAT : MIRROR_NONE;
    rdpq_mode_filter(texture->nearest ? FILTER_POINT : FILTER_BILINEAR);
    rdpq_tex_upload(TILE0, surface, &parms);
}

// `reload`: load the texture again before every batch after the first,
// to measure what a texture load costs; the loads are counted in `loads`.
// Only the meshes on `mover` (0: the room, still).
static room_t build_room(const scene_mesh_t *meshes, int mesh_count, bool textured, bool reload, int *loads, int mover)
{
    *loads = 0;
    // At most three vertices a triangle, plus one to pad each batch: for the
    // meshes on this mover only (sized for the whole scene, each mover's,
    // and each wave's three copies, ran a scene with four waves out of
    // memory: house 003b).
    int room_capacity = 0;
    int largest_mesh = 0;
    for (int m = 0; m < mesh_count; m++) {
        if (meshes[m].mover != mover)
            continue;
        room_capacity += meshes[m].index_count + meshes[m].index_count / 3 + 2;
        if (meshes[m].vertex_count > largest_mesh)
            largest_mesh = meshes[m].vertex_count;
    }
    T3DVertPacked *room_vertices = malloc_uncached(sizeof(T3DVertPacked) * (room_capacity / 2 + 1));
    int16_t *slot_of = malloc(sizeof(int16_t) * (largest_mesh + 1));
    assertf(room_vertices != NULL && slot_of != NULL, "out of memory for %d vertices (mover %d)", room_capacity, mover);
    int used = 0;       // vertices packed so far (always even between batches)

    // Glass in its own block, drawn last: blended with what's already drawn
    // behind it, writing no depth, so it hides nothing.
    // And the background in its own, drawn first: behind everything else,
    // so it needs no depth test and writes no depth, which is most of what
    // its pixels and rows would cost (NOTES, "the depth buffer is most of a
    // scene's time"); what's drawn after it, with depth, lands in front.
    bool any_glass = false, any_background = false;
    for (int m = 0; m < mesh_count; m++) {
        any_glass |= meshes[m].mover == mover && meshes[m].glass;
        any_background |= meshes[m].mover == mover && meshes[m].background;
    }
    rspq_block_t *blocks[3] = { NULL, NULL, NULL };     // the background, the rest, the glass
    for (int pass = 0; pass < 3; pass++) {
        if ((pass == 0 && !any_background) || (pass == 2 && !any_glass))
            continue;
        rspq_block_begin();
        t3d_matrix_push(identity);
        if (pass == 0) {
            rdpq_mode_push();
            rdpq_mode_zbuf(false, false);
        }
        bool tlut = false;
        for (int m = 0; m < mesh_count; m++) {
            const scene_mesh_t *mesh = &meshes[m];
            if (mesh->mover != mover || mesh->glass != (pass == 2) || mesh->background != (pass == 0))
                continue;
            bool tlut_outside = tlut;   // a glass mesh's modes are popped at its end
            if (mesh->glass) {
                rdpq_mode_push();
                rdpq_mode_blender(RDPQ_BLENDER_MULTIPLY);
                rdpq_mode_zbuf(true, false);
            }
            const scene_texture_t *texture = NULL;
            if (textured && mesh->texture >= 0)
                texture = &scene->textures[mesh->texture];
            // Cut out: where the texture isn't there, nothing is drawn.
            rdpq_mode_alphacompare(texture != NULL && texture->cutout ? 128 : 0);

            // The room's light is in its colours: nothing is lit here.
            bool two_colour = texture != NULL && (building_lerp || mesh->two_colour);
            if (two_colour) {
                rdpq_mode_combiner(RDPQ_COMBINER_LERP);
                if (mesh->two_colour)
                    rdpq_set_env_color(RGBA32(mesh->shade_colour[0], mesh->shade_colour[1], mesh->shade_colour[2], 0xFF));
                else
                    rdpq_set_env_color(RGBA32(0xF0, 0xE0, 0xC8, 0xFF));
            }
            if (texture != NULL) {
                if (!two_colour)
                    rdpq_mode_combiner(RDPQ_COMBINER_TEX_SHADE);
                set_palette_mode(&tlut, texture->palette != NULL);
                set_texture(texture, &texture_surfaces[mesh->texture]);
                (*loads)++;
                t3d_state_set_drawflags(T3D_FLAG_SHADED | T3D_FLAG_TEXTURED | T3D_FLAG_DEPTH | T3D_FLAG_NO_LIGHT);
            } else if (mesh->normals) {
                // Lit, by the scene's light (render_frame sets it).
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
                        if (reload && texture != NULL && batch_start_index > 0) {
                            set_texture(texture, &texture_surfaces[mesh->texture]);
                            (*loads)++;
                        }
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
                        pack(&room_vertices[at / 2], at % 2, mesh, v, texture);
                        batch_size++;
                    }
                }
            }
            used = batch_first + ((batch_size + 1) & ~1);
#ifdef RDP_LOG_MESH
            if (m == RDP_LOG_MESH)
                rdpq_debug_log(false);
#endif
            if (mesh->glass)
                rdpq_mode_pop();
            if (mesh->glass)
                tlut = tlut_outside;
        }
        set_palette_mode(&tlut, false);
        if (pass == 0)
            rdpq_mode_pop();
        t3d_matrix_pop(1);
        blocks[pass] = rspq_block_end();
    }

    assertf(used <= room_capacity, "the room's vertices overran: %d of %d", used, room_capacity);
    free(slot_of);
    return (room_t){ room_vertices, blocks[1], blocks[2], blocks[0], used };
}

static void free_room(room_t *r)
{
    rspq_block_free(r->block);
    if (r->background)
        rspq_block_free(r->background);
    if (r->glass)
        rspq_block_free(r->glass);
    free_uncached(r->vertices);
}

static int16_t *position_of(T3DVertPacked *vertices, int i)
{
    return (i & 1) ? vertices[i >> 1].posB : vertices[i >> 1].posA;
}

static uint32_t *colour_of(T3DVertPacked *vertices, int i)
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

static void wave_open(const scene_t *scene, int m, int *unused)
{
    const scene_mover_t *mover = &scene->movers[m];
    wave_t *wave = &waves[m];
    for (int s = 0; s < FRAMES_IN_FLIGHT; s++)
        wave->rooms[s] = build_room(scene->meshes, scene->mesh_count, true, false, unused, m + 1);
    wave->count = wave->rooms[0].vertex_count;
    wave->rest_z = malloc(sizeof(int16_t) * wave->count);
    wave->along_sin = malloc(sizeof(float) * wave->count);
    wave->along_cos = malloc(sizeof(float) * wave->count);
    for (int i = 0; i < wave->count; i++) {
        const int16_t *rest = position_of(wave->rooms[0].vertices, i);
        float hang = -rest[1] / (mover->wave_depth * units);
        hang = hang < 0.0f ? 0.0f : (hang > 1.0f ? 1.0f : hang);
        float height = mover->wave_metres * units * hang;
        float kx = 2.0f * (float)M_PI * rest[0] / (mover->wave_length * units);
        wave->rest_z[i] = rest[2];
        wave->along_sin[i] = height * sinf(kx);
        wave->along_cos[i] = height * cosf(kx);
    }
    wave->rest_rgba = NULL;
    if (mover->wave_shade > 0.0f) {
        wave->rest_rgba = malloc(sizeof(uint32_t) * wave->count);
        for (int i = 0; i < wave->count; i++)
            wave->rest_rgba[i] = *colour_of(wave->rooms[0].vertices, i);
        wave->shade = 256.0f * mover->wave_shade / (mover->wave_metres * units);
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

static void wave_move(const scene_mover_t *mover, wave_t *wave, T3DVertPacked *vertices, uint32_t now_ms)
{
    uint64_t start = get_ticks();
    uint32_t period = (uint32_t)(mover->wave_seconds * 1000.0f);
    float phase = period ? 2.0f * (float)M_PI * (float)(now_ms % period) / (float)period : 0.0f;
    float c = cosf(phase), s = sinf(phase);
    for (int i = 0; i < wave->count; i++) {
        float push = wave->along_sin[i] * c - wave->along_cos[i] * s;
        position_of(vertices, i)[2] = (int16_t)(wave->rest_z[i] + push);
        if (wave->rest_rgba) {
            // The slope: h cos(kx - phase) = h cos(kx) cos(phase) + h sin(kx) sin(phase).
            float slope = wave->along_cos[i] * c + wave->along_sin[i] * s;
            *colour_of(vertices, i) = brighter(wave->rest_rgba[i], (int32_t)(256.0f + wave->shade * slope));
        }
    }
    perf_wave(get_ticks() - start, wave->count);
}

// The scene's meshes with each triangle cut into four, at the middles of
// its edges: the same surfaces, the same pixels, four times the triangles.
// An edge two triangles share is cut at the same point from both sides, so
// no gaps open. Each triangle gets its own three new vertices.
static scene_mesh_t *split_meshes(void)
{
    scene_mesh_t *split = malloc(sizeof(scene_mesh_t) * scene->mesh_count);
    for (int m = 0; m < scene->mesh_count; m++) {
        const scene_mesh_t *mesh = &scene->meshes[m];
        int triangles = mesh->index_count / 3;
        int vertices = mesh->vertex_count + 3 * triangles;
        assertf(vertices <= 65535, "too many vertices to split mesh %d", m);
        float *positions = malloc(sizeof(float) * 3 * vertices);
        uint8_t *colours = malloc(4 * vertices);
        float *texcoords = mesh->texcoords ? malloc(sizeof(float) * 2 * vertices) : NULL;
        uint16_t *indices = malloc(sizeof(uint16_t) * 12 * triangles);

        memcpy(positions, mesh->positions, sizeof(float) * 3 * mesh->vertex_count);
        memcpy(colours, mesh->colours, 4 * mesh->vertex_count);
        if (texcoords)
            memcpy(texcoords, mesh->texcoords, sizeof(float) * 2 * mesh->vertex_count);

        int next = mesh->vertex_count;
        for (int t = 0; t < triangles; t++) {
            int corner[3], middle[3];
            for (int k = 0; k < 3; k++)
                corner[k] = mesh->indices[t * 3 + k];
            for (int k = 0; k < 3; k++) {
                int a = corner[k], b = corner[(k + 1) % 3];
                int v = next++;
                for (int j = 0; j < 3; j++)
                    positions[v * 3 + j] = (positions[a * 3 + j] + positions[b * 3 + j]) * 0.5f;
                for (int j = 0; j < 4; j++)
                    colours[v * 4 + j] = (uint8_t)((colours[a * 4 + j] + colours[b * 4 + j] + 1) / 2);
                if (texcoords)
                    for (int j = 0; j < 2; j++)
                        texcoords[v * 2 + j] = (texcoords[a * 2 + j] + texcoords[b * 2 + j]) * 0.5f;
                middle[k] = v;
            }
            // corners 0,1,2; middles 0-1, 1-2, 2-0
            uint16_t *out = &indices[t * 12];
            out[0] = corner[0]; out[1] = middle[0]; out[2] = middle[2];
            out[3] = middle[0]; out[4] = corner[1]; out[5] = middle[1];
            out[6] = middle[2]; out[7] = middle[1]; out[8] = corner[2];
            out[9] = middle[0]; out[10] = middle[1]; out[11] = middle[2];
        }
        split[m] = (scene_mesh_t){
            .positions = positions, .colours = colours, .texcoords = texcoords, .indices = indices,
            .vertex_count = vertices, .index_count = 12 * triangles, .texture = mesh->texture,
            .mover = mesh->mover, .glass = mesh->glass, .background = mesh->background,
        };
    }
    return split;
}

static void free_split_meshes(scene_mesh_t *split)
{
    for (int m = 0; m < scene->mesh_count; m++) {
        free((void *)split[m].positions);
        free((void *)split[m].colours);
        free((void *)split[m].texcoords);
        free((void *)split[m].indices);
    }
    free(split);
}

// ---------------------------------------------------------------------------

// ---------------------------------------------------------------------------
// The renderer, for the title's whole life (TITLE.md, "Step 4": its two jobs
// apart): Tiny3D, the matrices that don't depend on a scene, the viewports.

void render_open(void)
{
    t3d_init((T3DInitParams){});

    identity = malloc_uncached(sizeof(T3DMat4FP));
    T3DMat4 one;
    t3d_mat4_identity(&one);
    t3d_mat4_to_fixed(identity, &one);
    mover_matrices = malloc_uncached(sizeof(T3DMat4FP) * FRAMES_IN_FLIGHT * MAX_MOVERS);

    viewport = t3d_viewport_create();
    tiny_viewport = t3d_viewport_create();
    t3d_viewport_set_area(&tiny_viewport, 0, 240 - RENDER_TINY_HEIGHT, RENDER_TINY_WIDTH, RENDER_TINY_HEIGHT);

    still = surface_alloc(FMT_RGBA16, 320, 240);
    assertf(still.buffer != NULL, "render: no memory for the still");
}

void render_close(void)
{
    // The RSP and the RDP may still be drawing the last frames (up to
    // FRAMES_IN_FLIGHT of them), with Tiny3D about to go: wait for them.
    rspq_wait();
    if (dissolve_snapshot.buffer != NULL) {
        surface_free(&dissolve_snapshot);
        dissolve_snapshot = (surface_t){ 0 };
    }
    surface_free(&still);
    still = (surface_t){ 0 };
    free_uncached(mover_matrices);
    free_uncached(identity);
    t3d_destroy();
}

// ---------------------------------------------------------------------------
// The dissolve's still (TITLE.md, "Step 4").

void render_take_still(float sway, float bob, uint32_t now_ms)
{
    rdpq_attach(&still, display_get_zbuf());
    render_frame(sway, bob, false, RENDER_ALL, now_ms);
    rdpq_detach_wait();
}

void render_still_only(void)
{
    rdpq_set_mode_copy(false);
    rdpq_tex_blit(&still, 0, 0, NULL);
    rdpq_set_mode_standard();
}

void render_still_over(float amount)
{
    if (amount <= 0.0f)
        return;
    // As the cost bench measured it (RENDER_DISSOLVE): the still's texels
    // blended over what's drawn, by the fog colour's alpha.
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
// lists.

void render_load(const scene_t *s)
{
    scene = s;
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
    // than a metre (a desk top, close up), smaller ones, so its millimetres
    // aren't its whole detail. Everything between stays in millimetres.
    // The camera too: the view's translation is in units, and must fit.
    // (The view is a rotation and a translation: the camera is at -R^T t.)
    const float *v = scene->view;
    for (int r = 0; r < 3; r++) {
        float c = -(v[r * 4 + 0] * v[12] + v[r * 4 + 1] * v[13] + v[r * 4 + 2] * v[14]);
        reach = fmaxf(reach, fabsf(c));
    }
    if (reach * MM > REACH || reach < 1.0f)
        units = REACH / reach;
    else
        units = MM;
    // The projection holds a depth term, 2 far near / (far - near), in
    // units, and goes to the RSP in fixed point too: a small scene's fine
    // units can overflow it (a mask close up, its far plane a metre away),
    // so they're held to what it can take.
    float depth_term = 2.0f * scene->zfar * scene->znear / (scene->zfar - scene->znear);
    if (depth_term * units > REACH)
        units = REACH / depth_term;
    // And what the camera sees, as deep as the far plane: in front of the
    // camera, depth (w, and z, both up to the far plane's distance) is in
    // units in fixed point too, and past 32767 it overflows, and triangles
    // vanish, more or fewer as the camera drifts. House 003b's sky, 131 m
    // out at 291 units a metre, flickered away triangle by triangle on the
    // cart; drawn at 200 or so, it holds.
    if (scene->zfar * units > REACH)
        units = REACH / scene->zfar;

    t3d_viewport_set_projection(&viewport, T3D_DEG_TO_RAD(scene->yfov_degrees), scene->znear * units, scene->zfar * units);
    t3d_viewport_set_projection(&tiny_viewport, T3D_DEG_TO_RAD(scene->yfov_degrees), scene->znear * units, scene->zfar * units);

    assertf(scene->texture_count <= MAX_TEXTURES, "%d textures, more than %d", scene->texture_count, MAX_TEXTURES);
    for (int t = 0; t < scene->texture_count; t++) {
        const scene_texture_t *texture = &scene->textures[t];
        tex_format_t format = texture->soft_alpha ? (texture->colour ? FMT_RGBA32
                                                     : texture->soft_alpha == 8 ? FMT_IA16 : FMT_IA8)
                            : texture->palette != NULL ? (texture->index_bits == 4 ? FMT_CI4 : FMT_CI8)
                            : texture->colour ? FMT_RGBA16 : FMT_I8;
        texture_surfaces[t] = surface_make((void *)texture->texels, format, texture->width, texture->height,
                                           TEX_FORMAT_PIX2BYTES(format, texture->width));
    }
    int loads, reloads, unused;
    room = build_room(scene->meshes, scene->mesh_count, true, false, &loads, 0);
    room_plain = build_room(scene->meshes, scene->mesh_count, false, false, &unused, 0);
    room_reload = build_room(scene->meshes, scene->mesh_count, true, true, &reloads, 0);
    building_lerp = true;
    room_lerp = build_room(scene->meshes, scene->mesh_count, true, false, &unused, 0);
    building_lerp = false;
    scene_mesh_t *split = split_meshes();
    room_split = build_room(split, scene->mesh_count, true, false, &unused, 0);
    assertf(scene->mover_count <= MAX_MOVERS, "%d movers, more than %d", scene->mover_count, MAX_MOVERS);
    for (int m = 0; m < scene->mover_count; m++) {
        movers[m] = build_room(scene->meshes, scene->mesh_count, true, false, &unused, m + 1);
        if (scene->movers[m].wave_metres > 0.0f)
            wave_open(scene, m, &unused);
    }
    free_split_meshes(split);
    debugf("the room loads %d textures a frame; loaded for every batch, %d\n", loads, reloads);
}

void render_frame(float sway, float bob, bool tiny, int parts, uint32_t now_ms)
{
    T3DViewport *vp = tiny ? &tiny_viewport : &viewport;

    // The camera, and its drift: the world turned a little about the
    // scene's focus.
    T3DMat4 view = from_gl(scene->view);
    float cx = scene->focus[0] * units, cy = scene->focus[1] * units, cz = scene->focus[2] * units;
    T3DMat4 to_centre = translation(cx, cy, cz);
    T3DMat4 from_centre = translation(-cx, -cy, -cz);
    T3DMat4 turn_y = rotation(sway, 1);
    T3DMat4 turn_x = rotation(bob, 0);
    T3DMat4 drift = times(&to_centre, &turn_y);
    drift = times(&drift, &turn_x);
    drift = times(&drift, &from_centre);
    view = times(&view, &drift);
    t3d_viewport_set_view_matrix(vp, &view);

    t3d_frame_start();
    rdpq_mode_antialias(AA_NONE);   // as GL draws: no coverage
    if (!(parts & RENDER_DEPTH)) {
        rdpq_mode_zbuf(false, false);
    }
    t3d_viewport_attach(vp);

    // The light on the scene's lit meshes, if it has any (scene.h).
    if (scene->has_light) {
        uint8_t ambient[4] = { scene->light_ambient[0], scene->light_ambient[1], scene->light_ambient[2], 0xFF };
        uint8_t colour[4] = { scene->light_colour[0], scene->light_colour[1], scene->light_colour[2], 0xFF };
        T3DVec3 direction = {{ scene->light_direction[0], scene->light_direction[1], scene->light_direction[2] }};
        t3d_vec3_norm(&direction);
        t3d_light_set_ambient(ambient);
        t3d_light_set_directional(0, colour, &direction);
        t3d_light_set_count(1);
    }

    // Fog: Tiny3D puts each vertex's distance into its alpha, between the
    // scene's near and far, and the RDP's blender fades the pixel to the
    // fog's colour by it (one pass, so still one cycle a pixel).
    if (scene->fog_far > 0.0f) {
        t3d_fog_set_range(scene->fog_near * units, scene->fog_far * units);
        t3d_fog_set_enabled(true);
        rdpq_mode_fog(RDPQ_FOG_STANDARD);
        rdpq_set_fog_color(RGBA32(scene->fog_colour[0], scene->fog_colour[1], scene->fog_colour[2], 0xFF));
    }

    color_t background = scene->has_background
        ? RGBA32(scene->background[0], scene->background[1], scene->background[2], 0xFF)
        : RGBA32((uint8_t)(RENDER_BACKGROUND[0] * 255), (uint8_t)(RENDER_BACKGROUND[1] * 255),
                 (uint8_t)(RENDER_BACKGROUND[2] * 255), 0xFF);
    t3d_screen_clear_color(background);
    t3d_screen_clear_depth();

    if (parts & RENDER_ROOM) {
        const room_t *drawn = (parts & RENDER_SPLIT) ? &room_split
                            : (parts & RENDER_RELOAD) ? &room_reload
                            : (parts & RENDER_LERP) ? &room_lerp
                            : (parts & RENDER_PLAIN) ? &room_plain
                            : &room;
        if (drawn->background)
            rspq_block_run(drawn->background);
        rspq_block_run(drawn->block);
        // What moves: each in its frame, turned and rolled to where it is.
        for (int m = 0; m < scene->mover_count; m++) {
            const scene_mover_t *mover = &scene->movers[m];
            float degrees, roll, slide, spun;
            scene_mover_pose(mover, now_ms, &degrees, &roll, &slide, &spun);
            T3DMat4 frame = from_gl(mover->matrix);
            T3DMat4 rolled = translation(slide * units, 0.0f, roll * units);
            T3DMat4 turned = rotation(degrees, 0);
            T3DMat4 model = times(&frame, &rolled);
            model = times(&model, &turned);
            if (mover->spin_seconds > 0.0f) {
                T3DMat4 spinning = rotation(spun, 2);
                model = times(&model, &spinning);
            }
            T3DMat4FP *matrix = &mover_matrices[frame_slot * MAX_MOVERS + m];
            t3d_mat4_to_fixed(matrix, &model);
            t3d_matrix_push(matrix);
            if (mover->wave_metres > 0.0f) {
                wave_move(mover, &waves[m], waves[m].rooms[frame_slot].vertices, now_ms);
                rspq_block_run(waves[m].rooms[frame_slot].block);
            } else {
                rspq_block_run(movers[m].block);
            }
            t3d_matrix_pop(1);
        }
        // Then the glass, the room's and the movers', over all of it.
        if (drawn->glass)
            rspq_block_run(drawn->glass);
        for (int m = 0; m < scene->mover_count; m++) {
            if (!movers[m].glass)
                continue;
            t3d_matrix_push(&mover_matrices[frame_slot * MAX_MOVERS + m]);
            rspq_block_run(movers[m].glass);
            t3d_matrix_pop(1);
        }
    }

    // The next frame's matrices go in the next slot: the RSP may still be
    // reading this one's.
    frame_slot = (frame_slot + 1) % FRAMES_IN_FLIGHT;

    // Back to the whole screen, for the overlay (in the tiny test, GL leaves
    // its scissor too, so the overlay is cut there as well).
    if (!tiny)
        rdpq_set_scissor(0, 0, 320, 240);
    rdpq_set_mode_standard();

    if (parts & RENDER_DISSOLVE) {
        if (dissolve_snapshot.buffer == NULL) {
            dissolve_snapshot = surface_alloc(FMT_RGBA16, 320, 240);
            uint16_t *texels = dissolve_snapshot.buffer;
            for (int y = 0; y < 240; y++)
                for (int x = 0; x < 320; x++)
                    texels[y * (dissolve_snapshot.stride / 2) + x] = (uint16_t)(((x >> 3) << 11) | ((y >> 3) << 6) | 1);
            data_cache_hit_writeback(dissolve_snapshot.buffer, dissolve_snapshot.stride * 240);
        }
        rdpq_mode_combiner(RDPQ_COMBINER_TEX);
        rdpq_mode_blender(RDPQ_BLENDER_MULTIPLY_CONST);
        rdpq_set_fog_color(RGBA32(0, 0, 0, 128));
        rdpq_tex_blit(&dissolve_snapshot, 0, 0, NULL);
        rdpq_set_mode_standard();
    }
}

void render_unload(void)
{
    // The RSP and the RDP may still be drawing the last frames (up to
    // FRAMES_IN_FLIGHT of them) from the blocks and vertices about to be
    // freed: wait for them first. (Unloading mid-run, to step to the next
    // scene, is TITLE.md's step 3.)
    rspq_wait();
    free_room(&room);
    free_room(&room_plain);
    free_room(&room_split);
    free_room(&room_reload);
    free_room(&room_lerp);
    for (int m = 0; m < scene->mover_count; m++) {
        free_room(&movers[m]);
        if (scene->movers[m].wave_metres > 0.0f)
            wave_close(&waves[m]);
    }
    scene = NULL;
}
