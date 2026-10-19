#ifndef __PLAYER_H
#define __PLAYER_H

#include <stdint.h>

// Play one clip (an .m1v, with its .wav64 next to it) with its audio as the
// clock, until whoever called it says to stop. Expects the display, audio,
// mixer, RDPQ and the video codecs to be up (boot.h). src/core/player.c
// tells the story.
//
// The player asks one question, once for each new frame of the playing
// Vine, before drawing it: what should it do next? The caller answers
// (on_frame). The answer is all the player takes from the caller; what it
// tells the caller is player_event_t (DESIGN, "Programs and checks": one
// callback, one question, one answer).

// What's happening as a new frame of the playing Vine comes due.
enum { PLAYER_PASS_BEGAN = 1 << 0 };

typedef struct {
    int      frame_index;   // the frame about to go up
    uint32_t kinds;         // bits: PLAYER_PASS_BEGAN, ...
} player_event_t;

typedef enum { PLAYER_KEEP_PLAYING, PLAYER_RESTART, PLAYER_STOP } player_next_t;

// Called once for each new frame, before it's drawn: what should the player do next?
typedef player_next_t (*player_on_frame_t)(void *ctx, player_event_t event);

// PLAYER_RESTART: the frame isn't drawn; the Vine starts over from its
// first frame (stopped, rewound, pre-rolled and started again), and the
// frame on screen stays up meanwhile. PLAYER_STOP: the frame isn't drawn,
// and the player closes the clip and returns.
void player_play(const char *clip, player_on_frame_t on_frame, void *ctx);

#endif
