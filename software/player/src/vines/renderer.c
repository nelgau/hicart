#include <libdragon.h>
#include <yuv.h>
#include <display.h>
#include <rdpq.h>
#include <rdpq_attach.h>

#include "vines/renderer.h"
#include "logging/av_log.h"
#include "logging/frame_hash.h"
#include "core/resolution.h"

// See renderer.h.

static yuv_blitter_t blitter;
static yuv_colorspace_t frame_colorspace;   // the frames it draws (renderer_open)

// --------------------------------------------------------------------------
// Frames lent to the RDP
//
// A draw queues commands that the RDP runs later: it reads the frame's Y
// plane whenever it gets to them, after the CPU has moved on. So a drawn
// frame stays referenced (video_frame_ref) from when its blit is queued
// until the RDP has finished that draw; the decoder reuses it only once
// nobody references it. The RDP says it has finished with the callback of
// the full sync that ends the draw (rdpq_detach_cb, rdpq.c's RDP
// interrupt). That runs under interrupt, so it only shows the framebuffer
// and counts the draw as finished; the main loop drops the references
// (renderer_release_drawn), never the interrupt.

#define RDP_LENT_MAX    4       // draws in flight: one per framebuffer is plenty

static struct {
    video_frame_t frame;
    uint32_t draw_no;           // the draw that reads it
} rdp_lent[RDP_LENT_MAX];
static int rdp_num_lent;
static uint32_t rdp_draws_queued;           // draws queued for the RDP
static volatile uint32_t rdp_draws_finished; // ...and finished (under interrupt)
static uint32_t rdp_lent_total, rdp_back_total;
static uint32_t rdp_queued_at;              // TICKS_READ when the last draw was queued
static volatile uint32_t rdp_ticks_max;     // the RDP's time for a draw, queued to callback
static volatile uint64_t rdp_ticks_total;

// The full sync's callback, under interrupt: what rdpq_detach_show does,
// plus counting the draw and timing it.
static void rdp_draw_finished(void *disp) {
    display_show((surface_t *)disp);
    uint32_t dt = TICKS_READ() - rdp_queued_at;
    if (dt > rdp_ticks_max) rdp_ticks_max = dt;
    rdp_ticks_total += dt;
    rdp_draws_finished++;
}

// The frame is read by the RDP in draw draw_no.
static void rdp_lend(const video_frame_t *frame, uint32_t draw_no) {
    assertf(rdp_num_lent < RDP_LENT_MAX, "renderer: more than %d frames lent to the RDP", RDP_LENT_MAX);
    video_frame_ref(frame);
    rdp_lent[rdp_num_lent++] = (typeof(rdp_lent[0])){ *frame, draw_no };
    rdp_lent_total++;
}

void renderer_release_drawn(void) {
    uint32_t finished = rdp_draws_finished;
    int kept = 0;
    for (int i = 0; i < rdp_num_lent; i++) {
        if ((int32_t)(finished - rdp_lent[i].draw_no) >= 0) {
            video_frame_unref(&rdp_lent[i].frame);
            rdp_back_total++;
        } else {
            rdp_lent[kept++] = rdp_lent[i];
        }
    }
    rdp_num_lent = kept;
    frame_hash_draws_finished(finished);
}

// --------------------------------------------------------------------------
// Drawing

void renderer_open(int width, int height, const yuv_colorspace_t *colorspace) {
    // The Vines' display, the renderer's own (TITLE.md, "Step 6": each screen
    // owns its display; here, with the code that draws on it, so the two
    // can't disagree): 320 by 240, 32 bits, and two framebuffers, exactly:
    // the blit's one U/V buffer (renderer_try_draw) counts on the next draw
    // waiting for this one to be shown. Closed in renderer_close.
    display_init(hi_resolution(), DEPTH_32_BPP, 2, HI_DISPLAY_GAMMA, FILTERS_RESAMPLE);
    bool vi_16bpp = display_get_bitdepth() == 2;

    yuv_init();
    // Pixel for pixel: the 224x224 frame is centered on the 320x240 screen
    // with a black border (48 px left and right, 8 px top and bottom), not
    // scaled up to 240x240. Scaling would filter frames that already lost
    // resolution when they were encoded for the N64. 320x240 has square
    // pixels on a 4:3 screen, so the frame stays square.
    frame_colorspace = *colorspace;
    blitter = yuv_blitter_new_fmv(
        width, height,
        display_get_width(), display_get_height(),
        &(yuv_fmv_parms_t){
            .cs = &frame_colorspace,
            .zoom = YUV_ZOOM_NONE,
            .enable_dithering = vi_16bpp, // YUV blitter will dither in 16bpp mode
        }
    );
}

void renderer_close(void) {
    rspq_wait();
    renderer_release_drawn();   // the RDP is idle: every lent frame is released
    assertf(rdp_num_lent == 0, "renderer: %d frames still lent to the RDP", rdp_num_lent);
    debugf("rdp: %lu frames lent, %lu released; a draw took the RDP %.2f ms on average, %.2f at the most\n",
        rdp_lent_total, rdp_back_total,
        rdp_draws_finished ? TICKS_TO_US(rdp_ticks_total / rdp_draws_finished) / 1000.0 : 0.0,
        TICKS_TO_US(rdp_ticks_max) / 1000.0);

    yuv_blitter_free(&blitter);
    yuv_close();
    display_close();    // the RDP is idle (above)
}

// Draw frame, and the overlay over it, into fb (renderer_try_draw).
static void draw(surface_t *fb, const video_frame_t *frame, renderer_overlay_t overlay, void *ctx) {
    // Every clip is drawn with the one blitter, set up at the open: each
    // Vine checks that its clip is what it was opened for (media.h), once,
    // when the clip opens (vine.c).
    rdpq_attach(fb, NULL);
    // The blit first has the RSP interleave the frame's U and V planes into
    // libdragon's one U/V buffer (yuv.c, internal_buffer), which the RDP reads
    // while drawing. Reusing it every draw is safe only because there are two
    // framebuffers (renderer_open asserts it): the next draw can't start
    // until this one has been shown, and with rdpq_detach_cb that's after
    // the RDP finished drawing it. Two frames in one draw (a flip) would
    // need a U/V buffer each (VINES, the Vine story, open question 4).
    yuv_frame_t yuv = frame->yuv;
    yuv_blitter_run(&blitter, &yuv);
    // The overlay once the frame is blitted (renderer.h): the caller's.
    if (overlay != NULL) {
        overlay(ctx);
    }
    rdp_lend(frame, ++rdp_draws_queued);
    frame_hash_draw_queued(rdp_draws_queued);
    rdp_queued_at = TICKS_READ();
    rdpq_detach_cb(rdp_draw_finished, fb);
    av_log_drawn(frame->index, fb);
}

bool renderer_try_draw(const video_frame_t *frame, renderer_overlay_t overlay, void *ctx) {
    surface_t *fb = display_try_get();
    if (fb == NULL) {
        return false;
    }
    draw(fb, frame, overlay, ctx);
    return true;
}
