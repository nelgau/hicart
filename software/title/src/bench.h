// The experiments: L starts them. They measure what each part of the scene
// costs, one part at a time, for about a minute, a line in the log each,
// then the title goes back to how it was.
#ifndef BENCH_H
#define BENCH_H

#include <stdbool.h>

// `fps_after`: the frame-rate cap to put back when they're done (0 for
// none).
void bench_start(float fps_after);

// Called once a frame, after it's drawn. True while the experiments run.
bool bench_frame(void);

#endif
