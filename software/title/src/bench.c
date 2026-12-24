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

#ifdef BENCH_COST
// For the cost bench (scripts/cost-bench.sh): only what a scene costs, a
// frame cleared, one with the room, and one with the room and the umbrella
// (the same, in a scene without one), so each test scene takes seconds.
static const experiment_t EXPERIMENTS[] = {
    { "clear only", 0, false },
    { "room", RENDER_ROOM | RENDER_DEPTH, false },
    { "both", RENDER_ALL, false },
    // The second run's questions: what the room costs without the depth
    // buffer; with its textures blending two colours; and the whole scene
    // with a crossfade's snapshot over it.
    { "room without depth", RENDER_ROOM, false },
    { "room in two colours", RENDER_ROOM | RENDER_DEPTH | RENDER_LERP, false },
    { "both dissolving", RENDER_ALL | RENDER_DISSOLVE, false },
};
#else
static const experiment_t EXPERIMENTS[] = {
    { "clear only", 0, false },
    { "room", RENDER_ROOM | RENDER_DEPTH, false },
    { "room, no depth buffer", RENDER_ROOM, false },
    { "room, tiny", RENDER_ROOM | RENDER_DEPTH, true },
    // What the triangles cost: no textures, and four times as many.
    { "room, no textures", RENDER_ROOM | RENDER_PLAIN | RENDER_DEPTH, false },
    { "room, textures loaded for every batch", RENDER_ROOM | RENDER_RELOAD | RENDER_DEPTH, false },
    { "room in quarters", RENDER_ROOM | RENDER_SPLIT | RENDER_DEPTH, false },
    { "room in quarters, no depth buffer", RENDER_ROOM | RENDER_SPLIT, false },
    { "room in quarters, tiny", RENDER_ROOM | RENDER_SPLIT | RENDER_DEPTH, true },
    { "umbrella", RENDER_UMBRELLA | RENDER_DEPTH, false },
    { "both", RENDER_ALL, false },
    { "both, no depth buffer", RENDER_ROOM | RENDER_UMBRELLA, false },
    { "both, tiny", RENDER_ALL, true },
    { "clear only, tiny", 0, true },
};
#endif
#define EXPERIMENT_COUNT (sizeof(EXPERIMENTS) / sizeof(EXPERIMENTS[0]))

// All of them, twice, to see that the numbers hold.
#define ROUNDS 2

// Each one runs this long; what's measured starts after the first half
// second, once it has settled.
#define SETTLE_MS 500
#define MEASURE_MS 2500

static bool running;
static float fps_after;
static int current;         // counts through ROUNDS * EXPERIMENT_COUNT
static uint64_t began_ms;
static bool measuring;

// Past the experiments this renderer can't do (render.h's RENDER_CAN).
static void skip_impossible(void)
{
    while (current < ROUNDS * (int)EXPERIMENT_COUNT) {
        int extras = EXPERIMENTS[current % EXPERIMENT_COUNT].parts & (RENDER_PLAIN | RENDER_SPLIT | RENDER_RELOAD);
        if ((extras & ~RENDER_CAN) == 0)
            return;
        current++;
    }
}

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
    debugf("experiments: up to %d, each for %d seconds, twice\n", (int)EXPERIMENT_COUNT, (SETTLE_MS + MEASURE_MS) / 1000);
    display_set_fps_limit(0.0f);
    running = true;
    current = 0;
    skip_impossible();
    begin();
}

bool bench_frame(void)
{
    if (!running) {
        return false;
    }
    uint64_t elapsed = get_ticks_ms() - began_ms;
    if (!measuring && elapsed >= SETTLE_MS) {
        perf_restart();
        measuring = true;
    }
    if (elapsed < SETTLE_MS + MEASURE_MS) {
        return true;
    }

    perf_report_now(EXPERIMENTS[current % EXPERIMENT_COUNT].name);
    current++;
    skip_impossible();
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
