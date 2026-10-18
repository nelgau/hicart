#ifndef __PLAYER_H
#define __PLAYER_H

// Play one clip (video_fn plus the .wav64 next to it) PLAYER_LOOPS times,
// with audio as the master clock. Expects the display, audio, mixer, RDPQ and
// the video codecs to be initialized. See src/core/player.c for how a frame flows.
void hi_video_play(const char *video_fn);

#endif
