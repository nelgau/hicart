#include <libdragon.h>
#include <malloc.h>
#include <string.h>

#include "core/vine.h"
#include "logging/frame_log.h"
#include "logging/frame_hash.h"
#include "sd/hi_stream.h"
#include "sd/stream_reader.h"

// See vine.h.

// Decoded frames the decoder may queue ahead (not counting the ones the
// Vine has taken: the current and the next).
#define VINE_BUFFERED_FRAMES    4

// Ready to start (pre-roll, DESIGN item 4; NOTES, 2026-10-17 evening, "step
// 3: pre-roll"):
//
// - Frames: 2 waiting, the smallest number with frame 0 on screen for
//   exactly 2 vblanks and nothing held 3 in the first pass, in every build
//   we have (measured, K = 1 to 4). With 1, frame 1 is still decoded in a
//   race with the clock. 3 and 4 work too (decoding ahead makes room in the
//   decoder's bitstream buffer itself: NOTES, "poll-room") but only add
//   latency before frame 0.
// - Audio: one unit (4 KB, 250 ms at 16 KB/s) cached past where its reader
//   is. Until the audio starts, its reader is at its beginning (it has read
//   the header); the open brought in the unit it's in, so this asks for the
//   next. Why: the loader serves the stream with the least runway, and right
//   after the start that's the video while the decoder fills its queue (up to
//   2 more frames, ~40 ms); without pre-roll the audio once waited ~200 ms
//   for its second unit and blocked on the card. A unit is the smallest
//   amount the cache deals in that covers that window. On the hard clip it
//   never binds (the 2 frames take longer than the audio's second unit);
//   it's here so being ready doesn't depend on that.
#define VINE_READY_FRAMES       2
#define VINE_READY_AUDIO_BYTES  HI_STREAM_UNIT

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
static void audio_filename(char *dst, size_t size, const char *clip) {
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
    // end, it keeps decoding ahead across the loop, and each frame says
    // where it is in the clip (video_frame_t::index).
    v->video_stream = hi_stream_open(clip,
        &(hi_stream_parms_t){ .slots = deck->video_cache, .num_slots = VINE_VIDEO_SLOTS,
                              .byte_rate = VINE_VIDEO_BYTE_RATE });
    video_reader_t video_reader = hi_stream_video_reader(v->video_stream);
    v->video = video_open_reader(&mpeg1_codec, &video_reader,
        &(video_parms_t){ .buffered_pics = VINE_BUFFERED_FRAMES });
    video_set_loop(v->video, true);

    char audio_fn[256];
    audio_filename(audio_fn, sizeof(audio_fn), clip);
    v->audio_stream = hi_stream_open(audio_fn,
        &(hi_stream_parms_t){ .slots = deck->audio_cache, .num_slots = VINE_AUDIO_SLOTS,
                              .byte_rate = VINE_AUDIO_BYTE_RATE });
    wav64_reader_t audio_reader = hi_stream_wav64_reader(v->audio_stream);
    v->audio = wav64_load_reader(&audio_reader, audio_fn, NULL);
    // The audio loops by itself, the whole file: it's the clock, and it
    // only stops when the Vine does (NOTES, "the clock, measured and read",
    // 3: going back to its start is reading on, for its stream).
    wav64_set_loop(v->audio, true);
    // Its header read, the audio stream's reader is at the file's beginning,
    // where the header is: a rewind puts it back there.
    v->audio_start = hi_stream_read_position(v->audio_stream);
}

void vine_close(vine_t *v) {
    // The frames it holds go back first (the decoder asserts that none is
    // still referenced when it closes); then the audio and the decoder
    // (their readers print the streams' stats), then the streams. The deck's
    // memory stays with the deck.
    if (v->has_next) video_frame_unref(&v->next);
    if (v->has_current) video_frame_unref(&v->current);
    wav64_close(v->audio);
    hi_stream_close(v->audio_stream);
    video_close(v->video);
    hi_stream_close(v->video_stream);
    *v = (vine_t){0};
}

video_info_t vine_info(vine_t *v) {
    return video_get_info(v->video);
}

wav64_t *vine_audio(vine_t *v) {
    return v->audio;
}

// --------------------------------------------------------------------------
// Frames and time

bool vine_work(vine_t *v) {
    return video_poll(v->video);
}

bool vine_ready(vine_t *v) {
    return video_frames_waiting(v->video) >= VINE_READY_FRAMES &&
        hi_stream_cached_ahead(v->audio_stream) >= VINE_READY_AUDIO_BYTES;
}

void vine_start(vine_t *v) {
    double fps = video_get_info(v->video).framerate;
    double loop = v->audio->wave.loop_len / (double)v->audio->wave.frequency;
    vine_sync_init(&v->sync, fps, loop);
    v->playing = true;
}

void vine_stop(vine_t *v) {
    v->playing = false;
}

void vine_rewind(vine_t *v) {
    assertf(!v->playing, "vine: rewound while playing (vine_stop first)");

    // The frames it holds go back. One the renderer still draws stays
    // valid: the renderer holds its own reference until the RDP is done.
    if (v->has_next) video_frame_unref(&v->next);
    if (v->has_current) video_frame_unref(&v->current);
    v->has_next = false;
    v->has_current = false;
    v->next_begins_pass = false;
    v->current_begins_pass = false;

    // The decoder starts over: it drops the frames it decoded ahead, keeps
    // the header and its buffers, and reads its stream again from the start
    // (its reader goes back to 0; nothing is read now).
    video_rewind(v->video);
    frame_hash_rewound();

    // Both streams' readers go back to the clip's beginning, so the loader
    // brings that in next: the video's to 0, the audio's to where it was
    // once the Vine was opened (in its header). The mixer reads from
    // there when the audio is played again.
    hi_stream_seek(v->video_stream, 0);
    hi_stream_seek(v->audio_stream, v->audio_start);
}

bool vine_advance(vine_t *v, double mixed, double audio_latency, double video_latency) {
    assertf(v->playing, "vine: advanced while not playing");
    vine_sync_audio_reached(&v->sync, mixed);
    bool advanced = false;
    bool pass_began = false;    // by any frame reached on the way, shown or let go
    while (true) {
        // The next frame: taken from the decoder if it has one ready. This
        // never decodes; that waits for spare time.
        if (!v->has_next) {
            if (video_frames_waiting(v->video) == 0) {
                break;              // the decoder hasn't got that far yet
            }
            video_status_t st = video_take_frame(v->video, &v->next);
            assertf(st == VIDEO_FRAME, "vine: no frame although one was waiting (%d)", st);
            frame_hash_taken(&v->next);
            v->has_next = true;
            v->next_begins_pass = v->next.index == 0;   // a pass starts at frame 0 (the decoder counts from 0 again at each loop)
        }
        if (!vine_sync_frame_due(&v->sync, v->next.index, v->next_begins_pass,
                                 audio_latency, video_latency)) {
            break;                  // its time hasn't come
        }

        // It's due: the video reaches it, and it becomes the current frame.
        // A current frame that only just became current is let go without
        // ever being on screen. The Vine is done with the old current frame
        // (the renderer keeps its own reference while the RDP draws it).
        if (advanced) {
            frame_log_skip(v->current.index);
        }
        if (v->has_current) {
            video_frame_unref(&v->current);
        }
        bool begins_pass = v->next_begins_pass;
        v->current = v->next;
        v->has_current = true;
        v->has_next = false;
        vine_sync_video_reached(&v->sync, begins_pass);
        if (begins_pass) {
            pass_began = true;
        }
        advanced = true;
    }

    // A pass begun by a frame that was let go on the way is begun by the
    // frame that's shown instead.
    if (advanced) {
        v->current_begins_pass = pass_began;
    }
    return advanced;
}

const video_frame_t *vine_current_frame(vine_t *v) {
    assertf(v->has_current, "vine: no current frame yet");
    return &v->current;
}

bool vine_current_begins_pass(vine_t *v) {
    assertf(v->has_current, "vine: no current frame yet");
    return v->current_begins_pass;
}
