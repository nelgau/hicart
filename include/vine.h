#ifndef __VINE_H
#define __VINE_H

#include <libdragon.h>
#include <video.h>
#include <wav64.h>

#include "hi_stream.h"
#include "vine_rule.h"

// A Vine produces pictures and sound, and consumes time (DESIGN, "The Vine:
// the story"). It's one clip: its video decoder, its sound, the two streams
// they read from the card, and the pictures it holds. It never draws, never
// touches the mixer and never reads the card itself: the renderer, the
// speaker and the loader do (src/renderer.c, src/speaker.c,
// src/hi_stream.c), and the loop (src/player.c) connects them.
//
// Its clock is its own sound, as heard (step 4, NOTES 2026-10-17 night, "the
// heard clock"). The sound loops by itself; the loop hands the Vine, at
// every turn, how much of it has been heard and how long until a picture
// drawn now would appear, and the Vine applies the rule (vine_rule.h): the
// picture on screen is the newest one whose time has come. It holds two
// pictures: the current one (on screen, or about to be) and the next one
// (decoded and taken, waiting for its time). Each is taken from the decoder
// with a reference (video_take_frame) and released when the Vine is done
// with it; the renderer holds its own reference while the RDP draws.

// A deck: the memory one Vine plays from, allocated once by its owner and
// kept across clips (a flip loads another clip into the same deck). For now
// that's the two streams' caches (hi_stream.h); the decoder still allocates
// its own pictures. ("Deck", not "slot": a stream's cache is already made of
// slots.)
typedef struct {
    uint8_t *video_cache;
    uint8_t *audio_cache;
} vine_deck_t;

void vine_deck_alloc(vine_deck_t *deck);
void vine_deck_free(vine_deck_t *deck);

// Use the functions below, not the fields.
typedef struct {
    hi_stream_t *video_stream;  // the clip's .m1v on the card
    hi_stream_t *sound_stream;  // the clip's .wav64 on the card
    video_t *video;         // the decoder, reading the video stream
    wav64_t *sound;         // the clip's sound, reading the sound stream; it loops
    double fps;             // pictures per second
    double loop;            // the sound's loop, in seconds

    // The pictures it holds, each with a reference, and where they are.
    bool has_current, has_next;
    video_frame_t current;  // on screen, or about to be
    video_frame_t next;     // the one after it, waiting for its time
    rule_picture_t current_place, next_place;

    // The sound's pass bit (vine_rule.h), and its time at the last turn, to
    // see it wrap.
    int sound_pass;
    double last_heard;
} vine_t;

// Open clip (an .m1v, with its .wav64 next to it) in deck: not playing, at
// the start. Nothing is decoded yet.
void vine_open(vine_t *v, vine_deck_t *deck, const char *clip);
// Close it; the deck can take another clip.
void vine_close(vine_t *v);

// What the clip is (size, colorspace, frame rate), for the renderer.
video_info_t vine_info(vine_t *v);

// One step of decoding ahead. Returns false if there was nothing to do (the
// queue of decoded pictures is full).
bool vine_work(vine_t *v);

// Is it ready to start? Enough pictures decoded and waiting, and enough of
// the sound cached, that starting its clock now doesn't make frame 0's
// successors race the clock, or the sound wait on the card (pre-roll).
bool vine_ready(vine_t *v);

// The clip's sound, for the loop to play on the speaker. It loops by itself.
wav64_t *vine_sound(vine_t *v);

// Its sound just started, from its beginning: its clock starts there.
void vine_start(vine_t *v);

// Is a newer picture due? heard is how much of its sound has been heard
// (speaker_heard: seconds within the loop, negative before the first sample
// comes out), lead how long until a picture drawn now appears
// (renderer_lead). The Vine applies the rule: the newest picture whose time
// has come at heard + lead (+ the offset dial) becomes the current one; the
// ones passed over on the way are let go without being shown. Never waits:
// it only takes pictures already decoded. Returns true if the current
// picture changed (draw it), false if it stays (nothing newer is due yet, or
// the decoder hasn't got that far: then decoding is what's needed).
bool vine_advance(vine_t *v, double heard, double lead);

// The current picture: on screen, or to draw once vine_advance has said so.
// Valid until the next vine_advance; whoever needs it longer (the renderer,
// while the RDP draws it) adds a reference (video_frame_ref).
const video_frame_t *vine_current_frame(vine_t *v);

// Where the current picture is: its index and its pass bit (vine_rule.h).
rule_picture_t vine_current_place(vine_t *v);

#endif
