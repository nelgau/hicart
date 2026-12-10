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

// The buttons held down now, as of the last input_pressed (which polls):
// for what's done by holding, like L and R together on the title.
joypad_buttons_t input_held(void);

// The stick held up (+1), down (-1) or neither (0), past half its range,
// as of the last input_pressed.
int input_stick_y(void);

#endif
