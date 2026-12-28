#ifndef __TITLE_H
#define __TITLE_H

// The title: the 3D title (TITLE.md; its scenes, their changes, the
// lettering and PRESS START drawn by software/title/src/title.c), with the
// music under it, faded in and out through black. It runs until a choice
// is made, and returns it; main decides what follows.

typedef enum {
    TITLE_START,        // START or A: into the Vines
    TITLE_EGG,          // L and R held together, on a card with the egg (screens/egg.h)
} title_choice_t;

title_choice_t title_play(void);

#endif
