#ifndef __PICTURE_HASH_H
#define __PICTURE_HASH_H

#include <stdint.h>
#include <video.h>

// The picture hash: an instrument, built only with HI_PICTURE_HASH (make
// fake HI_PICTURE_HASH=1). It hashes the Y plane of every picture the Vine
// takes, in the order it takes them (display order, skipped pictures too),
// so a change can be shown to leave the pictures alone: NOTES' "pictures:
// 941 hash=1d600477" for the hard clip's ten passes.
//
// It never waits on the RSP. A picture is hashed once the RDP has finished
// a frame queued after the picture was taken: the RSP runs one queue in
// order, so by the time it got to that frame's commands it had finished
// decoding the picture. Until then the hash holds a reference to the
// picture (video_frame_ref), so its decoder can't reuse it; a picture the
// renderer draws is held exactly as long as the renderer holds it (until
// its own frame is drawn), so the hash adds no wait for those.
//
// Without HI_PICTURE_HASH these are empty.

#ifdef HI_PICTURE_HASH

// The Vine took picture (video_next_frame).
void picture_hash_taken(const video_frame_t *picture);

// The renderer queued frame frame_no for the RDP.
void picture_hash_frame_queued(uint32_t frame_no);

// The RDP has finished every frame up to frame_no: hash the pictures waiting
// on those, in the order they were taken.
void picture_hash_frames_drawn(uint32_t frame_no);

// The RSP and the RDP are idle (renderer_close): hash the rest and print
// "pictures: N hash=H".
void picture_hash_finish(void);

#else

static inline void picture_hash_taken(const video_frame_t *picture) { (void)picture; }
static inline void picture_hash_frame_queued(uint32_t frame_no) { (void)frame_no; }
static inline void picture_hash_frames_drawn(uint32_t frame_no) { (void)frame_no; }
static inline void picture_hash_finish(void) {}

#endif

#endif
