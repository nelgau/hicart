#include <stdio.h>
#include <stdlib.h>
#include <libdragon.h>

#include "av_log.h"
#include "speaker.h"

// See av_log.h. Raw values are recorded at the vblank; heard time and the
// offsets are worked out in av_log_print_summary.

#define AV_LOG_MAX      2048
#define AV_MAX_FB       4

// The AI's registers (libdragon's audio.c keeps its own pointer private).
#define AI_LEN_REG      ((volatile uint32_t *)0xA4500004)   // bytes left in the current DMA
#define AI_STATUS_REG   ((volatile uint32_t *)0xA450000C)
#define MI_INTR_REG     ((volatile uint32_t *)0xA4300008)
#define MI_INTR_AI      (1 << 2)

typedef struct {
    uint32_t vblank;    // the vblank the picture appears at
    int32_t mixed;      // samples mixed on the channel (wave rate); INT32_MIN: unknown
    uint16_t idx;       // the picture's index in the clip
    uint16_t ai_len;    // bytes left in the AI's current buffer
    uint8_t queued;     // AI buffers holding mixed, unheard samples (incl. the playing one)
    uint8_t ai_status;  // AI status: bit 0 busy, bit 1 full; bit 2: AI interrupt pending
    uint8_t latency;    // vblanks from the show being queued to the picture appearing
    uint8_t pad;
} av_event_t;

typedef struct {
    uint32_t start, end;    // physical address range of the framebuffer
    uint32_t serial;        // bumped at every draw into it
    uint32_t drawn_vblank;
    uint16_t idx;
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

    // Status first: in ares, reading it brings the AI up to date with the
    // CPU, so the length read right after is current.
    uint32_t status = *AI_STATUS_REG;
    uint32_t len = *AI_LEN_REG & 0x3FFFF;
    int queued = audio_get_queued_buffers();
    // A buffer the AI finished while interrupts are off (we're in one) is
    // still counted as queued until audio.c's AI handler runs: its interrupt
    // is pending.
    bool ai_pending = *MI_INTR_REG & MI_INTR_AI;
    uint32_t lat = vblanks - fb->drawn_vblank;
    events[num_events++] = (av_event_t){
        .vblank = vblanks,
        .mixed = mixing ? INT32_MIN : mixed_snapshot,
        .idx = fb->idx,
        .ai_len = len > 0xFFFF ? 0xFFFF : len,
        .queued = queued,
        .ai_status = ((status >> 30) & 1) | (((status >> 31) & 1) << 1) | (ai_pending << 2),
        .latency = lat > 255 ? 255 : lat,
    };
}

void av_log_init(int ch, float fps, int wave_hz, int loop_samples) {
    channel = ch;
    clip_fps = fps;
    clip_wave_hz = wave_hz;
    clip_loop = loop_samples;
    vi_install_vblank_handler(vblank_handler, NULL);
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
    *slot = (av_fb_t){ start, end, ++serial, vblanks, frame_idx };
    enable_interrupts();
}

void av_log_mix_begin(void) {
    mixing = true;
}

void av_log_mix_end(void) {
    mixed_snapshot = mixer_ch_playing(channel) ? (int32_t)mixer_ch_get_pos(channel) : INT32_MIN;
    mixing = false;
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
    // Self-check: between two pictures, the heard clock must have moved as
    // much as the vblanks did (across the seams too: the sound never stops).
    double vblank_ms = 1000.0 / vi_get_refresh_rate();
    double prev_heard = 0;
    uint32_t prev_vblank = 0;
    bool have_prev = false;
    int checked = 0, jumps = 0;

#ifdef HI_AV_DUMP
    printf("av: dump vblank idx mixed queued ai_len status latency\n");
#endif
    for (int i = 0; i < num_events; i++) {
        av_event_t *e = &events[i];
#ifdef HI_AV_DUMP
        printf("av: ev %lu %u %ld %u %u %u %u\n", e->vblank, e->idx, (long)e->mixed,
            e->queued, e->ai_len, e->ai_status, e->latency);
#endif
        lat_hist[e->latency > 3 ? 3 : e->latency]++;
        bool first_of_pass = (int)e->idx < prev_idx || i == 0;
        if (first_of_pass && i > 0) pass++;
        prev_idx = e->idx;
        if (e->mixed == INT32_MIN) {
            unknown++;
            have_prev = false;
            if (first_of_pass) {
                printf("av: pass %d starts: f%u offset unknown (the vblank fell mid-mix)\n", pass, e->idx);
            }
            continue;
        }
        // Heard = mixed - not yet played (the speaker's arithmetic), within
        // the sound's loop; the offset and the steps between pictures are
        // taken the short way round it.
        int unheard = speaker_unheard_samples(e->queued, e->ai_len, e->ai_status & 4);
        double heard_ms = (e->mixed - (double)unheard * wave_hz / ai_hz) * 1000.0 / wave_hz;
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
            printf("av: pass %d starts: f%u offset %+.1f ms (heard %+.1f ms, %d buffers + %d samples unheard)\n",
                pass, e->idx, off, heard_ms, e->queued, e->ai_len / 4);
        } else if (e->idx >= 3) {
            steady[n_steady++] = off;
        }
    }
    if (n_steady > 0) {
        qsort(steady, n_steady, sizeof(float), cmp_f);
        printf("av: steady (f3 on, %d pictures): min %+.1f p5 %+.1f median %+.1f p95 %+.1f max %+.1f ms\n",
            n_steady, steady[0], steady[n_steady * 5 / 100], steady[n_steady / 2],
            steady[n_steady * 95 / 100], steady[n_steady - 1]);
    }
    printf("av: %d pictures appeared, %d unknown (mid-mix or audio stopped); show-to-appear vblanks 0:%d 1:%d 2:%d 3+:%d; AI buffers %d x %d samples at %d Hz\n",
        num_events, unknown, lat_hist[0], lat_hist[1], lat_hist[2], lat_hist[3],
        audio_get_num_buffers(), buf_len, ai_hz);
    printf("av: heard clock self-check: %d of %d steps off by more than 1 ms from the vblanks\n",
        jumps, checked);

    // On screen: how long each picture stayed, in vblanks to the next one's
    // appearance (the last picture isn't counted). The first pass's first
    // pictures, and the last picture of each pass (at the seam), separately.
    int held[5] = {0};
    printf("av: on screen, first pictures held:");
    for (int i = 0; i + 1 < num_events && i < 6; i++) {
        printf(" f%u %lu", events[i].idx, events[i + 1].vblank - events[i].vblank);
    }
    printf("\nav: on screen, the last picture of each pass held:");
    for (int i = 0; i + 1 < num_events; i++) {
        uint32_t h = events[i + 1].vblank - events[i].vblank;
        held[h > 4 ? 4 : h]++;
        if (events[i + 1].idx < events[i].idx) {
            printf(" f%u %lu", events[i].idx, h);
        }
    }
    printf("\nav: on screen, held 0:%d 1:%d 2:%d 3:%d 4+:%d\n", held[0], held[1], held[2], held[3], held[4]);
}
