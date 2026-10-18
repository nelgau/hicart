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

// The full sync's callback, under interrupt: what rdpq_detach_show does,
// plus counting the frame.
static void rdp_frame_drawn(void *disp) {
    display_show((surface_t *)disp);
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

    // Engage the fps limiter to ensure proper video pacing.
    display_set_fps_limit(info->framerate);
}

void renderer_close(void) {
    rspq_wait();
    renderer_take_back();   // the RDP is idle: every lent picture comes back
    assertf(rdp_num_lent == 0, "renderer: %d pictures still lent to the RDP", rdp_num_lent);
    debugf("rdp: %lu pictures lent, %lu taken back\n", rdp_lent_total, rdp_back_total);

    yuv_blitter_free(&blitter);
    yuv_close();
    display_set_fps_limit(0);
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
    rdpq_detach_cb(rdp_frame_drawn, fb);
    av_log_drawn(picture->index, fb);
}
