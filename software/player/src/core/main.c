#include <libdragon.h>

#include "core/boot.h"
#include "screens/screen.h"
#include "screens/logo.h"
#include "screens/title.h"
#include "screens/vines.h"
#include "screens/egg.h"

// Home Invader: bring the console up, then the screens in order (DESIGN,
// "The front door: the shape"): the logo once, then the title, and from it
// whatever was chosen (START: the Vines, until B leaves them), and the
// title again. main owns the order; each screen runs until it's done and
// returns, on black.
// The test ROMs have mains of their own, in tests/.

int main(void)
{
    boot();
    boot_display();
    screens_init();
    logo_play();
    for (;;) {
        title_choice_t choice = title_play();
        switch (choice) {
        case TITLE_START:
            vines_play();
            break;
        case TITLE_EGG:
            egg_play();
            break;
        }
    }
}
