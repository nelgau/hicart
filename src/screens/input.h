#ifndef __INPUT_H
#define __INPUT_H

#include <libdragon.h>

// What the player of the cartridge presses (DESIGN, "The front door", step
// 4): the buttons pressed since the screens last asked, each press reported
// once. The screens ask here, never the joypad directly, so a test ROM can
// press for them: the product links screens/input.c (the controller in
// port 1), the front door test a script of its own
// (tests/front_door_input.c), the way a ROM picks its SD card at link time.
joypad_buttons_t input_pressed(void);

#endif
