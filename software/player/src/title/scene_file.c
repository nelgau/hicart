#include <malloc.h>
#include <string.h>

#include <libdragon.h>

#include "io/file.h"
#include "title/scene_file.h"

// The file's shape (glb2scene.py, write_scene_file, where it's written): in
// the cart's byte order, so its numbers and arrays are read as they are.
#define MAGIC "HISC"
#define VERSION 5       // 2: the scene's start and end (scene.h); 3: live, either, still;
                        // 4: a mover's behaviors, each its kind, size and numbers;
                        // 5: a mover can sit inside another
#define HEADER_BYTES 12
#define SCENE_BYTES 152
// Where the scene's start and end lie (its record's last two bytes but the
// counts and offsets): read alone by scene_edges, at boot, to order the
// scenes before any is loaded; the parse checks they're where it finds them.
#define EDGES_AT (HEADER_BYTES + 126)
#define TEXTURE_BYTES 24
#define MESH_BYTES 40
#define MOVER_BYTES 116
#define TEXTURE_FLAGS_REPEAT_S 1
#define TEXTURE_FLAGS_REPEAT_T 2
#define TEXTURE_FLAGS_MIRROR_S 4
#define TEXTURE_FLAGS_MIRROR_T 8
#define TEXTURE_FLAGS_NEAREST 16
#define TEXTURE_FLAGS_COLOR 32
#define TEXTURE_FLAGS_CUTOUT 64
#define MESH_FLAGS_GLASS 1
#define MESH_FLAGS_BACKGROUND 2
#define MESH_FLAGS_TWO_COLOR 4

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

// One behavior (scene.h): its kind, its numbers' size, its numbers. The
// size is checked against the kind's, so a file and a loader that don't
// agree on a kind say so.
static void read_behavior(cursor_t *c, scene_behavior_t *b, const char *path)
{
    b->kind = (scene_behavior_kind_t)u32(c);
    uint32_t size = u32(c);
    int count = 0;
    float *numbers = NULL;
    switch (b->kind) {
    case SCENE_SWING: count = 3; numbers = &b->swing.degrees; break;
    case SCENE_ROCK:  count = 4; numbers = &b->rock.degrees; break;
    case SCENE_SLIDE: count = 3; numbers = &b->slide.meters; break;
    case SCENE_SPIN:  count = 1; numbers = &b->spin.seconds; break;
    case SCENE_WAVE:  count = 5; numbers = &b->wave.meters; break;
    case SCENE_LOOK:  count = 5; numbers = &b->look.across; break;
    default: assertf(false, "scene_file: %s: a behavior of kind %d, not one known", path, (int)b->kind);
    }
    assertf(size == 4 * (uint32_t)count, "scene_file: %s: a behavior of kind %d with %lu bytes of numbers, not %d",
            path, (int)b->kind, (unsigned long)size, 4 * count);
    floats(c, numbers, count);
}

static bool has_wave(const scene_mover_t *mover)
{
    for (int i = 0; i < mover->behavior_count; i++)
        if (mover->behaviors[i].kind == SCENE_WAVE)
            return true;
    return false;
}

// ---------------------------------------------------------------------------
// Waiting for the door (file.h): submit, then wait.

// Room for whole sectors, as the door's reads land.
static uint32_t room_for(uint32_t size)
{
    return (size + FILE_SECTOR_SIZE - 1) & ~(uint32_t)(FILE_SECTOR_SIZE - 1);
}

// Where the read from offset ends: its piece's end, or the file's.
static uint32_t read_end(const file_t *file, uint32_t offset)
{
    uint32_t end = file_piece_end(file, offset);
    return end < file->size ? end : file->size;
}

// The scratch the door may use for an open (the card walks its folders in
// it; the ROM leaves it alone), for the opens that wait: one at a time.
static __attribute__((aligned(FILE_ALIGN))) uint8_t scratch[FILE_SECTOR_SIZE];

// Opens path, waiting; it must be there.
static void open_waiting(const char *path, file_t *file)
{
    file_open_t open = { .path = path, .file = file, .scratch = scratch };
    file_open_submit(&open, 0);
    assertf(file_open_wait(&open), "scene_file: no %s", path);
}

// Reads len bytes of file, from offset, into dst, waiting.
static void read_waiting(const file_t *file, uint32_t offset, uint32_t len, void *dst)
{
    file_read_t read = { .file = file, .offset = offset, .len = len, .dst = dst };
    file_read_submit(&read, 0);
    file_read_wait(&read);
}

static uint8_t *read_whole(const char *path, uint32_t *size)
{
    file_t file;
    open_waiting(path, &file);
    uint32_t room = room_for(file.size);
    uint8_t *bytes = memalign(FILE_ALIGN, room);
    assertf(bytes != NULL, "scene_file: no memory for %s (%lu bytes)", path, (unsigned long)room);
    // A piece at a time (in the ROM, one piece).
    for (uint32_t offset = 0; offset < file.size;) {
        uint32_t end = read_end(&file, offset);
        read_waiting(&file, offset, end - offset, bytes + offset);
        offset = end;
    }
    *size = file.size;
    return bytes;
}

// A scene's start and end alone, from its file's first sector, waiting.
void scene_edges(const char *path, scene_edge_t *start, scene_edge_t *end)
{
    file_t file;
    open_waiting(path, &file);
    assertf(file.size >= HEADER_BYTES + SCENE_BYTES, "scene_file: %s isn't a scene file", path);

    uint8_t *head = memalign(FILE_ALIGN, FILE_SECTOR_SIZE);
    assertf(head != NULL, "scene_file: no memory to read %s's head", path);
    uint32_t len = read_end(&file, 0);
    if (len > FILE_SECTOR_SIZE) {
        len = FILE_SECTOR_SIZE;     // the first sector, or all of a shorter file
    }
    read_waiting(&file, 0, len, head);
    assertf(memcmp(head, MAGIC, 4) == 0, "scene_file: %s isn't a scene file", path);
    uint32_t version = ((uint32_t)head[4] << 24) | ((uint32_t)head[5] << 16) | ((uint32_t)head[6] << 8) | head[7];
    assertf(version == VERSION, "scene_file: %s is version %lu; this title reads %d", path, (unsigned long)version,
            VERSION);
    assertf(head[EDGES_AT] <= SCENE_STILL && head[EDGES_AT + 1] <= SCENE_STILL,
            "scene_file: %s: its start or end isn't one known", path);
    *start = (scene_edge_t)head[EDGES_AT];
    *end = (scene_edge_t)head[EDGES_AT + 1];
    free(head);
}

// ---------------------------------------------------------------------------
// Loading without waiting (TITLE.md, "Step 4"): an open, then a read a piece
// at a time, each moved along by the I/O layer's poll, then the parse.

struct scene_load_s {
    __attribute__((aligned(FILE_ALIGN))) uint8_t scratch[FILE_SECTOR_SIZE];   // the open's
    const char *path;
    file_t file;
    file_open_t open;
    file_read_t read;
    int found;                  // 0: still looking; 1: there; -1: not
    bool read_done;
    uint32_t offset;            // read to here
    uint8_t *bytes;
};

static void load_opened(file_open_t *o, bool here, void *ctx)
{
    (void)o;
    ((scene_load_t *)ctx)->found = here ? 1 : -1;
}

static void load_read(file_read_t *r, void *ctx)
{
    (void)r;
    ((scene_load_t *)ctx)->read_done = true;
}

static const scene_t *parse(const char *path, uint8_t *bytes, uint32_t size);

static void next_piece(scene_load_t *load)
{
    uint32_t end = read_end(&load->file, load->offset);
    load->read = (file_read_t){ .file = &load->file, .offset = load->offset, .len = end - load->offset,
                                .dst = load->bytes + load->offset, .done = load_read, .ctx = load };
    load->read_done = false;
    file_read_submit(&load->read, 0);
}

scene_load_t *scene_load_begin(const char *path)
{
    scene_load_t *load = memalign(FILE_ALIGN, sizeof *load);
    assertf(load != NULL, "scene_file: no memory to load %s", path);
    *load = (scene_load_t){ .path = path };
    load->open = (file_open_t){ .path = path, .file = &load->file, .scratch = load->scratch,
                                .done = load_opened, .ctx = load };
    file_open_submit(&load->open, 0);
    return load;
}

const scene_t *scene_load_poll(scene_load_t *load)
{
    io_poll();
    if (load->found == 0)
        return NULL;
    assertf(load->found > 0, "scene_file: no %s", load->path);
    if (load->bytes == NULL) {
        uint32_t room = room_for(load->file.size);
        load->bytes = memalign(FILE_ALIGN, room);
        assertf(load->bytes != NULL, "scene_file: no memory for %s (%lu bytes)", load->path, (unsigned long)room);
        next_piece(load);
        return NULL;
    }
    if (!load->read_done)
        return NULL;
    // A piece at a time (in the ROM, one piece).
    load->offset = read_end(&load->file, load->offset);
    if (load->offset < load->file.size) {
        next_piece(load);
        return NULL;
    }
    const scene_t *scene = parse(load->path, load->bytes, load->file.size);
    free(load);
    return scene;
}

const scene_t *scene_open(const char *path)
{
    scene_load_t *load = scene_load_begin(path);
    const scene_t *scene;
    while ((scene = scene_load_poll(load)) == NULL)
        ;
    return scene;
}

// The file's records, read into a scene_t; the arrays used where they lie.
static const scene_t *parse(const char *path, uint8_t *bytes, uint32_t size)
{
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
    bytes3(&c, s.fog_color);
    s.has_background = u8(&c);
    bytes3(&c, s.background);
    s.has_light = u8(&c);
    floats(&c, s.light_direction, 3);
    bytes3(&c, s.light_color);
    bytes3(&c, s.light_ambient);
    assertf(c.at == EDGES_AT, "scene_file: the start and end aren't where scene_edges reads them");
    s.start = u8(&c);
    s.end = u8(&c);
    assertf(s.start <= SCENE_STILL && s.end <= SCENE_STILL, "scene_file: %s: its start or end isn't one known", path);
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
        texture->color = flags & TEXTURE_FLAGS_COLOR;
        texture->cutout = flags & TEXTURE_FLAGS_CUTOUT;
        texture->soft_alpha = u8(&c);
        texture->index_bits = u8(&c);
        texture->palette_colors = u16(&c);
        skip(&c, 2);
        uint32_t texels = u32(&c), texel_bytes = u32(&c), palette = u32(&c);
        texture->texels = array(&c, texels, texel_bytes, "a texture's texels");
        texture->palette = array(&c, palette, 2 * (uint32_t)texture->palette_colors, "a palette");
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
        mesh->two_color = flags & MESH_FLAGS_TWO_COLOR;
        bytes3(&c, mesh->shade_color);
        uint32_t v = (uint32_t)mesh->vertex_count;
        mesh->positions = array(&c, u32(&c), 12 * v, "a mesh's positions");
        mesh->colors = array(&c, u32(&c), 4 * v, "a mesh's colors");
        mesh->texcoords = array(&c, u32(&c), 8 * v, "a mesh's texture coordinates");
        mesh->indices = array(&c, u32(&c), 2 * (uint32_t)mesh->index_count, "a mesh's indices");
        mesh->normals = array(&c, u32(&c), 12 * v, "a mesh's normals");
    }

    c.at = mover_at;
    for (int n = 0; n < s.mover_count; n++) {
        scene_mover_t *mover = &movers[n];
        *mover = (scene_mover_t){ 0 };
        floats(&c, mover->matrix, 16);
        floats(&c, mover->local, 16);
        mover->parent = (int)u32(&c) - 1;
        assertf(mover->parent < n, "scene_file: %s: a mover inside one that isn't before it", path);
        mover->behavior_count = (int)u32(&c);
        uint32_t listed = u32(&c);
        assertf(mover->behavior_count >= 1 && mover->behavior_count <= SCENE_MAX_BEHAVIORS,
                "scene_file: %s: a mover with %d behaviors", path, mover->behavior_count);
        cursor_t b = { c.bytes, c.size, listed };
        assertf(array(&c, listed, 8, "a mover's behaviors") != NULL, "scene_file: %s: a mover's behaviors missing",
                path);
        for (int i = 0; i < mover->behavior_count; i++)
            read_behavior(&b, &mover->behaviors[i], path);
        assertf(scene_mover_wave(mover) != NULL || !has_wave(mover),
                "scene_file: %s: a mover's wave isn't first", path);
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

// The scenes live beside their list: each one's path is the list's folder,
// its name, and ".scene". Where the list is, is where they all are.
#define LIST_PATH "rom:/scenes.list"
#define MAX_SCENES 16
#define MAX_NAME 64

static int list_count;
static char (*list_paths)[MAX_NAME];    // each the list's folder, a name, and ".scene"

int scene_list_open(void)
{
    uint32_t size;
    uint8_t *bytes = read_whole(LIST_PATH, &size);
    list_paths = malloc(MAX_SCENES * MAX_NAME);
    assertf(list_paths != NULL, "scene_file: no memory for the list");
    list_count = 0;
    uint32_t folder = strrchr(LIST_PATH, '/') + 1 - LIST_PATH;     // rom:/
    uint32_t start = 0;
    for (uint32_t at = 0; at <= size; at++) {
        if (at < size && bytes[at] != '\n')
            continue;
        uint32_t length = at - start;
        if (length > 0) {
            assertf(list_count < MAX_SCENES, "scene_file: more than %d scenes in %s", MAX_SCENES, LIST_PATH);
            assertf(folder + length + sizeof ".scene" <= MAX_NAME, "scene_file: a name too long in %s", LIST_PATH);
            char *path = list_paths[list_count];
            memcpy(path, LIST_PATH, folder);
            memcpy(path + folder, bytes + start, length);
            memcpy(path + folder + length, ".scene", sizeof ".scene");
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
