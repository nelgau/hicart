#ifndef __SCREEN_H
#define __SCREEN_H

#include <libdragon.h>

// What every screen shares (DESIGN, "The front door: the shape"). The
// cartridge is a sequence of screens, each a function that runs until it's
// done and returns: the logo (screens/logo.h), the title (screens/title.h),
// the Vines (screens/vines.h), and the egg (screens/egg.h), off the title.
// main calls them in order; no screen knows what comes before or after it.

// The font the screens' text is drawn in: libdragon's built-in one, for the
// placeholders.
#define SCREEN_FONT     1

// Text centered across the screen's width.
extern const rdpq_textparms_t screen_centered;

// Register the screens' font, and load their sounds (screens/sound.h) and the
// title's pictures (screens/title.h), kept for good.
// Once, after boot_display.
void screens_init(void);

// A free framebuffer, the mixer fed first, and kept fed while it waits:
// every frame of every screen feeds the mixer, as every turn of the
// player's loop does, so a sound's tail plays out under whichever screen
// is running.
surface_t *screen_framebuffer(void);

#endif
