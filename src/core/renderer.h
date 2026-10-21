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

// A free framebuffer, or NULL if none is free yet. Never waits.
surface_t *renderer_framebuffer(void);

// Draw frame into fb and show it once the RDP has drawn it.
void renderer_draw(surface_t *fb, const video_frame_t *frame);

// Release the frames the RDP has finished drawing: they're free for their
// decoders again. Cheap; the loop calls it all the time.
void renderer_release_drawn(void);

// How many vblanks have gone by since renderer_open: the display's beat,
// for whatever happens once a vblank (the player's question: player.c).
uint32_t renderer_vblanks(void);

#endif
