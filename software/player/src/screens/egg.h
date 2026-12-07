#ifndef __EGG_H
#define __EGG_H

#include <stdbool.h>

// The easter egg (DESIGN, "The easter egg"): the 404 page Nelson made for
// Alex's site in 2018, on the cart. The song plays; once it passes 4 s,
// three of the four GIFs ease out from the middle and orbit it on a wide
// oval, and the one in the middle bumps to the song's beat. Reached by
// holding L and R on the title; B leaves it, back to the title.
//
// It lives on the card, in card:/egg/ (the dev and full cards: DESIGN, "The
// feed: a list on the card"), made by cards/scripts/egg-media.py: frame-00.sprite
// to frame-49.sprite, and song.wav64, streamed from the card as it plays.
// The test card has no egg, and then it isn't reached.

// Whether this card has the egg: the card is asked the first time, and the
// answer kept.
bool egg_here(void);

// The egg: from black, until B, back to black (a screen returns on black).
void egg_play(void);

#endif
