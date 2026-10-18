#ifndef __VINE_H
#define __VINE_H

#include <libdragon.h>
#include <video.h>
#include <video_sync.h>
#include <wav64.h>

#include "hi_stream.h"

// A Vine produces pictures and sound, and consumes time (DESIGN, "The Vine:
// the story"). It's one clip: its video decoder, its sound, the two streams
// they read from the card, and its clock (the sync controller). It never
// draws, never touches the mixer and never reads the card itself: the
// renderer, the speaker and the loader do (src/renderer.c, src/speaker.c,
// src/hi_stream.c), and the loop (src/player.c) connects them.
//
// Step 2 (NOTES, 2026-10-17 evening): today's behavior in this shape. The
// clock is the speaker's time as it is today, and libdragon's video_sync
// decides which pictures to skip; the loop restarts the sound at frame 0.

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
    wav64_t *sound;         // the clip's sound, reading the sound stream
    video_sync_t *sync;     // the clock: which pictures to skip
    video_frame_t head;     // the picture to draw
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

// Move to the next picture to show. time is the clip's time by its sound in
// seconds (speaker_time), or negative if no sound is playing; by it the sync
// controller lets go of pictures that are already late. Returns false if no
// picture is decoded yet, or if the one it took was too late (call again).
bool vine_advance(vine_t *v, double time);

// The picture to draw, once vine_advance has returned true. It stays valid
// until the next vine_advance; whoever needs it longer (the renderer, while
// the RDP draws it) adds a reference (video_frame_ref: the frame knows its
// decoder).
const video_frame_t *vine_head(vine_t *v);

// The clip's sound, for the loop to play on the speaker.
wav64_t *vine_sound(vine_t *v);

// The sound just started from the beginning: the clock starts over.
void vine_start(vine_t *v);

#endif
