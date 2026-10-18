#include <libdragon.h>
#include <yuv.h>
#include <display.h>
#include <rdpq.h>
#include <rdpq_attach.h>

#include "renderer.h"
#include "av_log.h"
#include "frame_hash.h"

// See renderer.h.

static yuv_blitter_t blitter;

// --------------------------------------------------------------------------
// When a frame appears
//
// A frame drawn now is shown when the RDP finishes it (display_show, from
// the RDP's callback) and scanned out from the next vblank on. So the lead
// is the time to the next vblank, read from the VI: it counts the field's
// half-lines (vi_get_scanline) from 0 to its total (VI_V_TOTAL), with the
// vblank interrupt at line VI_V_CURRENT_VBLANK, and the lines left to it,
// as a share of the field, are the time left.
//
// It assumes two framebuffers (renderer_open asserts it): a frame shown
// replaces the one on screen at the next vblank. With more, a shown frame
// could wait in the display's queue behind another and appear later than
// the lead says.
//
// There's no allowance for drawing: a frame comes due at the vblank before
// the one it's for and has the whole field to be drawn (the RDP takes about
// 1.4 ms). An allowance would make frames come due just before a vblank,
// and one drawn quicker than allowed for would appear a field early. Only a
// frame drawn in the last couple of milliseconds before a vblank appears a
// field later than said.

static double vblank_period;                // seconds from one vblank to the next

double renderer_lead(void) {
    int lines = (vi_read(VI_V_TOTAL) & 0x3FF) + 1;
    int to_vblank = (VI_V_CURRENT_VBLANK - vi_get_scanline(NULL) + lines) % lines;
    if (to_vblank == 0) {
        to_vblank = lines;          // at the vblank: it's the next one
    }
    return vblank_period * to_vblank / lines;
}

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

void renderer_open(const video_info_t *info) {
    // Two framebuffers, exactly: the lead (above) counts on a shown frame
    // appearing at the next vblank, and the blit's one U/V buffer
    // (renderer_draw) on the next draw waiting for this one to be shown.
    assertf(display_get_num_buffers() == 2,
        "renderer: needs 2 framebuffers, the display has %lu (the lead and the U/V buffer count on 2)",
        display_get_num_buffers());
    bool vi_16bpp = display_get_bitdepth() == 2;

    yuv_init();
    // Pixel for pixel: the 224x224 frame is centered on the 320x240 screen
    // with a black border (48 px left and right, 8 px top and bottom), not
    // scaled up to 240x240. Scaling would filter frames that already lost
    // resolution when they were encoded for the N64. 320x240 has square
    // pixels on a 4:3 screen, so the frame stays square.
    blitter = yuv_blitter_new_fmv(
        info->width, info->height,
        display_get_width(), display_get_height(),
        &(yuv_fmv_parms_t){
            .cs = &info->colorspace,
            .zoom = YUV_ZOOM_NONE,
            .enable_dithering = vi_16bpp, // YUV blitter will dither in 16bpp mode
        }
    );

    vblank_period = 1.0 / vi_get_refresh_rate();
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
}

surface_t *renderer_framebuffer(void) {
    return display_try_get();
}

void renderer_draw(surface_t *fb, const video_frame_t *frame) {
    rdpq_attach(fb, NULL);
    // The blit first has the RSP interleave the frame's U and V planes into
    // libdragon's one U/V buffer (yuv.c, internal_buffer), which the RDP reads
    // while drawing. Reusing it every draw is safe only because there are two
    // framebuffers (renderer_open asserts it): the next draw can't start
    // until this one has been shown, and with rdpq_detach_cb that's after
    // the RDP finished drawing it. Two frames in one draw (a flip) would
    // need a U/V buffer each (DESIGN, the Vine story, open question 4).
    yuv_frame_t yuv = frame->yuv;
    yuv_blitter_run(&blitter, &yuv);
    rdp_lend(frame, ++rdp_draws_queued);
    frame_hash_draw_queued(rdp_draws_queued);
    rdp_queued_at = TICKS_READ();
    rdpq_detach_cb(rdp_draw_finished, fb);
    av_log_drawn(frame->index, fb);
}
