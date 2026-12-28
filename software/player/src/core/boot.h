#ifndef __BOOT_H
#define __BOOT_H

// Bringing the console up, for every program that plays or tests something
// on it (src/core/main.c and the test ROMs in tests/):
//
//   boot()           the debug output (ares's log, the cart's USB), the ROM's
//                    own filesystem, the SD card (up, and its volume mounted,
//                    as card:/ and for the walker; without it, an assert),
//                    the feed from the card's list (vines/media.h), the RDP,
//                    the joypad, audio and the mixer, the video codecs, and
//                    a line saying which console this is (Alex's is PAL)
//
// No display: each screen opens the display it needs, and closes it
// (screens/screen.h), and so does the Vines' renderer, for the test ROMs
// that play Vines without the screens (until 12-28, boot_display opened
// one for them). The sync test needs no boot: it tests arithmetic, so it
// only opens the debug output and the console (tests/sync_test_rom.c).

void boot(void);

#endif
