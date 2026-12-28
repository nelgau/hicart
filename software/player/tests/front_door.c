#include <stdio.h>
#include <stdlib.h>
#include <libdragon.h>

#include "core/boot.h"
#include "screens/screen.h"
#include "screens/logo.h"
#include "screens/title.h"
#include "screens/vines.h"
#include "logging/mem_probe.h"
#include "tests/front_door_input.h"
#include "tests/leftovers.h"
#include "core/newlib_pool.h"

// The front door test (build/hicart-front-door.z64, make
// ares-test-front-door): the cartridge's screens in main's order (VINES,
// "The front door: the shape"), pressed through by a script instead of a
// thumb (tests/front_door_input.c): the logo, then five trips, each the
// title until START and the Vines until B, and the title once more.
//
// What shows that the front door works: every screen returns, and at the
// press it should (the title at START, the Vines at B: each returns having
// taken exactly its press, so none was lost or taken twice); every press of
// the script is made; and the heap is settled every time the title comes
// up from the third time on (VINES, rule 5: enter, leave, enter). Settled:
// across those three trips it moves at most once, by at most a block's
// slack (HEAP_SLACK_MAX). The allocator now and then hands a block a free
// chunk a little bigger than asked for, whole, and the slack counts as
// used: once, at a trip that moves with the code's layout, then steady
// (NOTES, 2026-10-23, "The front door test's 152 bytes" and "The audio
// queue"). Anything that grows with each trip moves it every time, so it
// still shows; what it can't tell from slack is growth seen only once in
// three trips (a long soak would). Not before the third: the first trip
// leaves the mixer's channel buffers, made when each channel first plays,
// and kept (NOTES, 2026-10-20, "the reopen test").
// And every screen gives back everything it made, the first time too: what
// a screen asked of the heap and still holds when it returns is printed,
// with who asked for it (tests/leftovers.h; VINES, rule 5).
// The "front door:" lines are the timings behind them,
// not facts: how long each screen took, and from each press to its
// screen's return (the fade out).
// Prints FRONT DOOR lines, then FRONT DOOR TEST PASSED or FAILED, and DONE.

#define TRIPS   5
#define SETTLED 2   // at_title from here on is compared: the third time the title came up
#define HEAP_SLACK_MAX  256     // bytes: the most a block's slack has been seen to be is 160

int main(void)
{
    boot();
    screen_init();

    // The bytes each screen left behind, all of them.
    int left = 0;

    uint64_t logo_from = get_ticks_ms();
    leftovers_begin();
    logo_play();
    left += leftovers_end("the logo");
    uint64_t logo_ms = get_ticks_ms() - logo_from;

    // The heap each time the title comes up (the last: after the last
    // trip), and how many presses had been made as each screen returned.
    heap_stats_t at_title[TRIPS + 1];
    int presses_at_title_return[TRIPS];
    int presses_at_vines_return[TRIPS];
    uint64_t title_returned_at[TRIPS];
    uint64_t vines_returned_at[TRIPS];
    for (int i = 0; i < TRIPS; i++) {
        sys_get_heap_stats(&at_title[i]);
        leftovers_begin();
        title_choice_t choice = title_play();
        left += leftovers_end("the title");
        assertf(choice == TITLE_START, "front door: the title chose %d", choice);
        title_returned_at[i] = get_ticks_ms();
        presses_at_title_return[i] = front_door_presses_made();

        leftovers_begin();
        vines_play();
        left += leftovers_end("the Vines");
        vines_returned_at[i] = get_ticks_ms();
        presses_at_vines_return[i] = front_door_presses_made();
    }
    sys_get_heap_stats(&at_title[TRIPS]);

    console_init();

    int failures = 0;
    printf("front door: the logo took %llu ms\n", (unsigned long long)logo_ms);
    printf("FRONT DOOR logo: returned\n");
    for (int i = 0; i < TRIPS; i++) {
        int start_press = 2 * i;        // the script: START, then B, each trip
        int b_press = 2 * i + 1;
        bool title_at_start = presses_at_title_return[i] == start_press + 1;
        bool vines_at_b = presses_at_vines_return[i] == b_press + 1;
        if (title_at_start) {
            printf("front door: trip %d: the title returned %llu ms after START\n", i + 1,
                (unsigned long long)(title_returned_at[i] - front_door_pressed_at(start_press)));
        }
        if (vines_at_b) {
            printf("front door: trip %d: the Vines returned %llu ms after B, %llu ms after they began\n",
                i + 1, (unsigned long long)(vines_returned_at[i] - front_door_pressed_at(b_press)),
                (unsigned long long)(vines_returned_at[i] - title_returned_at[i]));
        }
        printf("FRONT DOOR trip %d: the title returned at START: %s\n", i + 1, title_at_start ? "yes" : "NO");
        printf("FRONT DOOR trip %d: the Vines returned at B: %s\n", i + 1, vines_at_b ? "yes" : "NO");
        failures += !title_at_start;
        failures += !vines_at_b;
    }

    int made = front_door_presses_made();
    int in_script = front_door_presses_in_script();
    printf("FRONT DOOR presses made: %d of %d\n", made, in_script);
    failures += made != in_script;

    // The heap each time the title came up: every time, for the numbers;
    // from the third time on (the last: after the last trip), each against
    // the time before, for the fact: settled if it moved at most once, by
    // at most a block's slack.
    for (int i = 0; i <= TRIPS; i++) {
        printf("front door: memory as the title came up, time %d: used %d, free %d, fragmented %d bytes\n",
            i + 1, at_title[i].used, at_title[i].free, at_title[i].fragmented);
    }
    int moves = 0;
    int moved_by = 0;           // bytes used, the last move
    for (int i = SETTLED + 1; i <= TRIPS; i++) {
        if (!mem_probe_heap_same(&at_title[i], &at_title[i - 1])) {
            moves++;
            moved_by = at_title[i].used - at_title[i - 1].used;
            printf("front door: memory moved between the title's coming up %d and %d: %+d bytes used\n",
                i, i + 1, moved_by);
        }
    }
    bool settled = moves == 0 || (moves == 1 && abs(moved_by) <= HEAP_SLACK_MAX);
    printf("FRONT DOOR memory each time the title came up, from the third time on: %s\n",
        settled ? "settled" : "NOT SETTLED");
    failures += !settled;

    // What the screens left behind: the blocks are named above, in the log,
    // as each screen returned.
    printf("front door: the screens left %d bytes behind\n", left);
    printf("front door: newlib's pool: at most %d of %d bytes used\n", newlib_pool_most_used(), newlib_pool_size());
    printf("FRONT DOOR every screen gave back everything it made: %s\n", left == 0 ? "yes" : "NO");
    failures += left != 0;

    printf("FRONT DOOR TEST %s\n", failures ? "FAILED" : "PASSED");
    printf("DONE\n");
}
