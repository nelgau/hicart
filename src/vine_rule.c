#include "vine_rule.h"

// See vine_rule.h.

rule_frame_t rule_place_after(rule_frame_t before, int index) {
    int pass = index < before.index ? !before.pass : before.pass;
    return (rule_frame_t){ index, pass };
}

double rule_time(rule_frame_t frame, rule_audio_t audio, double fps) {
    double t = frame.index / fps;
    if (frame.pass == audio.pass) {
        return t;
    }
    // A pass apart. The one earlier in the loop is the one that wrapped.
    if (t < audio.time) {
        return t + audio.loop;      // the frame is a pass ahead of the audio
    } else {
        return t - audio.loop;      // the audio is a pass ahead of the frame
    }
}

bool rule_due(rule_frame_t frame, rule_audio_t audio, double fps) {
    return rule_time(frame, audio, fps) <= audio.time;
}
