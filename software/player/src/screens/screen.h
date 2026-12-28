#ifndef __SCREEN_H
#define __SCREEN_H

#include <libdragon.h>

// What every screen shares (VINES, "The front door: the shape"). The
// cartridge is a sequence of screens, each a function that runs until it's
// done and returns: the logo (screens/logo.h), the title (screens/title.h),
// the Vines (screens/vines.h), and the egg (screens/egg.h), off the title.
// main calls them in order; no screen knows what comes before or after it.

// The font the screens' text is drawn in: libdragon's built-in one, for the
// placeholders.
#define SCREEN_FONT     1

// Text centered across the screen's width.
extern const rdpq_textparms_t screen_centered;

// Register the screens' font, and load their sounds (screens/sound.h), kept
// for good. Once, after boot.
void screens_init(void);

// Each screen owns its display (TITLE.md, "Step 6: into the player"): it
// opens the display it needs as it starts, and closes it as it ends, on
// black. So no screen depends on another having left the display as it
// needs it, and the framebuffers are only there while a screen is.
//
// screen_open: the display the logo, the Vines and the egg draw on: 320 by
// 240, 32 bits, two framebuffers (the Vines' renderer asserts the bits and
// the two, renderer_open). The title opens its own, at 16 bits
// (screens/title.c); screen_close closes either.
void screen_open(void);

// Close the display, once the last frame is drawn: the RDP done with it,
// so nothing is drawn into a framebuffer, or reads a picture, after it's
// freed.
void screen_close(void);

// A free framebuffer, the mixer fed first, and kept fed while it waits:
// every frame of every screen feeds the mixer, as every turn of the
// player's loop does, so a sound's tail plays out under whichever screen
// is running.
surface_t *screen_framebuffer(void);

#endif
