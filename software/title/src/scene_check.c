// The proof of step 2 (TITLE.md, "Step 2: a scene is a file"), on the
// console: the scene from its file is the same as the same scene compiled
// in, field by field and every array byte for byte; and opening and closing
// it leaves the heap as it was (VINES, rule 5's check: used, free and
// fragmented alike). Built only for the check (make CFLAGS_EXTRA=
// -DSCENE_FILE_CHECK), which logs what it finds and goes on to the title.
#ifdef SCENE_FILE_CHECK

#include <string.h>

#include <libdragon.h>

#include "scene.h"
#include "scene_check.h"
#include "scene_file.h"

static int differences;

static void differ(const char *what, int index)
{
    if (differences++ < 20)
        debugf("scene file check: %s %d differs\n", what, index);
}

static void same_bytes(const void *a, const void *b, size_t n, const char *what, int index)
{
    if ((a == NULL) != (b == NULL) || (a != NULL && memcmp(a, b, n) != 0))
        differ(what, index);
}

#define SAME(field, what, index) do { if (memcmp(&(a->field), &(b->field), sizeof a->field) != 0) differ(what, index); } while (0)

static void compare(const scene_t *a, const scene_t *b)
{
    SAME(yfov_degrees, "yfov_degrees", 0);
    SAME(aspect, "aspect", 0);
    SAME(znear, "znear", 0);
    SAME(zfar, "zfar", 0);
    SAME(view, "view", 0);
    SAME(focus, "focus", 0);
    SAME(fog_near, "fog_near", 0);
    SAME(fog_far, "fog_far", 0);
    SAME(fog_colour, "fog_colour", 0);
    SAME(has_background, "has_background", 0);
    SAME(background, "background", 0);
    SAME(has_light, "has_light", 0);
    SAME(light_direction, "light_direction", 0);
    SAME(light_colour, "light_colour", 0);
    SAME(light_ambient, "light_ambient", 0);
    SAME(texture_count, "texture_count", 0);
    SAME(mesh_count, "mesh_count", 0);
    SAME(mover_count, "mover_count", 0);
    if (differences)
        return;     // the counts differ: the tables can't be compared

    for (int t = 0; t < a->texture_count; t++) {
        const scene_texture_t *x = &a->textures[t], *y = &b->textures[t];
        if (x->width != y->width || x->height != y->height || x->repeat_s != y->repeat_s
            || x->repeat_t != y->repeat_t || x->mirror_s != y->mirror_s || x->mirror_t != y->mirror_t
            || x->nearest != y->nearest || x->colour != y->colour || x->cutout != y->cutout
            || x->palette_colours != y->palette_colours || x->index_bits != y->index_bits
            || x->soft_alpha != y->soft_alpha)
            differ("texture", t);
        // The texels' size, as the renderer reads them (render_t3d.c).
        int bits = x->soft_alpha ? (x->colour ? 32 : x->soft_alpha == 8 ? 16 : 8)
                 : x->palette != NULL ? x->index_bits
                 : x->colour ? 16 : 8;
        same_bytes(x->texels, y->texels, (size_t)x->width * x->height * bits / 8, "texture's texels", t);
        same_bytes(x->palette, y->palette, 2 * (size_t)x->palette_colours, "texture's palette", t);
    }
    for (int m = 0; m < a->mesh_count; m++) {
        const scene_mesh_t *x = &a->meshes[m], *y = &b->meshes[m];
        if (x->vertex_count != y->vertex_count || x->index_count != y->index_count || x->texture != y->texture
            || x->mover != y->mover || x->glass != y->glass || x->background != y->background
            || x->two_colour != y->two_colour || memcmp(x->shade_colour, y->shade_colour, 3) != 0) {
            differ("mesh", m);
            continue;
        }
        size_t v = (size_t)x->vertex_count;
        same_bytes(x->positions, y->positions, 12 * v, "mesh's positions", m);
        same_bytes(x->colours, y->colours, 4 * v, "mesh's colours", m);
        same_bytes(x->texcoords, y->texcoords, 8 * v, "mesh's texture coordinates", m);
        same_bytes(x->indices, y->indices, 2 * (size_t)x->index_count, "mesh's indices", m);
        same_bytes(x->normals, y->normals, 12 * v, "mesh's normals", m);
    }
    for (int n = 0; n < a->mover_count; n++)
        same_bytes(&a->movers[n], &b->movers[n], sizeof a->movers[n], "mover", n);
}

static bool heap_same(const heap_stats_t *a, const heap_stats_t *b)
{
    return a->used == b->used && a->free == b->free && a->fragmented == b->fragmented;
}

void scene_file_check(const scene_t *compiled_in, const char *path)
{
    // Once first, so anything the filesystem keeps after its first use is
    // there before the heap is measured.
    scene_close(scene_open(path));

    heap_stats_t before, after_once, after_twice;
    sys_get_heap_stats(&before);
    const scene_t *loaded = scene_open(path);
    compare(compiled_in, loaded);
    scene_close(loaded);
    sys_get_heap_stats(&after_once);
    scene_close(scene_open(path));
    sys_get_heap_stats(&after_twice);

    if (differences)
        debugf("scene file check: %s: %d differences from the scene compiled in\n", path, differences);
    else
        debugf("scene file check: %s: the same as the scene compiled in, field by field and byte by byte\n", path);
    bool same = heap_same(&before, &after_once) && heap_same(&before, &after_twice);
    debugf("scene file check: the heap after open and close, twice: %s (used %d, free %d, fragmented %d; "
           "after: %d, %d, %d)\n", same ? "the same" : "DIFFERENT", before.used, before.free, before.fragmented,
           after_twice.used, after_twice.free, after_twice.fragmented);
}

#endif
