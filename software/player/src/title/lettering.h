#ifndef LETTERING_H
#define LETTERING_H

#include <stdint.h>

// The title screen's lettering (scripts/title/lettering.py draws it, png2c.py
// makes it C): a picture in 16 bits a texel (RGBA16; its one bit of alpha
// says where it's drawn), and where on the screen it sits.
typedef struct {
    int x, y;                   // its top left, on the 320x240 screen
    int width, height;          // width a multiple of 4
    const uint16_t *texels;
} lettering_t;

extern const lettering_t lettering_title;           // FERKOVIAN BRAINWORMS
extern const lettering_t lettering_press_start;

#endif
