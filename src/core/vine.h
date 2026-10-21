#ifndef __VINE_H
#define __VINE_H

#include <libdragon.h>
#include <video.h>
#include <wav64.h>

#include "stream/hi_stream.h"
#include "core/vine_sync.h"

// A Vine produces video and audio, and consumes time (DESIGN, "The Vine:
// the story"). It's one clip: its video decoder, its audio, the two streams
// they read from the card, and the frames it holds. It never draws, never
// touches the mixer and never reads the card itself: the renderer, the
// speaker and the streams' reads do (src/core/renderer.c, src/core/speaker.c,
// src/stream/hi_stream.c), and the loop (src/core/player.c) connects them.
//
// Its clock is its own audio, as heard. The audio loops by itself; the loop
// hands the Vine, at every turn, how far the mixer has written it, how long
// until a sample mixed now is heard, and how long until a frame obtained now
// appears, and the Vine's sync (vine_sync.h) applies the rule: the frame on
// screen is the newest one whose time has come. It holds two frames: the
// current one (on screen, or about to be) and the next one (decoded and
// taken, waiting for its time). Each is taken from the decoder with a
// reference (video_take_frame) and released when the Vine is done with it;
// the renderer holds its own reference while the RDP draws.

// A deck: the memory one Vine plays from, allocated once by its owner and
// kept across clips (a flip loads another clip into the same deck): the two
// streams' caches (hi_stream.h), and the pictures its video decodes into
// (video.h's picture pool), so a frame the RDP is still drawing stays the
// deck's after its Vine closes, and the next clip decodes into the others
// (DESIGN, "Decks own the memory"). ("Deck", not "slot": a stream's cache is
// already made of slots.)
typedef struct {
    uint8_t *video_cache;
    uint8_t *audio_cache;
    video_picture_pool_t *picture_pool;
} vine_deck_t;

void vine_deck_alloc(vine_deck_t *deck);
void vine_deck_free(vine_deck_t *deck);

// Where a Vine is in its life (DESIGN, "A Vine's life").
typedef enum {
    VINE_WARMING,           // its streams bring the start of each file; no codecs yet
    VINE_OPEN,              // its codecs are open: it decodes, and waits to be started
    VINE_PLAYING,           // started, and not stopped since
} vine_state_t;

// Use the functions below, not the fields.
typedef struct {
    vine_state_t state;
    vine_deck_t *deck;      // the memory it plays from
    bool active;            // wanted playing (vine_set_active)
    hi_stream_t *video_stream;  // the clip's .m1v on the card
    hi_stream_t *audio_stream;  // the clip's .wav64 on the card
    video_t *video;         // the decoder, reading the video stream (once open)
    wav64_t *audio;         // the clip's audio, reading the audio stream; it loops (once open)

    // The frames it holds, each with a reference.
    bool has_current, has_next;
    video_frame_t current;  // on screen, or about to be
    video_frame_t next;     // the one after it, waiting for its time
    bool next_begins_pass;      // the next frame is the first of a pass
    bool current_begins_pass;   // the current frame is the first of a pass

    vine_sync_t sync;       // where the audio and the video have reached
} vine_t;

// Open clip (an .m1v, with its .wav64 next to it) in deck: its two streams,
// which start bringing the start of each file. It's warming: its codecs
// open in vine_work, once the streams are warm. Nothing is decoded yet.
void vine_open(vine_t *v, vine_deck_t *deck, const char *clip);
// Close it; the deck can take another clip.
void vine_close(vine_t *v);

// What the clip is (size, colorspace, frame rate), for the renderer. Once
// it's open (asserts).
video_info_t vine_info(vine_t *v);

// Where it is in its life: warming, open or playing.
vine_state_t vine_state(vine_t *v);

// Whether it's wanted playing (DESIGN, "A Vine's life": whoever decides says
// only which Vine is active). It moves toward that by itself, in vine_work.
void vine_set_active(vine_t *v, bool active);

// One step of what the Vine needs, for the loop's spare time; it manages
// itself here (DESIGN, "A Vine's life"):
//   warming   if both streams are warm, its codecs open (their header reads
//             find the bytes cached, so they don't wait): open
//   open      if it's active and ready (enough frames decoded and waiting,
//             and enough of the audio cached, that starting its clock now
//             makes neither frame 0's successors race the clock nor the
//             audio wait on the card), its clock starts, from its first
//             sample: playing; otherwise a step of decoding ahead
//   playing   if it's no longer active, it stops and goes back to its
//             start: open; otherwise a step of decoding ahead
// Returns false if there was nothing to do (not warm yet, or the queue of
// decoded frames is full). Never waits.
bool vine_work(vine_t *v);

// Start over, for a playing Vine, at once: it stops, and goes back to its
// start (vine.c, "Starting over"): open. It starts again by itself once it's
// ready, being still active. Its current frame is let go; one the renderer
// still draws stays valid (the renderer holds its own reference).
void vine_restart(vine_t *v);

// The clip's audio, for the loop to play on the speaker. It loops by itself.
// Once it's open (asserts).
wav64_t *vine_audio(vine_t *v);

// When the loop puts a playing Vine's audio on the speaker: how long the
// mixer should wait, from where it writes now, before its first sample, so
// it's heard just before the vblank frame 0 appears at (its sync's rule:
// vine_sync_start_wait). The latencies as for vine_advance, read together;
// vblank, the display's period.
double vine_audio_wait(vine_t *v, double audio_latency, double video_latency, double vblank);

// Is a newer frame due? mixed is where the mixer has written its audio up
// to (speaker_mixed: seconds within the loop), audio_latency how long until
// a sample mixed now is heard (audio_get_output_latency), video_latency how
// long until a frame obtained now appears (display_get_output_latency); the
// three read together, before a framebuffer is obtained. The Vine applies
// the rule: the newest frame whose time has come by the moment it appears
// becomes the current one; the ones passed over on the way are let go
// without being shown. Never waits: it only takes frames already decoded.
// Returns true if the current frame changed (draw it), false if it stays
// (nothing newer is due yet, or the decoder hasn't got that far: then
// decoding is what's needed). A Vine that isn't playing has no newer frame
// due: false (and mixed is ignored).
bool vine_advance(vine_t *v, double mixed, double audio_latency, double video_latency);

// The current frame: on screen, or to draw once vine_advance has said so.
// Valid until the next vine_advance; whoever needs it longer (the renderer,
// while the RDP draws it) adds a reference (video_frame_ref).
const video_frame_t *vine_current_frame(vine_t *v);

// Does the current frame begin a pass? The first frame shown does, and so
// does the first frame after the video wraps (usually frame 0; the one after
// it if frame 0 was let go). The sync notices the wrap (vine_sync.h); the
// Vine says so here.
bool vine_current_begins_pass(vine_t *v);

#endif
