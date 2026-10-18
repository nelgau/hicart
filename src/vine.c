#include <libdragon.h>
#include <malloc.h>
#include <string.h>

#include "vine.h"
#include "frame_log.h"
#include "picture_hash.h"
#include "hi_stream.h"
#include "stream_reader.h"

// See vine.h.

// Decoded pictures the decoder may queue ahead (not counting the ones the
// Vine has taken: the current and the next).
#define VINE_BUFFERED_PICS      4

// The offset dial (DESIGN, the clock): added to the sound's time when
// judging pictures, in seconds. Positive shows pictures earlier (for a
// display that delays them: a TV), negative later. 0 until the clapperboard
// clip, end to end on the console, says otherwise (DESIGN item 6).
#define VINE_DIAL_S             0.0

// Ready to start (pre-roll, DESIGN item 4; NOTES, 2026-10-17 evening, "step
// 3: pre-roll"):
//
// - Pictures: 2 waiting, the smallest number with frame 0 on screen for
//   exactly 2 vblanks and nothing held 3 in the first pass, in every build
//   we have (measured, K = 1 to 4). With 1, frame 1 is still decoded in a
//   race with the clock. 3 and 4 work too (decoding ahead makes room in the
//   decoder's bitstream buffer itself: NOTES, "poll-room") but only add
//   latency before frame 0.
// - Sound: one unit (4 KB, 250 ms at 16 KB/s) cached past where its reader
//   is. Until the sound starts, its reader is at its beginning (it has read
//   the header); the open brought in the unit it's in, so this asks for the
//   next. Why: the loader serves the stream with the least runway, and right
//   after the start that's the video while the decoder fills its queue (up to
//   2 more pictures, ~40 ms); without pre-roll the sound once waited ~200 ms
//   for its second unit and blocked on the card. A unit is the smallest
//   amount the cache deals in that covers that window. On the hard clip it
//   never binds (the 2 pictures take longer than the sound's second unit);
//   it's here so being ready doesn't depend on that.
#define VINE_READY_PICTURES     2
#define VINE_READY_SOUND_BYTES  HI_STREAM_UNIT

// The streams. The loader ranks them by runway, in ms at these rates.
// Audio: every clip's is ~16 KB/s (VADPCM); 10 slots (40 KB) is ~2.5 s.
// Video: our clips are 66-95 KB/s; 24 slots (96 KB) is ~1 s at the most,
// plus what the decoder's own buffer holds (32 KB).
#define VINE_AUDIO_SLOTS        10
#define VINE_AUDIO_BYTE_RATE    (16 * 1024)
#define VINE_VIDEO_SLOTS        24
#define VINE_VIDEO_BYTE_RATE    (96 * 1024)

// --------------------------------------------------------------------------
// The deck

static uint8_t *cache_alloc(int num_slots) {
    uint8_t *m = memalign(HI_STREAM_SLOTS_ALIGN, HI_STREAM_SLOTS_SIZE(num_slots));
    assertf(m, "vine: out of memory for a stream's %d slots", num_slots);
    return m;
}

void vine_deck_alloc(vine_deck_t *deck) {
    deck->video_cache = cache_alloc(VINE_VIDEO_SLOTS);
    deck->audio_cache = cache_alloc(VINE_AUDIO_SLOTS);
}

void vine_deck_free(vine_deck_t *deck) {
    free(deck->audio_cache);
    free(deck->video_cache);
    *deck = (vine_deck_t){0};
}

// --------------------------------------------------------------------------
// Opening and closing

// "dir/clip.m1v" -> "dir/clip.wav64" (the media pipeline writes them in pairs).
static void sound_filename(char *dst, size_t size, const char *clip) {
    const char *ext = strrchr(clip, '.');
    assertf(ext, "clip filename has no extension: %s", clip);
    size_t base_len = ext - clip;
    assertf(base_len + sizeof(".wav64") <= size, "clip filename too long: %s", clip);
    memcpy(dst, clip, base_len);
    strcpy(dst + base_len, ".wav64");
}

void vine_open(vine_t *v, vine_deck_t *deck, const char *clip) {
    *v = (vine_t){0};

    // Our clips are MPEG-1 (scripts/encode-media.sh), so the codec is fixed.
    // The decoder loops by itself (video_set_loop): it never reaches the
    // end, it keeps decoding ahead across the loop, and each picture says
    // where it is in the clip (video_frame_t::index).
    v->video_stream = hi_stream_open(clip,
        &(hi_stream_parms_t){ .slots = deck->video_cache, .num_slots = VINE_VIDEO_SLOTS,
                              .byte_rate = VINE_VIDEO_BYTE_RATE });
    video_reader_t video_reader = hi_stream_video_reader(v->video_stream);
    v->video = video_open_reader(&mpeg1_codec, &video_reader,
        &(video_parms_t){ .buffered_pics = VINE_BUFFERED_PICS });
    video_set_loop(v->video, true);

    char sound_fn[256];
    sound_filename(sound_fn, sizeof(sound_fn), clip);
    v->sound_stream = hi_stream_open(sound_fn,
        &(hi_stream_parms_t){ .slots = deck->audio_cache, .num_slots = VINE_AUDIO_SLOTS,
                              .byte_rate = VINE_AUDIO_BYTE_RATE });
    wav64_reader_t sound_reader = hi_stream_wav64_reader(v->sound_stream);
    v->sound = wav64_load_reader(&sound_reader, sound_fn, NULL);
    // The sound loops by itself, the whole file: it's the clock, and it
    // never stops (NOTES, "the clock, measured and read", 3: going back to
    // its start is reading on, for its stream).
    wav64_set_loop(v->sound, true);

    v->fps = video_get_info(v->video).framerate;
    v->loop = v->sound->wave.loop_len / (double)v->sound->wave.frequency;
}

void vine_close(vine_t *v) {
    // The pictures it holds go back first (the decoder asserts that none is
    // still referenced when it closes); then the sound and the decoder
    // (their readers print the streams' stats), then the streams. The deck's
    // memory stays with the deck.
    if (v->has_next) video_frame_unref(&v->next);
    if (v->has_current) video_frame_unref(&v->current);
    wav64_close(v->sound);
    hi_stream_close(v->sound_stream);
    video_close(v->video);
    hi_stream_close(v->video_stream);
    *v = (vine_t){0};
}

video_info_t vine_info(vine_t *v) {
    return video_get_info(v->video);
}

wav64_t *vine_sound(vine_t *v) {
    return v->sound;
}

// --------------------------------------------------------------------------
// Pictures and time

bool vine_work(vine_t *v) {
    return video_poll(v->video);
}

bool vine_ready(vine_t *v) {
    return video_frames_waiting(v->video) >= VINE_READY_PICTURES &&
        hi_stream_cached_ahead(v->sound_stream) >= VINE_READY_SOUND_BYTES;
}

void vine_start(vine_t *v) {
    v->sound_pass = 0;
    v->last_heard = -1e9;       // nothing heard yet: the first time can't look like a wrap
}

// The sound's pass bit flips when its time goes down: the loop wrapped. A
// wrap goes from the end of the loop to its start; any other step back (the
// heard clock is exact to well under a millisecond, but stay clear of
// noise) isn't one.
static void hear(vine_t *v, double heard) {
    if (heard < v->last_heard - v->loop / 2) {
        v->sound_pass = !v->sound_pass;
    }
    v->last_heard = heard;
}

// Take the next picture, if the decoder has one ready (never decodes: that
// waits for spare time). Its place: after the current picture's.
static bool take_next(vine_t *v) {
    if (v->has_next) {
        return true;
    }
    if (video_frames_waiting(v->video) == 0) {
        return false;               // the decoder hasn't got that far
    }
    video_frame_t frame;
    video_status_t st = video_take_frame(v->video, &frame);
    assertf(st == VIDEO_FRAME, "vine: no frame although one was waiting (%d)", st);
    picture_hash_taken(&frame);
    v->next = frame;
    v->next_place = v->has_current ? rule_place_after(v->current_place, frame.index)
                                   : (rule_picture_t){ frame.index, 0 };
    v->has_next = true;
    return true;
}

// The next picture becomes the current one; the Vine is done with the old
// current one (the renderer keeps its own reference while the RDP draws it).
static void make_next_current(vine_t *v) {
    if (v->has_current) {
        video_frame_unref(&v->current);
    }
    v->current = v->next;
    v->current_place = v->next_place;
    v->has_current = true;
    v->has_next = false;
}

bool vine_advance(vine_t *v, double heard, double lead) {
    hear(v, heard);
    // The sound's time when a picture drawn now appears.
    rule_sound_t sound = { heard + lead + VINE_DIAL_S, v->sound_pass, v->loop };
    bool changed = false;
    while (true) {
        if (!take_next(v)) {
            break;                  // the decoder hasn't got that far yet
        }
        if (!rule_due(v->next_place, sound, v->fps)) {
            break;                  // the next picture's time hasn't come
        }
        if (changed) {
            // The current picture only just became current: it's let go
            // without ever being on screen.
            frame_log_skip(v->current.index);
        }
        make_next_current(v);
        changed = true;
    }
    return changed;
}

const video_frame_t *vine_current_frame(vine_t *v) {
    assertf(v->has_current, "vine: no current picture yet");
    return &v->current;
}

rule_picture_t vine_current_place(vine_t *v) {
    return v->current_place;
}
