#ifndef __PLAYER_H
#define __PLAYER_H

// Play one clip (an .m1v, with its .wav64 next to it) `passes` times, or
// forever, with its audio as the clock. Expects the display, audio, mixer,
// RDPQ and the video codecs to be up (boot.h). src/core/player.c tells the
// story.
void player_play(const char *clip, int passes);

// For player_play's passes: play until the console is switched off. What
// the product does; a test plays a number of passes and then prints what the
// logs collected.
#define PLAYER_FOREVER  0

#endif
