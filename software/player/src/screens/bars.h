#ifndef __BARS_H
#define __BARS_H

// The color bars: a screen for measuring the picture (NOTES, "PAL's pale
// color is the console and the adapter, not us"), not for Alex. Built in
// with HI_BARS=1 (Makefile.libdragon), the player goes to it right after
// boot and never leaves it; without it, nothing calls it.
//
// 75% bars, full height, so every line of the composite video is the same
// and any line a scope triggers on will do: white, yellow, cyan, green,
// magenta, red, blue, black. A switches them to pastels (each bar's
// brightness, a quarter of its color) and back. When it opens it logs the
// VI's registers, read from the hardware, to set beside a commercial
// game's. Whatever else we want for looking at color goes here too.
void bars_play(void);

#endif
