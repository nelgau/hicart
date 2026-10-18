#ifndef __RENDERER_H
#define __RENDERER_H

#include <libdragon.h>
#include <video.h>

// The renderer: the framebuffers, the blit, and showing (DESIGN, "The Vine:
// the story"). It draws the frames it's given; it never decides which (the
// Vine's clock does), but it says when a frame drawn now would appear
// (renderer_lead). A frame it draws is lent to the RDP, which reads it
// after the CPU has moved on: the renderer holds a reference to it until the
// RDP has finished that frame, so the decoder can't reuse it before
// (renderer.c).

// Set up drawing frames like info's (size, colorspace) on the display.
// Nothing paces showing: a frame is drawn when its time comes, and shown
// from the next vblank on.
void renderer_open(const video_info_t *info);

// Wait until the RDP is idle, take every lent frame back, and tear down.
void renderer_close(void);

// A free framebuffer, or NULL if none is free yet. Never waits.
surface_t *renderer_framebuffer(void);

// Draw frame into fb and show it once the RDP has drawn it.
void renderer_draw(surface_t *fb, const video_frame_t *frame);

// Release the frames the RDP has finished drawing: they're free for their
// decoders again. Cheap; the loop calls it all the time.
void renderer_release_drawn(void);

// Seconds from now until a frame drawn now appears: it's shown once the
// RDP has drawn it (renderer_draw), and scanned out from the vblank after
// that. So: the time to the next vblank, read from where the display is in
// its field. Assumes two framebuffers (renderer_open asserts it). A frame
// drawn in the last couple of milliseconds before a vblank misses it: see
// renderer.c.
double renderer_lead(void);

#endif
