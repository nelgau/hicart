#ifndef __FRONT_DOOR_INPUT_H
#define __FRONT_DOOR_INPUT_H

#include <stdint.h>

// The front door test's presses (tests/front_door_input.c), for its lines:
// how many of the script's presses have been made, and when each was
// (get_ticks_ms).
int front_door_presses_made(void);
int front_door_presses_in_script(void);
uint64_t front_door_pressed_at(int i);

#endif
