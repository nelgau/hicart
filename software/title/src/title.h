// The title screen, as one screen with an open and a close, so it can move
// into the player as it is: everything it takes, it takes in title_open,
// and gives back in title_close.
#ifndef TITLE_H
#define TITLE_H

#include <stdbool.h>

void title_open(void);

// One frame: move the scene on, and draw it to the next display buffer.
void title_frame(void);

void title_close(void);

// For the experiments (bench.c): what to draw (render.h's RENDER_ALL,
// normally), whether in the tiny corner, and whether to finish each frame
// before going on (perf_draw_begin and _end time it).
void title_test(int parts, bool tiny, bool finish);

#endif
