#ifndef __BOOT_H
#define __BOOT_H

// Bringing the console up, for every program that plays or tests something
// on it (src/core/main.c and the test ROMs in tests/). Two stages, because a
// test prints on the console (console_init), which sets up the screen
// itself, while the player draws on a screen of its own:
//
//   boot()           the debug output (ares's log, the cart's USB), the ROM's
//                    own filesystem, the SD card (up, and its volume mounted,
//                    as card:/ and for the walker; without it, an assert),
//                    the feed from the card's list (core/media.h), the RDP, YUV
//                    conversion, the joypad, audio and the mixer, and the
//                    video codecs
//   boot_display()   the screen the player draws on, and a line saying which
//                    console this is (Alex's is PAL)
//
// The sync test needs neither: it tests arithmetic, so it only opens the
// debug output and the console (tests/sync_test_rom.c).

void boot(void);
void boot_display(void);

#endif
