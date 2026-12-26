#ifndef SCENE_CHECK_H
#define SCENE_CHECK_H

#include "scene.h"

// The proof of step 2, on the console (scene_check.c): built only with
// -DSCENE_FILE_CHECK.
void scene_file_check(const scene_t *compiled_in, const char *path);

#endif
