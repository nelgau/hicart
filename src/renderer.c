#include <libdragon.h>
#include <yuv.h>
#include <display.h>
#include <rdpq.h>
#include <rdpq_attach.h>

#include "renderer.h"
#include "av_log.h"
#include "picture_hash.h"

// See renderer.h.

static yuv_blitter_t blitter;

// --------------------------------------------------------------------------
// When a picture appears
//
// With nothing pacing the display, display_show (from the RDP's callback)
// hands the display a framebuffer, and display.c's vblank handler makes it
// the one scanned out from that vblank's field on. So a picture drawn now
// appears at the first vblank after the RDP finishes it. Where that vblank
// is comes from the display itself: the VI counts the half-lines of each
// field (VI_V_CURRENT, read by vi_get_scanline) from 0 to its total
// (VI_V_TOTAL), and its vblank interrupt fires at line VI_V_CURRENT_VBLANK.
// The lines left to it, as a share of the field, are the time left to it.
//
// The lead is the time to the next vblank, with no allowance for drawing:
// a picture comes due at the vblank before the one it's for, and the loop
// draws it at once, so it has the whole field to be drawn (the RDP takes
// 1.4 ms on average, 2.7 at the most: renderer_close's summary). An
// allowance would move the moment pictures come due to just before a
// vblank, and one drawn quicker than allowed for would make that vblank
// and appear a field early (NOTES, 2026-10-17 night, step 4). Only a
// picture drawn in the last couple of milliseconds before a vblank, when
// the loop was busy, appears a field later than said.

static double field_period;                 // seconds per field (vi_get_refresh_rate)

double renderer_lead(void) {
    int lines = (vi_read(VI_V_TOTAL) & 0x3FF) + 1;
    int to_vblank = (VI_V_CURRENT_VBLANK - vi_get_scanline(NULL) + lines) % lines;
    if (to_vblank == 0) {
        to_vblank = lines;          // at the vblank: it's the next one
    }
    return field_period * to_vblank / lines;
}

// --------------------------------------------------------------------------
// Pictures lent to the RDP
//
// Drawing a frame queues commands that the RDP runs later: it reads the
// picture's Y plane whenever it gets to them, after the CPU has moved on. So
// a drawn picture stays referenced (video_frame_ref) from when its blit is
// queued until the RDP has finished that frame; the decoder reuses it only
// once nobody references it. The RDP says it has finished with the callback
// of the full sync that ends the frame (rdpq_detach_cb, rdpq.c's RDP
// interrupt). That runs under interrupt, so it only shows the frame and
// counts it as drawn; the main loop drops the references
// (renderer_take_back), never the interrupt.

#define RDP_LENT_MAX    4       // frames in flight: one per framebuffer is plenty

static struct {
    video_frame_t picture;
    uint32_t frame_no;          // the frame it was drawn in
} rdp_lent[RDP_LENT_MAX];
static int rdp_num_lent;
static uint32_t rdp_frames_sent;            // frames queued for the RDP
static volatile uint32_t rdp_frames_drawn;  // ...and finished (under interrupt)
static uint32_t rdp_lent_total, rdp_back_total;
static uint32_t rdp_queued_at;              // TICKS_READ when the last frame was queued
static volatile uint32_t rdp_ticks_max;     // the RDP's time for a frame, queued to callback
static volatile uint64_t rdp_ticks_total;

// The full sync's callback, under interrupt: what rdpq_detach_show does,
// plus counting the frame and timing it.
static void rdp_frame_drawn(void *disp) {
    display_show((surface_t *)disp);
    uint32_t dt = TICKS_READ() - rdp_queued_at;
    if (dt > rdp_ticks_max) rdp_ticks_max = dt;
    rdp_ticks_total += dt;
    rdp_frames_drawn++;
}

// The picture is read by the RDP in frame frame_no.
static void rdp_lend(const video_frame_t *picture, uint32_t frame_no) {
    assertf(rdp_num_lent < RDP_LENT_MAX, "renderer: more than %d pictures lent to the RDP", RDP_LENT_MAX);
    video_frame_ref(picture);
    rdp_lent[rdp_num_lent++] = (typeof(rdp_lent[0])){ *picture, frame_no };
    rdp_lent_total++;
}

void renderer_take_back(void) {
    uint32_t drawn = rdp_frames_drawn;
    int kept = 0;
    for (int i = 0; i < rdp_num_lent; i++) {
        if ((int32_t)(drawn - rdp_lent[i].frame_no) >= 0) {
            video_frame_unref(&rdp_lent[i].picture);
            rdp_back_total++;
        } else {
            rdp_lent[kept++] = rdp_lent[i];
        }
    }
    rdp_num_lent = kept;
    picture_hash_frames_drawn(drawn);
}

// --------------------------------------------------------------------------
// Drawing

void renderer_open(const video_info_t *info) {
    bool vi_16bpp = display_get_bitdepth() == 2;

    yuv_init();
    // Pixel for pixel: the 224x224 picture is centered on the 320x240 screen
    // with a black border (48 px left and right, 8 px top and bottom), not
    // scaled up to 240x240. Scaling would filter pictures that already lost
    // resolution when they were encoded for the N64. 320x240 has square
    // pixels on a 4:3 screen, so the picture stays square.
    blitter = yuv_blitter_new_fmv(
        info->width, info->height,
        display_get_width(), display_get_height(),
        &(yuv_fmv_parms_t){
            .cs = &info->colorspace,
            .zoom = YUV_ZOOM_NONE,
            .enable_dithering = vi_16bpp, // YUV blitter will dither in 16bpp mode
        }
    );

    field_period = 1.0 / vi_get_refresh_rate();
}

void renderer_close(void) {
    rspq_wait();
    renderer_take_back();   // the RDP is idle: every lent picture comes back
    assertf(rdp_num_lent == 0, "renderer: %d pictures still lent to the RDP", rdp_num_lent);
    debugf("rdp: %lu pictures lent, %lu taken back; a frame took the RDP %.2f ms on average, %.2f at the most\n",
        rdp_lent_total, rdp_back_total,
        rdp_frames_drawn ? TICKS_TO_US(rdp_ticks_total / rdp_frames_drawn) / 1000.0 : 0.0,
        TICKS_TO_US(rdp_ticks_max) / 1000.0);

    yuv_blitter_free(&blitter);
    yuv_close();
}

surface_t *renderer_framebuffer(void) {
    return display_try_get();
}

void renderer_draw(surface_t *fb, const video_frame_t *picture) {
    rdpq_attach(fb, NULL);
    // The blit first has the RSP interleave the picture's U and V planes into
    // libdragon's one U/V buffer (yuv.c, internal_buffer), which the RDP reads
    // while drawing. Reusing it every frame is safe only because there are two
    // framebuffers: the next frame can't start until this one has been shown,
    // and with rdpq_detach_cb that's after the RDP finished drawing it. Two
    // pictures in one frame (a flip) would need a U/V buffer each (DESIGN,
    // the Vine story, open question 4).
    yuv_frame_t yuv = picture->yuv;
    yuv_blitter_run(&blitter, &yuv);
    rdp_lend(picture, ++rdp_frames_sent);
    picture_hash_frame_queued(rdp_frames_sent);
    rdp_queued_at = TICKS_READ();
    rdpq_detach_cb(rdp_frame_drawn, fb);
    av_log_drawn(picture->index, fb);
}
