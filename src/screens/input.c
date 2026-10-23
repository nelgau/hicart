#include <libdragon.h>

#include "screens/input.h"

// See input.h: the controller in port 1. A press is reported once, at the
// first poll after it (joypad_poll), however often it's polled.
joypad_buttons_t input_pressed(void) {
    joypad_poll();
    return joypad_get_buttons_pressed(JOYPAD_PORT_1);
}
