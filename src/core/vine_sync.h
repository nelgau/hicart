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
//   vine_sync_audio_reached    the mixer has written the audio up to t
//   vine_sync_frame_due        would frame `index` be due, obtained now?
//   vine_sync_video_reached    the video advanced to frame `index`
//
// It's told raw positions, and the two output latencies separately; all the
// arithmetic that turns them into "the audio heard when a frame appears" is
// here, in vine_sync_frame_due.
//
// The audio and the video both loop, so each is in a pass, kept as one bit
// that flips when it wraps: when its position goes back (the mixed
// position by any amount: between two calls the mixer writes far less than
// a loop; the video's index by any amount). A frame's time in its own pass
// is index / fps. The audio and the video are never more than half a loop
// apart (they're within a few frames of each other), so when their bits
// differ, whichever is earlier in the loop has wrapped and is a pass ahead.
//
// Pure arithmetic, no libdragon: tested on its own with made-up timings
// (tests/sync_test.c; `make sync-test-host` on the host, `make sync-test` on
// the console).

typedef struct {
    double fps;         // the video's frames per second
    double loop;        // the audio's loop, in seconds
    double mixed;       // where the mixer has written the audio up to: seconds within its loop
    bool audio_pass;    // flips each time the mixed position wraps
    int index;          // the current frame's index; -1 before frame 0
    bool video_pass;    // flips each time the video wraps
} vine_sync_t;

// Start: before frame 0, in pass 0, with nothing of the audio mixed yet.
void vine_sync_init(vine_sync_t *s, double fps, double loop);

// The mixer has written the audio up to t: seconds within its loop. Going
// back is its wrap.
void vine_sync_audio_reached(vine_sync_t *s, double t);

// Would frame `index`, the one after the current frame, be due if obtained
// now: has its time come by the moment it appears? audio_latency is how long
// until a sample mixed now is heard (audio_get_output_latency),
// video_latency how long until a frame obtained now appears
// (display_get_output_latency); both read at the same moment as the mixed
// position.
bool vine_sync_frame_due(const vine_sync_t *s, int index,
                         double audio_latency, double video_latency);

// The video advanced to frame `index`: it's the current frame now. Its
// index going down is the video's wrap; returns true if it was.
bool vine_sync_video_reached(vine_sync_t *s, int index);

#endif
