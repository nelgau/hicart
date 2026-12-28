#ifndef __BOOT_H
#define __BOOT_H

// Bringing the console up, for every program that plays or tests something
// on it (src/core/main.c and the test ROMs in tests/):
//
//   boot()           the debug output (ares's log, the cart's USB), the ROM's
//                    own filesystem, the SD card (up, and its volume mounted,
//                    as card:/ and for the walker; without it, an assert),
//                    the feed from the card's list (core/media.h), the RDP,
//                    the joypad, audio and the mixer, the video codecs,
//                    newlib's float printing, and a line saying which
//                    console this is (Alex's is PAL)
//   boot_display()   for the test ROMs that play Vines without the screens:
//                    the display the Vines' screen opens, opened once. The
//                    cartridge doesn't call it: each of its screens opens
//                    the display it needs, and closes it (screens/screen.h).
//                    A test prints on the console (console_init), which
//                    sets up a screen itself, so a test closes this first.
//
// The sync test needs neither: it tests arithmetic, so it only opens the
// debug output and the console (tests/sync_test_rom.c).

void boot(void);
void boot_display(void);

#endif
