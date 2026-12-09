#include <stdint.h>
#include <unistd.h>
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

// The heap each time the title comes up, and from which screen (NOTES, "the
// heap across the egg"): what's in use, what's free but stranded between
// blocks (fragmented), and how far the heap reaches into RAM (its top). A
// top past 4 MB, less the stack, is more than a console without the
// Expansion Pak has: libdragon's "Allocations beyond 4 MiB" warning.
static void heap_line(const char *from)
{
    heap_stats_t s;
    sys_get_heap_stats(&s);
    uintptr_t top = (uintptr_t)sbrk(0) - (uintptr_t)KSEG0_START_ADDR;
    debugf("heap at the title, from %s: used %d KB, fragmented %d KB, top %d KB\n",
           from, s.used / 1024, s.fragmented / 1024, (int)(top / 1024));
}

int main(void)
{
    boot();
    boot_display();
    screens_init();
    logo_play();
    const char *from = "the logo";
    for (;;) {
        heap_line(from);
        title_choice_t choice = title_play();
        switch (choice) {
        case TITLE_START:
            vines_play();
            from = "the Vines";
            break;
        case TITLE_EGG:
            egg_play();
            from = "the egg";
            break;
        }
    }
}
