#include <libdragon.h>

#include "screens/input.h"
#include "tests/front_door_input.h"

// The front door test's input (screens/input.h), in place of the
// controller: a script of presses, each a wait after the one before. The
// first wait counts from when the screens first ask (the title has come
// up). The waits are generous, so every fade is long over before the next
// press: START waits out the title's fade in; B waits out the title's fade
// out, the first Vine's pre-roll and its fade in, and lets it play.

typedef enum {
    PRESS_START,
    PRESS_B,
} press_t;

static const struct {
    press_t button;
    int after_ms;           // after the press before
} script[] = {
    { PRESS_START, 1500 }, { PRESS_B, 3000 },       // trip 1
    { PRESS_START, 1500 }, { PRESS_B, 3000 },
    { PRESS_START, 1500 }, { PRESS_B, 3000 },
    { PRESS_START, 1500 }, { PRESS_B, 3000 },
    { PRESS_START, 1500 }, { PRESS_B, 3000 },       // trip 5
};
#define SCRIPT_PRESSES  ((int)(sizeof(script) / sizeof(script[0])))

static bool asked_yet;
static uint64_t waiting_since;      // the press before, or the first ask
static int made;
static uint64_t pressed_at[SCRIPT_PRESSES];

joypad_buttons_t input_pressed(void) {
    joypad_buttons_t pressed = {0};
    uint64_t now = get_ticks_ms();
    if (!asked_yet) {
        waiting_since = now;
        asked_yet = true;
    }
    if (made == SCRIPT_PRESSES) {
        return pressed;
    }
    if (now - waiting_since < (uint64_t)script[made].after_ms) {
        return pressed;
    }
    switch (script[made].button) {
    case PRESS_START:
        pressed.start = 1;
        break;
    case PRESS_B:
        pressed.b = 1;
        break;
    }
    pressed_at[made] = now;
    waiting_since = now;
    made++;
    return pressed;
}

int front_door_presses_made(void) {
    return made;
}

int front_door_presses_in_script(void) {
    return SCRIPT_PRESSES;
}

uint64_t front_door_pressed_at(int i) {
    return pressed_at[i];
}

// The script only presses; nothing is ever held.
joypad_buttons_t input_held(void) {
    return (joypad_buttons_t){0};
}

// Nor is the stick ever pushed.
int input_stick_y(void) {
    return 0;
}
