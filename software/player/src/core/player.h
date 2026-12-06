#ifndef __PLAYER_H
#define __PLAYER_H

#include <stdint.h>

// Play a feed: count clips (each an .m1v, with its .wav64 next to it; three
// or more), in order, from the one at start, with the playing Vine's audio
// as the clock, until whoever called it says to stop. Its neighbors in the
// feed get themselves ready meanwhile. The feed wraps around: after its
// last Vine comes its first, and before its first, its last. Expects the display, audio, mixer, RDPQ and
// the video codecs to be up (boot.h). src/core/player.c tells the story.
//
// The player asks one question, what should it do next, once every turn of
// its loop, at the turn's end, telling whether a new frame of the current
// Vine went up in it (drawn, the overlay over it). The caller answers
// (callback); the answer takes effect from the next turn. The answer is all
// the player takes from the caller; what it tells the caller is
// player_event_t (DESIGN, "Programs and checks": one callback, one
// question, one answer). A turn is short, so a caller that reads the
// controller whenever it's asked sees each press once (joypad_poll reports
// a press at the first poll after it, however often it's called: DESIGN,
// "The crash cut").

// What's happening when the player asks.
enum {
    PLAYER_NEW_FRAME  = 1 << 0,     // a new frame of the current Vine went up this turn
    PLAYER_PASS_BEGAN = 1 << 1,     // ... and it begins a pass
};

typedef struct {
    uint32_t kinds;         // bits: PLAYER_NEW_FRAME, PLAYER_PASS_BEGAN
    int      frame_index;   // with PLAYER_NEW_FRAME, the frame about to go up; -1 otherwise
    int      position;      // where the playing Vine is in the feed
} player_event_t;

typedef enum {
    PLAYER_KEEP_PLAYING,
    PLAYER_RESTART,
    PLAYER_STOP,
    PLAYER_FLIP_NEXT,           // to the Vine after the playing one in the feed
    PLAYER_FLIP_PREVIOUS,       // to the Vine before it
} player_next_t;

// Asked once a turn: what should the player do next?
typedef player_next_t (*player_callback_t)(void *ctx, player_event_t event);

// Drawn over each frame the player draws, once it's blitted and before it's
// shown, in the framebuffer it's drawn in (rdpq attached): the caller's
// fades, hints, anything (renderer.h).
typedef void (*player_overlay_t)(void *ctx);

// PLAYER_RESTART: the current Vine starts over from its first frame
// (stopped, rewound, pre-rolled and started again), the frame on screen
// staying up meanwhile. A Vine not playing yet is at its start already:
// nothing changes. PLAYER_STOP: the player closes the clips and returns.
// PLAYER_FLIP_NEXT and PLAYER_FLIP_PREVIOUS: the Vine after or before the
// current one in the feed plays instead, from its start, once it's ready
// (usually at once: it got ready meanwhile), the frame on screen staying
// up until the new Vine's first goes up. Each answer comes after the
// turn's frame is drawn: the frame that went up with the answer stays.
//

// What the player plays, and who it asks (DESIGN, "The screen directs, the
// player plays"). Given with designated initializers: what's left out is 0.
typedef struct {
    const char *const *clips;       // the feed, in order: each an .m1v, its .wav64 beside it
    int count;                      // how many: three or more
    int start;                      // where in the feed to start
    player_callback_t callback;     // asked once a turn: what next?
    player_overlay_t overlay;       // drawn over each frame; NULL: nothing
    void *ctx;                      // given to callback and overlay
} player_parms_t;

void player_play(const player_parms_t *parms);

// The player offers dials, and its caller turns them (DESIGN, "The screen
// directs, the player plays"): what's drawn over the Vines is the overlay;
// how loud they are, this. Fade the Vines' sound out to silence over
// duration_ms, smoothly (the mixer's own ramp: the callback is asked once a
// turn, too seldom to step a volume without it being heard). Called from
// inside the callback. The Vines play on, silent, until the callback says
// to stop; a Vine whose sound starts afterwards starts silent. The next
// player_play starts at full volume.
void player_fade_sound_out(int duration_ms);

#endif
