#ifndef SCENE_FILE_H
#define SCENE_FILE_H

#include "title/scene.h"

// A scene from its file (TITLE.md, "Step 2: a scene is a file"), as
// glb2scene.py's write_scene_file writes it; the only way a scene reaches
// the title. Read through the door to the files (io/file.h), its records
// read field by field into a scene_t, its arrays used where they lie.
// Everything it takes, scene_close gives back (TITLE.md, rule 4).
//
// scene_open waits for its read: it polls the I/O layer until the scene is
// in, before the first frame (loading while another scene shows is the
// dissolve's step, scene_load_begin).

// The scene in the file at `path` (rom:/… or card:/…); asserts, saying
// why, if it isn't there or isn't a scene this title reads.
const scene_t *scene_open(const char *path);

// Frees all of it: the scene, its tables, and its arrays.
void scene_close(const scene_t *scene);

// The same, without waiting (TITLE.md, "Step 4"): scene_load_begin starts
// the read; scene_load_poll, called once a frame, moves it along (it polls
// the I/O layer) and gives the scene once it's in, NULL until then. The load is
// freed when it gives the scene. scene_open is these two, waiting.
typedef struct scene_load_s scene_load_t;
scene_load_t *scene_load_begin(const char *path);
const scene_t *scene_load_poll(scene_load_t *load);

// The scenes this build carries (TITLE.md, "Step 3"): scenes.list, in the
// ROM's filesystem, a name a line, in the order the title shows them; each
// scene's file is beside it. scene_list_open reads it (waiting, as
// scene_open does) and says how many; scene_list_path gives the i-th's
// file, rom:/ and all, for scene_open; scene_list_close frees it.
int scene_list_open(void);
const char *scene_list_path(int i);
void scene_list_close(void);

// A scene's start and end (scene.h), read alone from its file, waiting: to
// order the scenes before any is loaded (scene_order.h).
void scene_edges(const char *path, scene_edge_t *start, scene_edge_t *end);

#endif
