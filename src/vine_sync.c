#include "vine_sync.h"

// See vine_sync.h.

// The offset dial (DESIGN, the clock): added to the audio's time when
// judging frames, in seconds. Positive shows frames earlier (for a display
// that delays them: a TV), negative later. 0 until the clapperboard clip,
// end to end on the console, says otherwise (DESIGN item 6).
#define VINE_SYNC_DIAL_S        0.0

void vine_sync_init(vine_sync_t *s, double fps, double loop) {
    *s = (vine_sync_t){
        .fps = fps, .loop = loop,
        .heard = 0, .audio_pass = false,
        .index = -1, .video_pass = false,
    };
}

void vine_sync_audio_reached(vine_sync_t *s, double t) {
    // A wrap goes from the end of the loop to its start. Any other step back
    // isn't one: the heard clock is exact to well under a millisecond, but
    // this stays clear of noise.
    if (t < s->heard - s->loop / 2) {
        s->audio_pass = !s->audio_pass;
    }
    s->heard = t;
}

bool vine_sync_frame_due(const vine_sync_t *s, int index, double lead) {
    // The frame's pass: as it will be once the video reaches it.
    vine_sync_t reached = *s;
    vine_sync_video_reached(&reached, index);

    double appears = s->heard + lead + VINE_SYNC_DIAL_S;   // the audio's time when it appears
    double t = index / s->fps;                              // the frame's time, in its own pass
    if (reached.video_pass != s->audio_pass) {
        // A pass apart. The one earlier in the loop is the one that wrapped.
        if (t < appears) {
            t += s->loop;       // the frame is a pass ahead of the audio
        } else {
            t -= s->loop;       // the audio is a pass ahead of the frame
        }
    }
    return t <= appears;
}

void vine_sync_video_reached(vine_sync_t *s, int index) {
    if (index < s->index) {
        s->video_pass = !s->video_pass;
    }
    s->index = index;
}
