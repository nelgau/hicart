#include <malloc.h>
#include <string.h>

#include <libdragon.h>

#include "rom_file.h"
#include "scene_file.h"

// The file's shape (glb2scene.py, write_scene_file, where it's written): in
// the cart's byte order, so its numbers and arrays are read as they are.
#define MAGIC "HISC"
#define VERSION 1
#define HEADER_BYTES 12
#define SCENE_BYTES 152
#define TEXTURE_BYTES 24
#define MESH_BYTES 40
#define MOVER_BYTES 116
#define TEXTURE_FLAGS_REPEAT_S 1
#define TEXTURE_FLAGS_REPEAT_T 2
#define TEXTURE_FLAGS_MIRROR_S 4
#define TEXTURE_FLAGS_MIRROR_T 8
#define TEXTURE_FLAGS_NEAREST 16
#define TEXTURE_FLAGS_COLOUR 32
#define TEXTURE_FLAGS_CUTOUT 64
#define MESH_FLAGS_GLASS 1
#define MESH_FLAGS_BACKGROUND 2
#define MESH_FLAGS_TWO_COLOUR 4

// What scene_open took, kept beside the scene so scene_close finds it: the
// file's bytes, and the scene's tables, in one block of their own.
typedef struct {
    scene_t scene;              // first: scene_close is handed its address
    uint8_t *bytes;
} opened_t;

// ---------------------------------------------------------------------------
// Reading the file's records, field by field: a cursor over its bytes.

typedef struct {
    const uint8_t *bytes;
    uint32_t size;
    uint32_t at;
} cursor_t;

static uint32_t u32(cursor_t *c)
{
    assertf(c->at + 4 <= c->size, "scene_file: a record runs past the file's end");
    const uint8_t *p = c->bytes + c->at;
    c->at += 4;
    return ((uint32_t)p[0] << 24) | ((uint32_t)p[1] << 16) | ((uint32_t)p[2] << 8) | p[3];
}

static uint16_t u16(cursor_t *c)
{
    assertf(c->at + 2 <= c->size, "scene_file: a record runs past the file's end");
    const uint8_t *p = c->bytes + c->at;
    c->at += 2;
    return (uint16_t)((p[0] << 8) | p[1]);
}

static uint8_t u8(cursor_t *c)
{
    assertf(c->at + 1 <= c->size, "scene_file: a record runs past the file's end");
    return c->bytes[c->at++];
}

static float f32(cursor_t *c)
{
    uint32_t bits = u32(c);
    float v;
    memcpy(&v, &bits, sizeof v);
    return v;
}

static void floats(cursor_t *c, float *out, int n)
{
    for (int i = 0; i < n; i++)
        out[i] = f32(c);
}

static void bytes3(cursor_t *c, uint8_t out[3])
{
    for (int i = 0; i < 3; i++)
        out[i] = u8(c);
}

static void skip(cursor_t *c, uint32_t n)
{
    c->at += n;
}

// An array in the file: where it lies, checked to be inside it and aligned
// as the RDP and the CPU need; or NULL, where the file says none (0).
static const void *array(const cursor_t *c, uint32_t offset, uint32_t bytes, const char *what)
{
    if (offset == 0)
        return NULL;
    assertf(offset % 8 == 0, "scene_file: %s at %lu, not aligned", what, (unsigned long)offset);
    assertf(offset + bytes <= c->size, "scene_file: %s runs past the file's end", what);
    return c->bytes + offset;
}

// ---------------------------------------------------------------------------
// Waiting for the door: submit, then poll until it's done.

static void found(void *ctx, rom_find_t *f, bool here)
{
    (void)f;
    *(int *)ctx = here ? 1 : -1;
}

static void read_done(void *ctx, rom_read_t *r)
{
    (void)r;
    *(bool *)ctx = true;
}

static uint8_t *read_whole(const char *path, uint32_t *size)
{
    rom_file_t file;
    int answer = 0;
    rom_find_t find = { .path = path, .file = &file, .done = found, .ctx = &answer };
    rom_find_submit(&find, 0);
    while (answer == 0)
        rom_file_poll();
    assertf(answer > 0, "scene_file: no %s in the ROM's filesystem", path);

    // Room for whole sectors, as the door's reads land.
    uint32_t room = (file.size + ROM_FILE_SECTOR_SIZE - 1) & ~(uint32_t)(ROM_FILE_SECTOR_SIZE - 1);
    uint8_t *bytes = memalign(ROM_FILE_ALIGN, room);
    assertf(bytes != NULL, "scene_file: no memory for %s (%lu bytes)", path, (unsigned long)room);
    // A piece at a time, as the card's reads go (in the ROM, one piece).
    for (uint32_t offset = 0; offset < file.size;) {
        uint32_t end = rom_file_piece_end(&file, offset);
        bool done = false;
        rom_read_t read = { .file = &file, .offset = offset, .len = end - offset, .dst = bytes + offset,
                            .done = read_done, .ctx = &done };
        rom_read_submit(&read, 0);
        while (!done)
            rom_file_poll();
        offset = end;
    }
    *size = file.size;
    return bytes;
}

// ---------------------------------------------------------------------------

const scene_t *scene_open(const char *path)
{
    uint32_t size;
    uint8_t *bytes = read_whole(path, &size);
    cursor_t c = { bytes, size, 0 };

    assertf(size >= HEADER_BYTES + SCENE_BYTES && memcmp(bytes, MAGIC, 4) == 0,
            "scene_file: %s isn't a scene file", path);
    skip(&c, 4);
    uint32_t version = u32(&c);
    assertf(version == VERSION, "scene_file: %s is version %lu; this title reads %d", path,
            (unsigned long)version, VERSION);
    assertf(u32(&c) == size, "scene_file: %s isn't the size it says", path);

    // The scene's record.
    scene_t s = { 0 };
    s.yfov_degrees = f32(&c);
    s.aspect = f32(&c);
    s.znear = f32(&c);
    s.zfar = f32(&c);
    floats(&c, s.view, 16);
    floats(&c, s.focus, 3);
    s.fog_near = f32(&c);
    s.fog_far = f32(&c);
    bytes3(&c, s.fog_colour);
    s.has_background = u8(&c);
    bytes3(&c, s.background);
    s.has_light = u8(&c);
    floats(&c, s.light_direction, 3);
    bytes3(&c, s.light_colour);
    bytes3(&c, s.light_ambient);
    skip(&c, 2);
    s.texture_count = (int)u32(&c);
    uint32_t texture_at = u32(&c);
    s.mesh_count = (int)u32(&c);
    uint32_t mesh_at = u32(&c);
    s.mover_count = (int)u32(&c);
    uint32_t mover_at = u32(&c);

    // The tables the scene points to, in one block with it.
    size_t tables = sizeof(opened_t) + sizeof(scene_texture_t) * s.texture_count
                  + sizeof(scene_mesh_t) * s.mesh_count + sizeof(scene_mover_t) * s.mover_count;
    opened_t *opened = malloc(tables);
    assertf(opened != NULL, "scene_file: no memory for %s's tables", path);
    scene_texture_t *textures = (scene_texture_t *)(opened + 1);
    scene_mesh_t *meshes = (scene_mesh_t *)(textures + s.texture_count);
    scene_mover_t *movers = (scene_mover_t *)(meshes + s.mesh_count);

    c.at = texture_at;
    for (int t = 0; t < s.texture_count; t++) {
        scene_texture_t *texture = &textures[t];
        *texture = (scene_texture_t){ 0 };
        texture->width = u16(&c);
        texture->height = u16(&c);
        uint16_t flags = u16(&c);
        texture->repeat_s = flags & TEXTURE_FLAGS_REPEAT_S;
        texture->repeat_t = flags & TEXTURE_FLAGS_REPEAT_T;
        texture->mirror_s = flags & TEXTURE_FLAGS_MIRROR_S;
        texture->mirror_t = flags & TEXTURE_FLAGS_MIRROR_T;
        texture->nearest = flags & TEXTURE_FLAGS_NEAREST;
        texture->colour = flags & TEXTURE_FLAGS_COLOUR;
        texture->cutout = flags & TEXTURE_FLAGS_CUTOUT;
        texture->soft_alpha = u8(&c);
        texture->index_bits = u8(&c);
        texture->palette_colours = u16(&c);
        skip(&c, 2);
        uint32_t texels = u32(&c), texel_bytes = u32(&c), palette = u32(&c);
        texture->texels = array(&c, texels, texel_bytes, "a texture's texels");
        texture->palette = array(&c, palette, 2 * (uint32_t)texture->palette_colours, "a palette");
    }

    c.at = mesh_at;
    for (int m = 0; m < s.mesh_count; m++) {
        scene_mesh_t *mesh = &meshes[m];
        *mesh = (scene_mesh_t){ 0 };
        mesh->vertex_count = (int)u32(&c);
        mesh->index_count = (int)u32(&c);
        mesh->texture = (int)u32(&c);
        mesh->mover = (int)u32(&c);
        uint8_t flags = u8(&c);
        mesh->glass = flags & MESH_FLAGS_GLASS;
        mesh->background = flags & MESH_FLAGS_BACKGROUND;
        mesh->two_colour = flags & MESH_FLAGS_TWO_COLOUR;
        bytes3(&c, mesh->shade_colour);
        uint32_t v = (uint32_t)mesh->vertex_count;
        mesh->positions = array(&c, u32(&c), 12 * v, "a mesh's positions");
        mesh->colours = array(&c, u32(&c), 4 * v, "a mesh's colours");
        mesh->texcoords = array(&c, u32(&c), 8 * v, "a mesh's texture coordinates");
        mesh->indices = array(&c, u32(&c), 2 * (uint32_t)mesh->index_count, "a mesh's indices");
        mesh->normals = array(&c, u32(&c), 12 * v, "a mesh's normals");
    }

    c.at = mover_at;
    for (int n = 0; n < s.mover_count; n++) {
        scene_mover_t *mover = &movers[n];
        *mover = (scene_mover_t){ 0 };
        floats(&c, mover->matrix, 16);
        mover->swing_degrees = f32(&c);
        mover->swing_seconds = f32(&c);
        mover->roll_radius = f32(&c);
        mover->slide_metres = f32(&c);
        mover->slide_seconds = f32(&c);
        mover->swing_phase = f32(&c);
        mover->slide_phase = f32(&c);
        mover->wave_metres = f32(&c);
        mover->wave_seconds = f32(&c);
        mover->wave_length = f32(&c);
        mover->wave_depth = f32(&c);
        mover->wave_shade = f32(&c);
        mover->spin_seconds = f32(&c);
    }

    s.textures = s.texture_count ? textures : NULL;
    s.meshes = meshes;
    s.movers = s.mover_count ? movers : NULL;
    opened->scene = s;
    opened->bytes = bytes;
    return &opened->scene;
}

void scene_close(const scene_t *scene)
{
    opened_t *opened = (opened_t *)scene;
    free(opened->bytes);
    free(opened);
}

// ---------------------------------------------------------------------------
// The list

#define LIST_PATH "scenes.list"
#define MAX_SCENES 16
#define MAX_NAME 64

static int list_count;
static char (*list_paths)[MAX_NAME];    // each a name and ".scene"

int scene_list_open(void)
{
    uint32_t size;
    uint8_t *bytes = read_whole(LIST_PATH, &size);
    list_paths = malloc(MAX_SCENES * MAX_NAME);
    assertf(list_paths != NULL, "scene_file: no memory for the list");
    list_count = 0;
    uint32_t start = 0;
    for (uint32_t at = 0; at <= size; at++) {
        if (at < size && bytes[at] != '\n')
            continue;
        uint32_t length = at - start;
        if (length > 0) {
            assertf(list_count < MAX_SCENES, "scene_file: more than %d scenes in %s", MAX_SCENES, LIST_PATH);
            assertf(length + sizeof ".scene" <= MAX_NAME, "scene_file: a name too long in %s", LIST_PATH);
            memcpy(list_paths[list_count], bytes + start, length);
            memcpy(list_paths[list_count] + length, ".scene", sizeof ".scene");
            list_count++;
        }
        start = at + 1;
    }
    free(bytes);
    assertf(list_count > 0, "scene_file: %s names no scenes", LIST_PATH);
    return list_count;
}

const char *scene_list_path(int i)
{
    assertf(i >= 0 && i < list_count, "scene_file: no scene %d of %d", i, list_count);
    return list_paths[i];
}

void scene_list_close(void)
{
    free(list_paths);
    list_paths = NULL;
    list_count = 0;
}
