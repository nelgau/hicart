// The title screen, as one screen with an open and a close, so it can move
// into the player as it is: everything it takes, it takes in title_open,
// and gives back in title_close.
#ifndef TITLE_H
#define TITLE_H

#include <stdbool.h>
#include <libdragon.h>

void title_open(void);

// One frame: move the scene on, and draw it into `screen`, a framebuffer
// from the display that's open (16 bits, 320 by 240), then show it.
void title_frame(surface_t *screen);

// Change to the next scene now, rather than when this one's time is up.
// For working on the title (the title program calls it on C-right); the
// player doesn't.
void title_skip(void);

void title_close(void);

#endif
