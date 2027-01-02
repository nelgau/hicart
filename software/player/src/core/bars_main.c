#include <libdragon.h>

#include "core/boot.h"
#include "screens/screen.h"
#include "screens/bars.h"

// The main of the build for measuring the picture (HI_BARS=1,
// Makefile.libdragon): the console brought up as the product brings it up,
// then the color bars (screens/bars.h), for good. The product's own main
// (core/main.c) is untouched, so the product's bytes are too.
int main(void)
{
    boot();
    screen_init();
    bars_play();
}
