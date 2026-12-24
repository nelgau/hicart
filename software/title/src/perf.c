#include <stdbool.h>

#include <libdragon.h>
#include <rdp.h>

#include "perf.h"

// The RDP's counters: DP_BUSY, the clocks it spent drawing, and DP_CLOCK,
// all its clocks. They have 24 bits, so they wrap about every quarter
// second; read every frame, the differences are always right. Its share of
// the time is measured two ways, since we haven't yet seen these counters
// on the cart: against the CPU's clock (busy clocks over the RCP's
// frequency), and against DP_CLOCK. They should agree.
#define DP_COUNTER_MASK 0xFFFFFF

static uint64_t frame_start;    // CPU ticks
static uint64_t wait_start;
static uint32_t last_dp_busy;
static uint32_t last_dp_clock;
static uint32_t last_dp_pipe;
static uint32_t last_dp_tmem;
static uint64_t draw_start;
static bool started;

// Over the window since the last report:
static uint64_t window_start;   // CPU ticks
static uint64_t window_start_ms;
static int frames;
static uint64_t working_ticks;      // spent working, not waiting
static uint64_t waiting_ticks;
static uint64_t rdp_busy;       // RCP clocks
static uint64_t rdp_clock;
// Two more of the RDP's counters, for the experiments: DP_PIPE_BUSY, the
// clocks its pipeline (the pixels) was busy, and DP_TMEM_BUSY, the clocks
// its texture memory was (loading textures, and reading texels). DP_BUSY,
// above, counts while it has commands waiting, whether or not it's drawing.
static uint64_t rdp_pipe;
static uint64_t rdp_tmem;
static uint64_t drawing_ticks;  // CPU ticks, perf_draw_begin to _end
static uint64_t wave_ticks;     // CPU ticks moving waves' vertices
static uint64_t wave_vertices;

void perf_wave(uint64_t ticks, int vertices)
{
    wave_ticks += ticks;
    wave_vertices += vertices;
}

static void report_waves(void)
{
    if (wave_vertices) {
        float wave_ms = 1000.0f * wave_ticks / TICKS_PER_SECOND / frames;
        debugf("  waves: %.2f ms a frame, for %d vertices (%.2f us each)\n", wave_ms,
               (int)(wave_vertices / frames), 1e6f * wave_ticks / TICKS_PER_SECOND / wave_vertices);
    }
}

void perf_frame_begin(void)
{
    frame_start = get_ticks();
    if (!started) {
        started = true;
        window_start = frame_start;
        window_start_ms = get_ticks_ms();
        last_dp_busy = *DP_BUSY & DP_COUNTER_MASK;
        last_dp_clock = *DP_CLOCK & DP_COUNTER_MASK;
        last_dp_pipe = *DP_PIPE_BUSY & DP_COUNTER_MASK;
        last_dp_tmem = *DP_TMEM_BUSY & DP_COUNTER_MASK;
    }
}

void perf_wait_begin(void)
{
    wait_start = get_ticks();
}

void perf_wait_end(void)
{
    waiting_ticks += get_ticks() - wait_start;
}

void perf_frame_end(void)
{
    uint64_t now = get_ticks();
    working_ticks += now - frame_start;

    uint32_t dp_busy = *DP_BUSY & DP_COUNTER_MASK;
    rdp_busy += (dp_busy - last_dp_busy) & DP_COUNTER_MASK;
    last_dp_busy = dp_busy;
    uint32_t dp_clock = *DP_CLOCK & DP_COUNTER_MASK;
    rdp_clock += (dp_clock - last_dp_clock) & DP_COUNTER_MASK;
    last_dp_clock = dp_clock;
    uint32_t dp_pipe = *DP_PIPE_BUSY & DP_COUNTER_MASK;
    rdp_pipe += (dp_pipe - last_dp_pipe) & DP_COUNTER_MASK;
    last_dp_pipe = dp_pipe;
    uint32_t dp_tmem = *DP_TMEM_BUSY & DP_COUNTER_MASK;
    rdp_tmem += (dp_tmem - last_dp_tmem) & DP_COUNTER_MASK;
    last_dp_tmem = dp_tmem;

    frames++;
}

void perf_draw_begin(void)
{
    draw_start = get_ticks();
}

void perf_draw_end(void)
{
    drawing_ticks += get_ticks() - draw_start;
}

void perf_restart(void)
{
    window_start = get_ticks();
    window_start_ms = get_ticks_ms();
    frames = 0;
    working_ticks = 0;
    waiting_ticks = 0;
    drawing_ticks = 0;
    rdp_busy = 0;
    rdp_clock = 0;
    rdp_pipe = 0;
    rdp_tmem = 0;
    wave_ticks = 0;
    wave_vertices = 0;
}

// RCP clocks over the frames, in milliseconds a frame.
static float rcp_ms(uint64_t clocks)
{
    return 1000.0f * clocks / RCP_FREQUENCY / frames;
}

void perf_report_now(const char *label)
{
    if (!started || frames == 0) {
        return;
    }
    float seconds = (float)(get_ticks() - window_start) / TICKS_PER_SECOND;
    float draw_ms = 1000.0f * drawing_ticks / TICKS_PER_SECOND / frames;
    debugf("%s: %.1f frames a second; drawn in %.2f ms; RDP pipe %.2f ms, texture memory %.2f, commands waiting %.2f\n",
           label, frames / seconds, draw_ms, rcp_ms(rdp_pipe), rcp_ms(rdp_tmem), rcp_ms(rdp_busy));
    report_waves();
    perf_restart();
}

void perf_report_every(uint32_t ms, const char *note)
{
    uint64_t now_ms = get_ticks_ms();
    if (!started || now_ms - window_start_ms < ms || frames == 0) {
        return;
    }

    float seconds = (float)(get_ticks() - window_start) / TICKS_PER_SECOND;
    float frame_ms = 1000.0f * seconds / frames;
    // The CPU's time was measured with the wait inside it: take it out.
    float wait_ms = 1000.0f * waiting_ticks / TICKS_PER_SECOND / frames;
    float work_ms = 1000.0f * working_ticks / TICKS_PER_SECOND / frames - wait_ms;
    float rdp_share = (float)rdp_busy / RCP_FREQUENCY / seconds;
    float rdp_share_of_clock = rdp_clock ? (float)rdp_busy / rdp_clock : 0.0f;

    debugf("%.1f frames a second; RDP busy %d%% (%d%% of its clock); CPU %.1f ms a frame, waiting %.1f (of %.1f)%s\n",
           frames / seconds, (int)(100.0f * rdp_share + 0.5f), (int)(100.0f * rdp_share_of_clock + 0.5f),
           work_ms, wait_ms, frame_ms, note);
    report_waves();

    perf_restart();
}
