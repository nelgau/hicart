#ifndef __VINES_H
#define __VINES_H

// The Vines: the feed, flipped through with the d-pad, down to the next
// Vine and up to the one before (DESIGN, "The crash cut": one press, one
// flip), until START leaves them (DESIGN, "The front door: the shape").
// The player (core/player.h) is the machinery; this screen is what the
// controller asks of it.
void vines_play(void);

#endif
