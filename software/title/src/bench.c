#include <libdragon.h>

#include "bench.h"
#include "perf.h"
#include "render.h"
#include "title.h"

// Each experiment draws part of the scene, and finishes each frame before
// starting the next, so a frame's time is all its own: none of it hidden
// behind the frame before. The frame-rate cap is off meanwhile.
typedef struct {
    const char *name;
    int parts;
    bool tiny;
} experiment_t;

static const experiment_t EXPERIMENTS[] = {
    { "clear only", 0, false },
    { "room", RENDER_ROOM | RENDER_DEPTH, false },
    { "umbrella", RENDER_UMBRELLA | RENDER_DEPTH, false },
    { "both", RENDER_ALL, false },
    { "both, no depth buffer", RENDER_ROOM | RENDER_UMBRELLA, false },
    { "both, tiny", RENDER_ALL, true },
    { "clear only, tiny", 0, true },
};
#define EXPERIMENT_COUNT (sizeof(EXPERIMENTS) / sizeof(EXPERIMENTS[0]))

// All of them, twice, to see that the numbers hold.
#define ROUNDS 2

// Each one runs this long; what's measured starts after the first second,
// once it has settled.
#define SETTLE_MS 1000
#define MEASURE_MS 3000

static bool running;
static float fps_after;
static int current;         // counts through ROUNDS * EXPERIMENT_COUNT
static uint32_t began_ms;
static bool measuring;

static void begin(void)
{
    const experiment_t *e = &EXPERIMENTS[current % EXPERIMENT_COUNT];
    title_test(e->parts, e->tiny, true);
    began_ms = get_ticks_ms();
    measuring = false;
}

void bench_start(float fps)
{
    if (running) {
        return;
    }
    fps_after = fps;
    debugf("experiments: %d, each for %d seconds, twice\n", (int)EXPERIMENT_COUNT, (SETTLE_MS + MEASURE_MS) / 1000);
    display_set_fps_limit(0.0f);
    running = true;
    current = 0;
    begin();
}

bool bench_frame(void)
{
    if (!running) {
        return false;
    }
    uint32_t elapsed = get_ticks_ms() - began_ms;
    if (!measuring && elapsed >= SETTLE_MS) {
        perf_restart();
        measuring = true;
    }
    if (elapsed < SETTLE_MS + MEASURE_MS) {
        return true;
    }

    perf_report_now(EXPERIMENTS[current % EXPERIMENT_COUNT].name);
    current++;
    if (current < ROUNDS * (int)EXPERIMENT_COUNT) {
        begin();
        return true;
    }

    title_test(RENDER_ALL, false, false);
    display_set_fps_limit(fps_after);
    running = false;
    debugf("experiments: done\n");
    perf_restart();
    return false;
}
