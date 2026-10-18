#ifndef __VINE_SYNC_H
#define __VINE_SYNC_H

#include <stdbool.h>

// The Vine's sync: which frame should be on screen, by the audio's clock
// (DESIGN, "The Vine: the story"). Its one rule: at each moment a new frame
// could go on screen, show the newest frame whose time has come, its time
// measured at the moment it will appear.
//
// Holding (nothing newer has come due: the frame on screen stays) and
// skipping (several came due at once: only the newest is shown, the older
// ones are let go) are what the rule does, not states. Any frame rate on any
// refresh comes out of it: 30 fps on 60 Hz gives 2,2,2..., 24 on 60 gives
// 3,2,3,2, 30 on 50 gives 2,2,1, 25 on 50 gives 2.
//
// The Vine tells it two things as they happen, and asks it one:
//
//   vine_sync_audio_reached    the audio advanced to t
//   vine_sync_frame_due        would frame `index` be due, drawn now?
//   vine_sync_video_reached    the video advanced to frame `index`
//
// The audio and the video both loop, so each is in a pass, kept as one bit
// that flips when it wraps: when its position goes back (the audio's by
// more than half a loop, the video's index by any amount). A frame's time
// in its own pass is index / fps. The audio and the video are never more
// than half a loop apart (they're within a few frames of each other), so
// when their bits differ, whichever is earlier in the loop has wrapped and
// is a pass ahead.
//
// Pure arithmetic, no libdragon: tested on its own with made-up timings
// (src/sync_test.c; `make sync-test-host` on the host, `make sync-test` on
// the console).

typedef struct {
    double fps;         // the video's frames per second
    double loop;        // the audio's loop, in seconds
    double heard;       // where the audio has reached: seconds within its loop
    bool audio_pass;    // flips each time the audio wraps
    int index;          // the current frame's index; -1 before frame 0
    bool video_pass;    // flips each time the video wraps
} vine_sync_t;

// Start: before frame 0, in pass 0, with the audio at its start.
void vine_sync_init(vine_sync_t *s, double fps, double loop);

// The audio advanced to t: seconds within its loop of the sample coming out
// now (negative before its first sample comes out). Going back by more than
// half a loop is its wrap.
void vine_sync_audio_reached(vine_sync_t *s, double t);

// Would frame `index`, the one after the current frame, be due if drawn
// now: has its time come by the moment it appears, lead seconds from now?
bool vine_sync_frame_due(const vine_sync_t *s, int index, double lead);

// The video advanced to frame `index`: it's the current frame now. Its
// index going down is the video's wrap.
void vine_sync_video_reached(vine_sync_t *s, int index);

#endif
