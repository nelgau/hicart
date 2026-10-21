#ifndef __PLAYER_H
#define __PLAYER_H

#include <stdint.h>

// Play one clip (an .m1v, with its .wav64 next to it) with its audio as the
// clock, until whoever called it says to stop. Expects the display, audio,
// mixer, RDPQ and the video codecs to be up (boot.h). src/core/player.c
// tells the story.
//
// The player asks one question, what should it do next, once every turn of
// its loop, telling whether a new frame of the playing Vine is about to go
// up (before it's drawn). The caller answers (what_next). The answer is all
// the player takes from the caller; what it tells the caller is
// player_event_t (DESIGN, "Programs and checks": one callback, one
// question, one answer). A turn is short, so a caller that reads the
// controller whenever it's asked sees each press once (joypad_poll reports
// a press at the first poll after it, however often it's called: DESIGN,
// "The crash cut").

// What's happening when the player asks.
enum {
    PLAYER_NEW_FRAME  = 1 << 0,     // a new frame of the playing Vine is about to go up
    PLAYER_PASS_BEGAN = 1 << 1,     // ... and it begins a pass
};

typedef struct {
    uint32_t kinds;         // bits: PLAYER_NEW_FRAME, PLAYER_PASS_BEGAN
    int      frame_index;   // with PLAYER_NEW_FRAME, the frame about to go up; -1 otherwise
} player_event_t;

typedef enum { PLAYER_KEEP_PLAYING, PLAYER_RESTART, PLAYER_STOP } player_next_t;

// Asked once a turn: what should the player do next?
typedef player_next_t (*player_what_next_t)(void *ctx, player_event_t event);

// PLAYER_RESTART: the playing Vine starts over from its first frame
// (stopped, rewound, pre-rolled and started again); a new frame isn't
// drawn, and the frame on screen stays up meanwhile. A Vine not playing yet
// is at its start already: nothing changes. PLAYER_STOP: a new frame isn't
// drawn, and the player closes the clip and returns.
void player_play(const char *clip, player_what_next_t what_next, void *ctx);

#endif
