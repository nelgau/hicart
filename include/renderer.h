#ifndef __RENDERER_H
#define __RENDERER_H

#include <libdragon.h>
#include <video.h>

#include "vine.h"

// The renderer: the framebuffers, the blit, and showing (DESIGN, "The Vine:
// the story"). It draws the pictures it's given; it never thinks about
// time. A picture it draws is lent to the RDP, which reads it after the CPU
// has moved on: the renderer holds a reference to it until the RDP has
// finished that frame, so the decoder can't reuse it before (renderer.c).

// Set up drawing pictures like info's (size, colorspace) on the display,
// and pace showing to info's frame rate (libdragon's fps limiter).
void renderer_open(const video_info_t *info);

// Wait until the RDP is idle, take every lent picture back, and tear down.
void renderer_close(void);

// A free framebuffer, or NULL if none is free yet. Never waits.
surface_t *renderer_framebuffer(void);

// Draw picture into fb and show it once the RDP has drawn it.
void renderer_draw(surface_t *fb, const vine_picture_t *picture);

// Give back the pictures whose frames the RDP has finished: they're free
// for their decoders again. Cheap; the loop calls it all the time.
void renderer_take_back(void);

#endif
