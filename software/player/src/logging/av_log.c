#include <stdio.h>
#include <stdlib.h>
#include <libdragon.h>

#include "logging/av_log.h"

// See av_log.h. Raw values are recorded at the vblank; heard time and the
// offsets are worked out in av_log_print_summary.

#define AV_LOG_MAX      2048
#define AV_MAX_FB       4
#define AUDIO_QUEUE_UNSEEN  1000    // no mix seen yet with the queue filled

typedef struct {
    uint32_t vblank;    // the vblank the frame appears at
    int32_t mixed;      // samples mixed on the channel (wave rate); INT32_MIN: unknown
    float audio_latency;    // seconds until a sample mixed now is heard (audio_get_output_latency)
    uint16_t idx;       // the frame's index in the clip
    uint8_t show_to_appear; // vblanks from the show being queued to the frame appearing
    bool after_restart; // the first frame to appear since the Vine started over
} av_event_t;

typedef struct {
    uint32_t start, end;    // physical address range of the framebuffer
    uint32_t serial;        // bumped at every draw into it
    uint32_t drawn_vblank;
    uint16_t idx;
    bool after_restart;     // the first frame drawn since the Vine started over
} av_fb_t;

static av_event_t events[AV_LOG_MAX];
static int num_events;

static av_fb_t fbs[AV_MAX_FB];
static uint32_t serial;
static uint32_t onscreen_serial;
static volatile uint32_t vblanks;

static int channel;
static float clip_fps;
static int clip_wave_hz;
static int clip_loop;           // samples
static volatile bool mixing;
static volatile int32_t mixed_snapshot = INT32_MIN;
static bool restart_pending;    // the Vine started over; no frame has been drawn since

// The audio queue (DESIGN, "The audio queue"): the fewest buffers still
// queued when a mix began, and the longest between two mixes. Counted from
// the first mix that leaves the queue full: at boot it starts empty.
static bool queue_filled;
static int queue_lowest = AUDIO_QUEUE_UNSEEN;
static uint64_t last_mix_us;
static uint64_t longest_between_mixes_us;

static void vblank_handler(void *arg) {
    vblanks++;
    // display.c's handler ran first (it was installed first) and picked the
    // framebuffer for the next field; the register write happens after all
    // handlers, so the pending value is what will be scanned out.
    uint32_t origin = vi_read(VI_ORIGIN) & 0x00FFFFFF;
    av_fb_t *fb = NULL;
    for (int i = 0; i < AV_MAX_FB; i++) {
        if (fbs[i].end && origin >= fbs[i].start && origin < fbs[i].end) {
            fb = &fbs[i];
            break;
        }
    }
    if (!fb || fb->serial == onscreen_serial || num_events >= AV_LOG_MAX) {
        return;
    }
    onscreen_serial = fb->serial;

    uint32_t show_to_appear = vblanks - fb->drawn_vblank;
    events[num_events++] = (av_event_t){
        .vblank = vblanks,
        .mixed = mixing ? INT32_MIN : mixed_snapshot,
        .audio_latency = audio_get_output_latency(),
        .idx = fb->idx,
        .show_to_appear = show_to_appear > 255 ? 255 : show_to_appear,
        .after_restart = fb->after_restart,
    };
}

void av_log_init(int ch) {
    channel = ch;
    vi_install_vblank_handler(vblank_handler, NULL);
}

void av_log_close(void) {
    vi_uninstall_vblank_handler(vblank_handler, NULL);
}

void av_log_clip(float fps, int wave_hz, int loop_samples) {
    clip_fps = fps;
    clip_wave_hz = wave_hz;
    clip_loop = loop_samples;
}

void av_log_drawn(int frame_idx, const surface_t *fb) {
    uint32_t start = PhysicalAddr(fb->buffer);
    uint32_t end = start + fb->stride * fb->height;
    disable_interrupts();
    av_fb_t *slot = NULL;
    for (int i = 0; i < AV_MAX_FB && !slot; i++) {
        if (fbs[i].start == start && fbs[i].end == end) slot = &fbs[i];
    }
    for (int i = 0; i < AV_MAX_FB && !slot; i++) {
        if (!fbs[i].end) slot = &fbs[i];
    }
    assertf(slot, "av_log: more than %d framebuffers", AV_MAX_FB);
    *slot = (av_fb_t){ start, end, ++serial, vblanks, frame_idx, restart_pending };
    restart_pending = false;
    enable_interrupts();
}

void av_log_restart(void) {
    restart_pending = true;
}

void av_log_mix_begin(void) {
    uint64_t now = get_ticks_us();
    if (queue_filled) {
        int queued = audio_get_queued_buffers();
        if (queued < queue_lowest) {
            queue_lowest = queued;
        }
        if (now - last_mix_us > longest_between_mixes_us) {
            longest_between_mixes_us = now - last_mix_us;
        }
    }
    last_mix_us = now;
    mixing = true;
}

void av_log_mix_end(void) {
    mixed_snapshot = mixer_ch_playing(channel) ? (int32_t)mixer_ch_get_pos(channel) : INT32_MIN;
    mixing = false;
    if (audio_get_queued_buffers() == audio_get_num_buffers()) {
        queue_filled = true;
    }
}

// x moved by whole loops into [-loop/2, loop/2): the short way round.
static double round_loop(double x, double loop) {
    while (x >= loop / 2) x -= loop;
    while (x < -loop / 2) x += loop;
    return x;
}

static int cmp_f(const void *a, const void *b) {
    float x = *(const float *)a, y = *(const float *)b;
    return x < y ? -1 : x > y;
}

void av_log_print_summary(void) {
    if (num_events == 0) {
        return;
    }
    float fps = clip_fps;
    int wave_hz = clip_wave_hz;
    double loop_ms = clip_loop * 1000.0 / wave_hz;
    int buf_len = audio_get_buffer_length();
    int ai_hz = audio_get_frequency();
    static float steady[AV_LOG_MAX];
    int n_steady = 0, unknown = 0, pass = 0;
    int lat_hist[4] = {0};
    int prev_idx = -1;
    // Self-check: between two frames, the heard clock must have moved as
    // much as the vblanks did (across the seams too: the audio never stops).
    double vblank_ms = 1000.0 / vi_get_refresh_rate();
    double prev_heard = 0;
    uint32_t prev_vblank = 0;
    bool have_prev = false;
    int checked = 0, jumps = 0;

#ifdef HI_AV_DUMP
    printf("av: dump vblank idx mixed audio_latency_ms show_to_appear\n");
#endif
    for (int i = 0; i < num_events; i++) {
        av_event_t *e = &events[i];
#ifdef HI_AV_DUMP
        printf("av: ev %lu %u %ld %.3f %u\n", e->vblank, e->idx, (long)e->mixed,
            e->audio_latency * 1000.0, e->show_to_appear);
#endif
        lat_hist[e->show_to_appear > 3 ? 3 : e->show_to_appear]++;
        bool first_of_pass = (int)e->idx < prev_idx || i == 0 || e->after_restart;
        if (first_of_pass && i > 0) pass++;
        prev_idx = e->idx;
        if (e->after_restart) {
            have_prev = false;      // the audio started over: no step to check
        }
        if (e->mixed == INT32_MIN) {
            unknown++;
            have_prev = false;
            if (first_of_pass) {
                printf("av: pass %d starts: f%u offset unknown (the vblank fell mid-mix)\n", pass, e->idx);
            }
            continue;
        }
        // Heard = mixed - the audio output's latency (the speaker's
        // arithmetic), within the audio's loop; the offset and the steps
        // between frames are taken the short way round it.
        double heard_ms = (e->mixed - (double)e->audio_latency * wave_hz) * 1000.0 / wave_hz;
        float off = round_loop(heard_ms - e->idx * 1000.0 / fps, loop_ms);
        if (have_prev) {
            double err = round_loop(heard_ms - prev_heard, loop_ms) - (e->vblank - prev_vblank) * vblank_ms;
            checked++;
            if (err > 1.0 || err < -1.0) jumps++;
        }
        prev_heard = heard_ms;
        prev_vblank = e->vblank;
        have_prev = true;
        if (first_of_pass) {
            printf("av: pass %d starts%s: f%u offset %+.1f ms (heard %+.1f ms, audio latency %.1f ms)\n",
                pass, e->after_restart ? " (restart)" : "", e->idx, off, heard_ms, e->audio_latency * 1000.0);
        } else if (e->idx >= 3) {
            steady[n_steady++] = off;
        }
    }
    if (n_steady > 0) {
        qsort(steady, n_steady, sizeof(float), cmp_f);
        printf("av: steady (f3 on, %d frames): min %+.1f p5 %+.1f median %+.1f p95 %+.1f max %+.1f ms\n",
            n_steady, steady[0], steady[n_steady * 5 / 100], steady[n_steady / 2],
            steady[n_steady * 95 / 100], steady[n_steady - 1]);
    }
    printf("av: %d frames appeared, %d unknown (mid-mix or audio stopped); show-to-appear vblanks 0:%d 1:%d 2:%d 3+:%d; AI buffers %d x %d samples at %d Hz\n",
        num_events, unknown, lat_hist[0], lat_hist[1], lat_hist[2], lat_hist[3],
        audio_get_num_buffers(), buf_len, ai_hz);
    if (queue_lowest != AUDIO_QUEUE_UNSEEN) {
        printf("av: audio queue: at its lowest, %d of %d buffers still queued as a mix began (%.0f ms of %.0f used); longest between mixes %.1f ms\n",
            queue_lowest, audio_get_num_buffers(),
            (audio_get_num_buffers() - queue_lowest) * buf_len * 1000.0 / ai_hz,
            audio_get_num_buffers() * buf_len * 1000.0 / ai_hz, longest_between_mixes_us / 1000.0);
    }
    printf("av: heard clock self-check: %d of %d steps off by more than 1 ms from the vblanks\n",
        jumps, checked);

    // On screen: how long each frame stayed, in vblanks to the next one's
    // appearance (the last frame isn't counted). The first pass's first
    // frames, and the last frame of each pass (at the seam), separately.
    int held[5] = {0};
    printf("av: on screen, first frames held:");
    for (int i = 0; i + 1 < num_events && i < 6; i++) {
        printf(" f%u %lu", events[i].idx, events[i + 1].vblank - events[i].vblank);
    }
    printf("\nav: on screen, the last frame of each pass held:");
    int restarts = 0;
    for (int i = 0; i + 1 < num_events; i++) {
        uint32_t h = events[i + 1].vblank - events[i].vblank;
        if (events[i + 1].after_restart) {
            restarts++;             // up while the Vine started over: not counted
            continue;
        }
        held[h > 4 ? 4 : h]++;
        if (events[i + 1].idx < events[i].idx) {
            printf(" f%u %lu", events[i].idx, h);
        }
    }
    printf("\nav: on screen, held 0:%d 1:%d 2:%d 3:%d 4+:%d\n", held[0], held[1], held[2], held[3], held[4]);
    if (restarts > 0) {
        printf("av: on screen, %d frames up while the Vine started over aren't counted\n", restarts);
    }
}
