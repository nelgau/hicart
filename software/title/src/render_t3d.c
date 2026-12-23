#include <libdragon.h>
#include <t3d/t3d.h>
#include <t3d/t3dmath.h>

#include "render.h"
#include "umbrella.h"

const char *const RENDER_NAME = "Tiny3D";

// Tiny3D's positions are whole numbers, so the world here is in
// millimetres: the scene's metres, times this.
#define MM 1000.0f

// The RSP holds this many vertices at once (T3D_VERTEX_CACHE_SIZE).
#define CACHE_VERTICES 70

// Enough for any scene the brief allows (at most 4).
#define MAX_TEXTURES 8

// The RSP reads a matrix when it reaches it, so each frame in flight gets
// its own (the display has three framebuffers).
#define FRAMES_IN_FLIGHT 3

static const scene_t *scene;
static T3DViewport viewport;
static T3DViewport tiny_viewport;

static T3DVertPacked *room_vertices;
static rspq_block_t *room_block;
static T3DMat4FP *identity;
static T3DMat4FP *umbrella_matrices;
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
        out.m[3][r] *= MM;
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
    return (int16_t)roundf(metres * MM);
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
        pair->normA = 0;
    } else {
        pair->posB[0] = pos[0]; pair->posB[1] = pos[1]; pair->posB[2] = pos[2];
        pair->rgbaB = mesh_rgba(mesh, i);
        pair->stB[0] = st[0]; pair->stB[1] = st[1];
        pair->normB = 0;
    }
}

static surface_t texture_surfaces[MAX_TEXTURES];

static void set_texture(const scene_texture_t *texture, surface_t *surface)
{
    rdpq_texparms_t parms = { 0 };
    parms.s.repeats = texture->repeat_s ? REPEAT_INFINITE : 1;
    parms.t.repeats = texture->repeat_t ? REPEAT_INFINITE : 1;
    parms.s.mirror = texture->mirror_s ? MIRROR_REPEAT : MIRROR_NONE;
    parms.t.mirror = texture->mirror_t ? MIRROR_REPEAT : MIRROR_NONE;
    rdpq_mode_filter(texture->nearest ? FILTER_POINT : FILTER_BILINEAR);
    rdpq_tex_upload(TILE0, surface, &parms);
}

static void build_room(void)
{
    // At most three vertices a triangle, plus one to pad each batch.
    int room_capacity = 0;
    int largest_mesh = 0;
    for (int m = 0; m < scene->mesh_count; m++) {
        room_capacity += scene->meshes[m].index_count + scene->meshes[m].index_count / 3 + 2;
        if (scene->meshes[m].vertex_count > largest_mesh)
            largest_mesh = scene->meshes[m].vertex_count;
    }
    room_vertices = malloc_uncached(sizeof(T3DVertPacked) * (room_capacity / 2 + 1));
    int16_t *slot_of = malloc(sizeof(int16_t) * largest_mesh);
    int used = 0;       // vertices packed so far (always even between batches)

    for (int t = 0; t < scene->texture_count; t++) {
        const scene_texture_t *texture = &scene->textures[t];
        texture_surfaces[t] = surface_make((void *)texture->texels, FMT_I8,
                                           texture->width, texture->height, texture->width);
    }

    rspq_block_begin();
    t3d_matrix_push(identity);
    for (int m = 0; m < scene->mesh_count; m++) {
        const scene_mesh_t *mesh = &scene->meshes[m];
        const scene_texture_t *texture = mesh->texture >= 0 ? &scene->textures[mesh->texture] : NULL;

        // The room's light is in its colours: nothing is lit here.
        if (texture != NULL) {
            rdpq_mode_combiner(RDPQ_COMBINER_TEX_SHADE);
            set_texture(texture, &texture_surfaces[mesh->texture]);
            t3d_state_set_drawflags(T3D_FLAG_SHADED | T3D_FLAG_TEXTURED | T3D_FLAG_DEPTH | T3D_FLAG_NO_LIGHT);
        } else {
            rdpq_mode_combiner(RDPQ_COMBINER_SHADE);
            t3d_state_set_drawflags(T3D_FLAG_SHADED | T3D_FLAG_DEPTH | T3D_FLAG_NO_LIGHT);
        }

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
                    pack(&room_vertices[at / 2], at % 2, mesh, v, texture);
                    batch_size++;
                }
            }
        }
        used = batch_first + ((batch_size + 1) & ~1);
    }
    t3d_matrix_pop(1);
    room_block = rspq_block_end();

    assertf(used <= room_capacity, "the room's vertices overran: %d of %d", used, room_capacity);
    free(slot_of);
}

// ---------------------------------------------------------------------------

void render_open(const scene_t *s)
{
    scene = s;
    t3d_init((T3DInitParams){});

    identity = malloc_uncached(sizeof(T3DMat4FP));
    T3DMat4 one;
    t3d_mat4_identity(&one);
    t3d_mat4_to_fixed(identity, &one);
    umbrella_matrices = malloc_uncached(sizeof(T3DMat4FP) * FRAMES_IN_FLIGHT);

    viewport = t3d_viewport_create();
    t3d_viewport_set_projection(&viewport, T3D_DEG_TO_RAD(scene->yfov_degrees), scene->znear * MM, scene->zfar * MM);
    tiny_viewport = t3d_viewport_create();
    t3d_viewport_set_area(&tiny_viewport, 0, 240 - RENDER_TINY_HEIGHT, RENDER_TINY_WIDTH, RENDER_TINY_HEIGHT);
    t3d_viewport_set_projection(&tiny_viewport, T3D_DEG_TO_RAD(scene->yfov_degrees), scene->znear * MM, scene->zfar * MM);

    build_room();
    umbrella_open();
}

void render_frame(float sway, float bob, float spin, bool tiny, int parts)
{
    T3DViewport *vp = tiny ? &tiny_viewport : &viewport;

    // The camera, and its drift: the world turned a little about the
    // umbrella's centre, as in GL.
    T3DMat4 view = from_gl(scene->view);
    T3DMat4 umbrella = from_gl(scene->umbrella);
    float cx = umbrella.m[3][0], cy = umbrella.m[3][1], cz = umbrella.m[3][2];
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

    color_t background = RGBA32((uint8_t)(RENDER_BACKGROUND[0] * 255), (uint8_t)(RENDER_BACKGROUND[1] * 255),
                                (uint8_t)(RENDER_BACKGROUND[2] * 255), 0xFF);
    t3d_screen_clear_color(background);
    t3d_screen_clear_depth();

    if (parts & RENDER_ROOM) {
        rspq_block_run(room_block);
    }

    // The umbrella, lit: GL's ambient (its own 0.2, and the light's 0.6),
    // and the light from above, fixed in the world.
    uint8_t ambient[4] = { 204, 204, 204, 0xFF };
    uint8_t diffuse[4] = { (uint8_t)(LIGHT_DIFFUSE[0] * 255), (uint8_t)(LIGHT_DIFFUSE[1] * 255),
                           (uint8_t)(LIGHT_DIFFUSE[2] * 255), 0xFF };
    T3DVec3 direction = {{ LIGHT_DIRECTION[0], LIGHT_DIRECTION[1], LIGHT_DIRECTION[2] }};
    t3d_vec3_norm(&direction);
    t3d_light_set_ambient(ambient);
    t3d_light_set_directional(0, diffuse, &direction);
    t3d_light_set_count(1);

    T3DMat4 spin_z = rotation(spin, 2);
    T3DMat4 model = times(&umbrella, &spin_z);
    T3DMat4FP *matrix = &umbrella_matrices[frame_slot];
    frame_slot = (frame_slot + 1) % FRAMES_IN_FLIGHT;
    t3d_mat4_to_fixed(matrix, &model);

    if (parts & RENDER_UMBRELLA) {
        rdpq_mode_combiner(RDPQ_COMBINER_SHADE);
        t3d_state_set_drawflags(T3D_FLAG_SHADED | T3D_FLAG_DEPTH);
        t3d_matrix_push(matrix);
        umbrella_draw();
        t3d_matrix_pop(1);
    }

    // Back to the whole screen, for the overlay (in the tiny test, GL leaves
    // its scissor too, so the overlay is cut there as well).
    if (!tiny)
        rdpq_set_scissor(0, 0, 320, 240);
    rdpq_set_mode_standard();
}

void render_close(void)
{
    umbrella_close();
    rspq_block_free(room_block);
    free_uncached(room_vertices);
    free_uncached(umbrella_matrices);
    free_uncached(identity);
    t3d_destroy();
}
