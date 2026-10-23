#include <libdragon.h>

#include "core/fade.h"

// See fade.h.

fade_t fade_none(void) {
    return (fade_t){ .started_ms = get_ticks_ms(), .duration_ms = 0, .out = false };
}

fade_t fade_in(int duration_ms) {
    return (fade_t){ .started_ms = get_ticks_ms(), .duration_ms = duration_ms, .out = false };
}

fade_t fade_out(int duration_ms) {
    return (fade_t){ .started_ms = get_ticks_ms(), .duration_ms = duration_ms, .out = true };
}

// How far through the fade it is: 0 at its start, 1 at its end and after.
static float through(const fade_t *fade) {
    if (fade->duration_ms <= 0) {
        return 1.0f;
    }
    uint64_t elapsed = get_ticks_ms() - fade->started_ms;
    if (elapsed >= (uint64_t)fade->duration_ms) {
        return 1.0f;
    }
    return (float)elapsed / fade->duration_ms;
}

float fade_shown(const fade_t *fade) {
    float t = through(fade);
    if (fade->out) {
        return 1.0f - t;
    }
    return t;
}

bool fade_done(const fade_t *fade) {
    return through(fade) >= 1.0f;
}

// The RDP's blender mixes the black in by its alpha (RDPQ_BLENDER_MULTIPLY:
// the black times alpha, plus what's there times one minus alpha). The
// mode is saved and put back, so whatever draws next finds it as it was.
void fade_cover(float shown) {
    if (shown >= 1.0f) {
        return;
    }
    float covered = 1.0f - shown;
    uint8_t alpha = (uint8_t)(covered * 255.0f + 0.5f);
    rdpq_mode_push();
    rdpq_set_mode_standard();
    rdpq_mode_combiner(RDPQ_COMBINER_FLAT);
    rdpq_mode_blender(RDPQ_BLENDER_MULTIPLY);
    rdpq_set_prim_color(RGBA32(0, 0, 0, alpha));
    rdpq_fill_rectangle(0, 0, display_get_width(), display_get_height());
    rdpq_mode_pop();
}
