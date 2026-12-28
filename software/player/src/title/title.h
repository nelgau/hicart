// The title screen, as one screen with an open and a close, so it can move
// into the player as it is: everything it takes, it takes in title_open,
// and gives back in title_close.
#ifndef TITLE_H
#define TITLE_H

#include <stdbool.h>
#include <libdragon.h>

void title_open(void);

// One frame: move the scene on, and draw it into `screen`, a framebuffer
// from the display that's open (16 bits, 320 by 240), with `alpha` of it
// showing (the player's core/fade.h: 1 is all of it, 0 is black; the
// player's title screen fades in and out with it), then show it. It shows
// the frame itself, because it goes on working after: building the next
// scene a little while the RDP draws this frame.
void title_frame(surface_t *screen, float alpha);

// From now on PRESS START stays lit, no longer blinking: the player's
// title screen asks once START is pressed, so it can't blink off and on
// again as it fades out (Nelson). Until the title closes.
void title_press_start_steady(void);

// Change to the next scene now, rather than when this one's time is up.
// For working on the title (the title program calls it on C-right); the
// player doesn't.
void title_skip(void);

void title_close(void);

#endif
