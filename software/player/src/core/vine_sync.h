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
//   vine_sync_video_reached    the video advanced to the next frame
//
// It's told raw positions, and the two output latencies separately; all the
// arithmetic that turns them into "the audio heard when a frame appears" is
// here, in vine_sync_frame_due.
//
// The audio and the video both loop, so each is in a pass, kept as one bit
// that flips when a pass begins. The Vine says when the video's begins (a
// frame that begins a pass: frame 0, vine_advance); the audio's begins when
// the mixed position goes back (between two calls the mixer writes far less
// than a loop, so going back is always its wrap). A frame's time in its own
// pass is index / fps. The audio and the video are never more than half a
// loop apart (they're within a few frames of each other), so when their
// bits differ, whichever is earlier in the loop has wrapped and is a pass
// ahead.
//
// Pure arithmetic, no libdragon: tested on its own with made-up timings
// (tests/sync_test.c; `make sync-test-host` on the host, `make sync-test` on
// the console).

typedef struct {
    double fps;         // the video's frames per second
    double loop;        // the audio's loop, in seconds
    double mixed;       // where the mixer has written the audio up to: seconds within its loop
    bool audio_pass;    // flips each time the mixed position wraps
    bool video_pass;    // the current frame's pass; flips each time a frame begins a pass
} vine_sync_t;

// Start: with nothing of the audio mixed yet, and no frame reached yet.
void vine_sync_init(vine_sync_t *s, double fps, double loop);

// The mixer has written the audio up to t: seconds within its loop. Going
// back is its wrap.
void vine_sync_audio_reached(vine_sync_t *s, double t);

// Would frame `index`, the one after the current frame, be due if obtained
// now: has its time come by the moment it appears? begins_pass says whether
// it begins a pass (the Vine knows: vine_advance). audio_latency is how long
// until a sample mixed now is heard (audio_get_output_latency),
// video_latency how long until a frame obtained now appears
// (display_get_output_latency); both read at the same moment as the mixed
// position.
bool vine_sync_frame_due(const vine_sync_t *s, int index, bool begins_pass,
                         double audio_latency, double video_latency);

// The start's lead: the audio's first sample is heard this long before the
// vblank frame 0 appears at, so rounding never puts frame 0 a vblank later
// (DESIGN, "Choosing the start"; Nelson: whatever's most natural).
#define VINE_SYNC_START_LEAD_S  0.001

// When a Vine starts: how long the mixer should wait, from where it writes
// now, before the audio's first sample, so that sample is heard
// VINE_SYNC_START_LEAD_S before a vblank: the one frame 0 appears at, the
// first the sample can reach. So the start's phase is chosen, not whatever
// it was when the Vine became ready. audio_latency and video_latency as for
// vine_sync_frame_due, read at the same moment; vblank, the display's
// period. Never negative, and at most a vblank.
double vine_sync_start_wait(double audio_latency, double video_latency, double vblank);

// The video advanced to the next frame: it's the current frame now.
// begins_pass says whether it begins a pass, as for vine_sync_frame_due.
void vine_sync_video_reached(vine_sync_t *s, bool begins_pass);

#endif
