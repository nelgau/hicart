#include <libdragon.h>
#include <t3d/t3d.h>

#include "umbrella.h"

// The canopy for Tiny3D: its triangles' vertices in Tiny3D's packed form,
// two to a T3DVertPacked, in millimetres (Tiny3D's positions are whole
// numbers). They stay in memory: the RSP fetches them by DMA every frame.
static T3DVertPacked *packed;
static rspq_block_t *canopy_block;

// The RSP holds 70 vertices at once; the canopy goes in batches of 22
// triangles (66 vertices, an even number, as the packing needs).
#define BATCH_TRIANGLES 22

// Millimetres in a unit of the canopy (one unit across).
#define MM 1000.0f

static uint32_t rgba(const umbrella_vertex_t *v)
{
    uint32_t r = (uint32_t)(v->rgb[0] * v->shade + 0.5f);
    uint32_t g = (uint32_t)(v->rgb[1] * v->shade + 0.5f);
    uint32_t b = (uint32_t)(v->rgb[2] * v->shade + 0.5f);
    return (r << 24) | (g << 16) | (b << 8) | 0xFF;
}

void umbrella_open(void)
{
    static umbrella_vertex_t vertices[UMBRELLA_VERTICES];
    umbrella_mesh(vertices);

    packed = malloc_uncached(sizeof(T3DVertPacked) * UMBRELLA_VERTICES / 2);
    for (int i = 0; i < UMBRELLA_VERTICES; i += 2) {
        const umbrella_vertex_t *a = &vertices[i];
        const umbrella_vertex_t *b = &vertices[i + 1];
        packed[i / 2] = (T3DVertPacked){
            .posA = { (int16_t)(a->x * MM), (int16_t)(a->y * MM), (int16_t)(a->z * MM) },
            .normA = t3d_vert_pack_normal(&(T3DVec3){{ a->nx, a->ny, a->nz }}),
            .rgbaA = rgba(a),
            .posB = { (int16_t)(b->x * MM), (int16_t)(b->y * MM), (int16_t)(b->z * MM) },
            .normB = t3d_vert_pack_normal(&(T3DVec3){{ b->nx, b->ny, b->nz }}),
            .rgbaB = rgba(b),
        };
    }

    // Loads and draws, worked out once; the matrix it's drawn in is set
    // before it runs.
    rspq_block_begin();
    int triangles = UMBRELLA_VERTICES / 3;
    for (int first = 0; first < triangles; first += BATCH_TRIANGLES) {
        int count = triangles - first < BATCH_TRIANGLES ? triangles - first : BATCH_TRIANGLES;
        t3d_vert_load(packed + first * 3 / 2, 0, count * 3);
        t3d_tri_draw_unindexed(0, count);
        t3d_tri_sync();
    }
    canopy_block = rspq_block_end();
}

void umbrella_draw(void)
{
    rspq_block_run(canopy_block);
}

void umbrella_close(void)
{
    rspq_block_free(canopy_block);
    free_uncached(packed);
}
