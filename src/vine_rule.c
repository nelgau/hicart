#include "vine_rule.h"

// See vine_rule.h.

rule_picture_t rule_place_after(rule_picture_t before, int index) {
    int pass = index < before.index ? !before.pass : before.pass;
    return (rule_picture_t){ index, pass };
}

double rule_time(rule_picture_t picture, rule_sound_t sound, double fps) {
    double t = picture.index / fps;
    if (picture.pass == sound.pass) {
        return t;
    }
    // A pass apart. The one earlier in the loop is the one that wrapped.
    if (t < sound.time) {
        return t + sound.loop;      // the picture is a pass ahead of the sound
    } else {
        return t - sound.loop;      // the sound is a pass ahead of the picture
    }
}

bool rule_due(rule_picture_t picture, rule_sound_t sound, double fps) {
    return rule_time(picture, sound, fps) <= sound.time;
}
