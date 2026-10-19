#include "core/vine_sync.h"

// See vine_sync.h.

// The offset dial (DESIGN, the clock): added to the audio's time when
// judging frames, in seconds. Positive shows frames earlier (for a display
// that delays them: a TV), negative later. 0 until the clapperboard clip,
// end to end on the console, says otherwise (DESIGN item 6).
#define VINE_SYNC_DIAL_S        0.0

void vine_sync_init(vine_sync_t *s, double fps, double loop) {
    *s = (vine_sync_t){
        .fps = fps, .loop = loop,
        .mixed = 0, .audio_pass = false,
        .index = -1, .video_pass = false,
    };
}

void vine_sync_audio_reached(vine_sync_t *s, double t) {
    if (t < s->mixed) {
        s->audio_pass = !s->audio_pass;
    }
    s->mixed = t;
}

bool vine_sync_frame_due(const vine_sync_t *s, int index,
                         double audio_latency, double video_latency) {
    // The target: the audio's time that is heard when a frame obtained now
    // appears. What's heard now is audio_latency behind what's mixed, and
    // the frame appears video_latency from now. It's measured from the start
    // of the mixed position's pass, so it can be negative (just after the
    // mixer wraps, the end of the previous pass is still coming out; before
    // the audio's first sample, only silence is) or past the loop's end. The
    // comparison below works on that line: a frame of the other pass is a
    // loop earlier or later on it.
    double target = s->mixed - audio_latency + video_latency + VINE_SYNC_DIAL_S;

    // The frame's pass, as it will be once the video reaches it, and its
    // time in that pass.
    vine_sync_t reached = *s;
    vine_sync_video_reached(&reached, index);
    double t = index / s->fps;

    if (reached.video_pass != s->audio_pass) {
        // A pass apart. The one earlier in the loop is the one that wrapped.
        if (t < target) {
            t += s->loop;       // the frame is a pass ahead of the audio
        } else {
            t -= s->loop;       // the audio is a pass ahead of the frame
        }
    }
    return t <= target;
}

bool vine_sync_video_reached(vine_sync_t *s, int index) {
    bool wrapped = index < s->index;
    if (wrapped) {
        s->video_pass = !s->video_pass;
    }
    s->index = index;
    return wrapped;
}
