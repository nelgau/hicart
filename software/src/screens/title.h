#ifndef __TITLE_H
#define __TITLE_H

// The title: a still image, PRESS START blinking, music under it (DESIGN,
// "The front door: the shape"). The image is Home Invaders (art/title/:
// the living room, invaded, 11-03); the music a placeholder loop still. It runs until a choice is made, and returns
// it; main decides what follows.

typedef enum {
    TITLE_START,        // START: into the Vines
    TITLE_EGG,          // L and R held together, on a card with the egg (screens/egg.h)
} title_choice_t;

// The title's pictures, loaded and kept (screens_init calls it).
void title_init(void);

title_choice_t title_play(void);

#endif
