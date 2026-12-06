#ifndef __FRAME_HASH_H
#define __FRAME_HASH_H

#include <stdint.h>
#include <video.h>

// The frame hash: an instrument, built only with HI_FRAME_HASH (make -f
// Makefile.libdragon playback HI_FRAME_HASH=1). It hashes the Y plane of every frame the Vine takes, in
// the order it takes them (display order, skipped frames too), so a change
// can be shown to leave the frames alone (the hard clip's ten passes: 942
// frames, hash=2fe70bd0).
//
// It never waits on the RSP. A frame is hashed once the RDP has finished a
// draw queued after the frame was taken: the RSP runs one queue in order, so
// by the time it got to that draw's commands it had finished decoding the
// frame. Until then the hash holds a reference to the frame
// (video_frame_ref), so its decoder can't reuse it; a frame the renderer
// draws is held exactly as long as the renderer holds it (until its own draw
// is finished), so the hash adds no wait for those.
//
// Without HI_FRAME_HASH these are empty.

#ifdef HI_FRAME_HASH

// The Vine took frame (video_take_frame).
void frame_hash_taken(const video_frame_t *frame);

// The renderer queued draw draw_no for the RDP.
void frame_hash_draw_queued(uint32_t draw_no);

// The RDP has finished every draw up to draw_no: hash the frames waiting on
// those, in the order they were taken.
void frame_hash_draws_finished(uint32_t draw_no);

// The Vine rewound (vine_restart): the frames it takes from now on are a new
// run of the clip, hashed on their own. Each run prints its own line when
// it's done, "frames: N hash=H", so two runs from the start can be compared.
void frame_hash_rewound(void);

// The RSP and the RDP are idle (renderer_close): hash the rest and print
// "frames: N hash=H" for the last run (the only one, without a rewind).
void frame_hash_finish(void);

#else

static inline void frame_hash_taken(const video_frame_t *frame) { (void)frame; }
static inline void frame_hash_draw_queued(uint32_t draw_no) { (void)draw_no; }
static inline void frame_hash_draws_finished(uint32_t draw_no) { (void)draw_no; }
static inline void frame_hash_rewound(void) {}
static inline void frame_hash_finish(void) {}

#endif

#endif
