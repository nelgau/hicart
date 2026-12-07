#include <stdio.h>
#include <libdragon.h>

#include "logging/frame_log.h"

#define FRAME_LOG_MAX       4096

typedef enum {
    EV_SKIP_RENDER = 0,
    EV_SEEK = 1,
    EV_SHOW = 2,
    EV_LOOP = 3,
    EV_RESTART = 4,
} frame_ev_t;

typedef struct {
    uint32_t vblank;
    uint16_t idx;
    uint16_t from;
    uint8_t ev;
} frame_event_t;

static volatile uint32_t vblank_count = 0;

static frame_event_t events[FRAME_LOG_MAX];
static int num_events;

static void vblank_handler(void *arg) {
    vblank_count++;
}

void frame_log_init(void) {
    vi_install_vblank_handler(vblank_handler, NULL);
}

static inline void record(frame_ev_t ev, int idx, int from) {
    if (num_events < FRAME_LOG_MAX) {
        events[num_events++] = (frame_event_t){ vblank_count, idx, from, ev };
    }
}

static uint32_t opening_ticks, ready_ticks;    // TICKS_READ at the open and at ready
static bool first_frame_pending;                // the clip's first frame isn't drawn yet

void frame_log_opening(void) {
    opening_ticks = TICKS_READ();
    first_frame_pending = true;
}

void frame_log_ready(void) {
    ready_ticks = TICKS_READ();
}

void frame_log_show(int frame_idx) {
    record(EV_SHOW, frame_idx, 0);
    if (first_frame_pending) {
        debugf("pre-roll: ready %.1f ms after open, frame 0 drawn %.1f ms after open\n",
            TICKS_TO_US(ready_ticks - opening_ticks) / 1000.0, TICKS_TO_US(TICKS_READ() - opening_ticks) / 1000.0);
        first_frame_pending = false;
    }
}

void frame_log_skip(int frame_idx) {
    record(EV_SKIP_RENDER, frame_idx, frame_idx);
}

void frame_log_seek(int new_idx, int from_idx) {
    record(EV_SEEK, new_idx, from_idx);
}

void frame_log_loop(int from_idx) {
    record(EV_LOOP, 0, from_idx);
}

void frame_log_restart(void) {
    record(EV_RESTART, 0, 0);
}

void frame_log_print_summary(void) {
    int hist[5] = {0};          // frames held 0,1,2,3,4+ vblanks (0 = never actually displayed)
    int skips = 0, back = 0, loops = 0, shown = 0;
    bool have_prev = false, loop_since = false, restart_since = false;
    uint32_t prev_vb = 0; uint16_t prev_idx = 0;

    for (int i = 0; i < num_events; i++) {
        frame_event_t *e = &events[i];
        switch (e->ev) {
        case EV_SHOW:
            if (have_prev && restart_since) {
                // The frame before stayed up while the Vine started over.
                printf("restart: f%u held %lu vblanks while the Vine started over\n",
                    prev_idx, e->vblank - prev_vb);
            } else if (have_prev) {
                uint32_t h = e->vblank - prev_vb;      // how long prev frame was on screen
                hist[h >= 4 ? 4 : h]++;
                if (h >= 4 && shown < 20) {
                    printf("L%d f%-3u held %lu%s\n", loops, prev_idx, h, loop_since ? " LOOP" : "");
                    shown++;
                }
            }
            prev_vb = e->vblank; prev_idx = e->idx; have_prev = true;
            loop_since = false; restart_since = false;
            break;
        case EV_RESTART: restart_since = true; break;
        case EV_SKIP_RENDER: skips++; break;
        case EV_SEEK:
            if (e->idx < e->from) back++; else skips += e->idx - e->from;
            break;
        case EV_LOOP: loops++; loop_since = true; break;
        }
    }
    printf("n=%d loops=%d skips=%d back=%d\n", num_events, loops, skips, back);
    printf("held 0:%d 1:%d 2:%d 3:%d 4+:%d\n", hist[0], hist[1], hist[2], hist[3], hist[4]);
}
