#ifndef __RENDERER_H
#define __RENDERER_H

#include <libdragon.h>
#include <video.h>

// The renderer: the framebuffers, the blit, and showing (DESIGN, "The Vine:
// the story"). It draws the frames it's given; it never decides which (the
// Vine's clock does). A frame it draws is lent to the RDP, which reads it
// after the CPU has moved on: the renderer holds a reference to it until the
// RDP has finished that frame, so the decoder can't reuse it before
// (renderer.c).

// Set up drawing frames of this size and colorspace on the display, once,
// for every clip (each Vine checks that its clip is these when it opens:
// vine.c). Nothing paces
// showing: a frame is drawn when its time comes, and shown from the next
// vblank on.
void renderer_open(int width, int height, const yuv_colorspace_t *colorspace);

// Wait until the RDP is idle, take every lent frame back, and tear down.
void renderer_close(void);

// What's drawn over a frame, once it's blitted and before it's shown: in
// the framebuffer the renderer has attached (rdpq), anything the caller
// likes (DESIGN, "The screen directs, the player plays": the picture's
// dial). NULL: nothing.
typedef void (*renderer_overlay_t)(void *ctx);

// Draw frame, then the overlay over it (given ctx), in a free framebuffer,
// and show it once the RDP has drawn it; or, if no framebuffer is free yet,
// nothing. Never waits: whether it drew. The framebuffers are the
// renderer's own business.
bool renderer_try_draw(const video_frame_t *frame, renderer_overlay_t overlay, void *ctx);

// Release the frames the RDP has finished drawing: they're free for their
// decoders again. Cheap; the loop calls it all the time.
void renderer_release_drawn(void);

#endif
