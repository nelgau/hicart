#ifndef __PLAYER_H
#define __PLAYER_H

// Play one clip (video_fn plus the .wav64 next to it) `passes` times, or
// without end, with audio as the master clock. Expects the display, audio,
// mixer, RDPQ and the video codecs to be up (boot.h). See src/core/player.c
// for how a frame flows.
void hi_video_play(const char *video_fn, int passes);

// For hi_video_play's passes: play until the console is switched off. What
// the product does; a test plays a number of passes and then prints what the
// logs collected.
#define PLAYER_FOREVER  0

#endif
