// The title screen, as one screen with an open and a close, so it can move
// into the player as it is: everything it takes, it takes in title_open,
// and gives back in title_close.
#ifndef TITLE_H
#define TITLE_H

#include <stdbool.h>
#include <libdragon.h>

void title_open(void);

// Where the title starts this power-on, round its order: `seed` mod the
// number of scenes, at the next title_open (the player's title screen gives
// it the launch's seed, core/seed.h). Without it, the order's start. After,
// each visit goes on round the order from there.
void title_start_from(uint32_t seed);

// Drawn over each frame the title draws, its lettering included, before it's
// shown, in the framebuffer it's drawn in (rdpq attached): the caller's
// fades, anything; the title doesn't know what. As the player's overlay
// (vines/player.h), for the same reason: both show their own frames.
typedef void (*title_overlay_t)(void *ctx);

// One frame: move the scene on, and draw it into `screen`, a framebuffer
// from the display that's open (16 bits, 320 by 240), with `overlay` over
// it (NULL: nothing), then show it. It shows the frame itself, because it
// goes on working after: building the next scene a little while the RDP
// draws this frame.
void title_frame(surface_t *screen, title_overlay_t overlay, void *ctx);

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
