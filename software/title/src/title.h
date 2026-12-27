// The title screen, as one screen with an open and a close, so it can move
// into the player as it is: everything it takes, it takes in title_open,
// and gives back in title_close.
#ifndef TITLE_H
#define TITLE_H

#include <stdbool.h>

void title_open(void);

// One frame: move the scene on, and draw it to the next display buffer.
void title_frame(void);

void title_close(void);

#endif
