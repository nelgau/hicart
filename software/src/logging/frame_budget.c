#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <libdragon.h>

#include "logging/frame_budget.h"

// See frame_budget.h. Per frame we keep only what the summary's spreads
// need (idle and busy time, in µs); the phases are summed over the run.

#define FB_MAX_FRAMES   4096

static const char *names[FB_PHASES] = { "other", "next", "ahead", "idle", "blit", "audio", "load" };

static fb_phase_t background;               // FB_OTHER, or FB_IDLE
static uint32_t last;                       // TICKS_READ at the last step
static uint64_t total[FB_PHASES];           // ticks, whole run
static uint32_t frame[FB_PHASES];           // ticks, current frame
static uint16_t idle_us[FB_MAX_FRAMES], busy_us[FB_MAX_FRAMES];
static int frames;

// The time since the last step goes to phase.
static void charge(fb_phase_t phase) {
    uint32_t now = TICKS_READ();
    uint32_t dt = now - last;
    frame[phase] += dt;
    total[phase] += dt;
    last = now;
}

void frame_budget_start(void) {
    memset(total, 0, sizeof(total));
    memset(frame, 0, sizeof(frame));
    frames = 0;
    background = FB_OTHER;
    last = TICKS_READ();
}

void frame_budget_step(fb_phase_t phase, bool worked) {
    charge(worked ? phase : background);
}

void frame_budget_idle(void) {
    charge(background);
    background = FB_IDLE;
}

static uint16_t to_us(uint32_t ticks) {
    uint32_t us = TICKS_TO_US(ticks);
    return us > 0xFFFF ? 0xFFFF : us;
}

void frame_budget_drawn(void) {
    charge(FB_BLIT);
    background = FB_OTHER;
    if (frames < FB_MAX_FRAMES) {
        uint32_t busy = 0;
        for (int i = 0; i < FB_PHASES; i++) {
            if (i != FB_IDLE) busy += frame[i];
        }
        idle_us[frames] = to_us(frame[FB_IDLE]);
        busy_us[frames] = to_us(busy);
        frames++;
    }
    memset(frame, 0, sizeof(frame));
}

static int cmp_u16(const void *a, const void *b) {
    return (int)*(const uint16_t *)a - (int)*(const uint16_t *)b;
}

void frame_budget_print_summary(void) {
    if (frames == 0) {
        return;
    }
    uint64_t all = 0;
    for (int i = 0; i < FB_PHASES; i++) all += total[i];

    printf("budget: %d frames, ms per frame:", frames);
    for (int i = 0; i < FB_PHASES; i++) {
        printf(" %s %.2f", names[i], TICKS_TO_US(total[i]) / 1000.0 / frames);
    }
    printf(" (total %.2f)\n", TICKS_TO_US(all) / 1000.0 / frames);

    // Sorting in place is fine: the summary is printed once, at the end.
    qsort(idle_us, frames, sizeof(uint16_t), cmp_u16);
    qsort(busy_us, frames, sizeof(uint16_t), cmp_u16);
    printf("budget: idle min %.2f p5 %.2f p50 %.2f | busy p50 %.2f p95 %.2f max %.2f\n",
        idle_us[0] / 1000.0, idle_us[frames * 5 / 100] / 1000.0, idle_us[frames / 2] / 1000.0,
        busy_us[frames / 2] / 1000.0, busy_us[frames * 95 / 100] / 1000.0, busy_us[frames - 1] / 1000.0);
}
