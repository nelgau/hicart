#include <libdragon.h>
#include <malloc.h>
#include <string.h>

#include "core/media.h"
#include "core/vine.h"
#include "logging/frame_log.h"
#include "logging/frame_hash.h"
#include "stream/hi_stream.h"
#include "stream/readers.h"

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
//   next. Why: the I/O layer serves the stream with the least runway, and right
//   after the start that's the video while the decoder fills its queue (up to
//   2 more frames, ~40 ms); without pre-roll the audio once waited ~200 ms
//   for its second unit and blocked on the card. A unit is the smallest
//   amount the cache deals in that covers that window. On the hard clip it
//   never binds (the 2 frames take longer than the audio's second unit);
//   it's here so being ready doesn't depend on that.
#define VINE_READY_FRAMES       2
#define VINE_READY_AUDIO_BYTES  HI_STREAM_UNIT

// The streams. Their reads are ranked by when they run out, at these rates.
// Audio: every clip's is ~16 KB/s (VADPCM); 10 slots (40 KB) is ~2.5 s.
// Video: our clips are 66-95 KB/s; 24 slots (96 KB) is ~1 s at the most,
// plus what the decoder's own buffer holds (32 KB).
#define VINE_AUDIO_SLOTS        10
#define VINE_AUDIO_BYTE_RATE    (16 * 1024)
#define VINE_VIDEO_SLOTS        24
#define VINE_VIDEO_BYTE_RATE    (96 * 1024)

// Warm: how much of each file is cached, from its start, before its codec
// opens (DESIGN, "A Vine's life"). Tuned, not derived from the formats
// (Nelson): enough that the codecs' header reads find everything there and
// don't wait. The gauge is each stream's blocking= count in the log (its
// reader's close prints it): the header read was its one blocking read; 0
// when these are enough. Too small, and the open still works, waiting.
#define VINE_VIDEO_WARM_BYTES   4096
#define VINE_AUDIO_WARM_BYTES   4096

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
    // Pictures for every Vine's video (media.h), decoding as far ahead as
    // a Vine does: the one place that says how far.
    deck->picture_pool = video_picture_pool_alloc(&mpeg1_codec,
        HI_MEDIA_WIDTH, HI_MEDIA_HEIGHT, VINE_BUFFERED_FRAMES);
}

void vine_deck_free(vine_deck_t *deck) {
    video_picture_pool_free(deck->picture_pool);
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
    v->deck = deck;
    v->video_stream = hi_stream_open(clip,
        &(hi_stream_parms_t){ .slots = deck->video_cache, .num_slots = VINE_VIDEO_SLOTS,
                              .byte_rate = VINE_VIDEO_BYTE_RATE });
    char audio_fn[256];
    audio_filename(audio_fn, sizeof(audio_fn), clip);
    v->audio_stream = hi_stream_open(audio_fn,
        &(hi_stream_parms_t){ .slots = deck->audio_cache, .num_slots = VINE_AUDIO_SLOTS,
                              .byte_rate = VINE_AUDIO_BYTE_RATE });
    v->state = VINE_WARMING;
}

// Is s warm: is enough of its file cached, from its start? (Its reader is
// still there: nothing has read it yet.) A file shorter than that is warm
// once it's all in. Not before its file is found: asking its size would
// wait for the find.
static bool stream_warm(hi_stream_t *s, uint32_t warm_bytes) {
    if (!hi_stream_found(s)) {
        return false;
    }
    uint32_t size = hi_stream_size(s);
    return hi_stream_cached_ahead(s) >= (warm_bytes < size ? warm_bytes : size);
}

// The codecs open, each on its stream.
static void open_codecs(vine_t *v) {
    // Our clips are MPEG-1 (cards/scripts/encode-media.sh), so the codec is fixed.
    // The decoder loops by itself (video_set_loop): it never reaches the
    // end, it keeps decoding ahead across the loop, and each frame says
    // where it is in the clip (video_frame_t::index).
    video_reader_t video_reader = hi_stream_video_reader(v->video_stream);
    v->video = video_open_reader(&mpeg1_codec, &video_reader,
        &(video_parms_t){ .picture_pool = v->deck->picture_pool });
    video_set_loop(v->video, true);
    // Its frames are drawn as every Vine's video is (media.h): checked here,
    // once a clip, where its header is first known.
    video_info_t info = video_get_info(v->video);
    assertf(info.width == HI_MEDIA_WIDTH && info.height == HI_MEDIA_HEIGHT,
        "vine: %s is %dx%d; every Vine's video is %dx%d",
        hi_stream_name(v->video_stream), info.width, info.height, HI_MEDIA_WIDTH, HI_MEDIA_HEIGHT);
    assertf(memcmp(&info.colorspace, &HI_MEDIA_COLORSPACE, sizeof(info.colorspace)) == 0,
        "vine: %s isn't in every Vine's video's colorspace", hi_stream_name(v->video_stream));

    wav64_reader_t audio_reader = hi_stream_wav64_reader(v->audio_stream);
    v->audio = wav64_load_reader(&audio_reader, hi_stream_name(v->audio_stream), NULL);
    // The audio loops by itself, the whole file: it's the clock, and it
    // only stops when the Vine does (NOTES, "the clock, measured and read",
    // 3: going back to its start is reading on, for its stream).
    wav64_set_loop(v->audio, true);
}

void vine_close(vine_t *v) {
    // The frames it holds go back first, to the deck's pictures, for the
    // next clip to decode into (one the RDP is still drawing stays busy
    // there until the renderer lets go); then the audio and the decoder, if
    // they opened (their readers print the streams' stats), then the
    // streams. The deck's memory stays with the deck.
    if (v->has_next) video_frame_unref(&v->next);
    if (v->has_current) video_frame_unref(&v->current);
    if (v->state != VINE_WARMING) {
        wav64_close(v->audio);
        video_close(v->video);
    }
    hi_stream_close(v->audio_stream);
    hi_stream_close(v->video_stream);
    *v = (vine_t){0};
}

video_info_t vine_info(vine_t *v) {
    assertf(v->state != VINE_WARMING, "vine: no info while warming");
    return video_get_info(v->video);
}

wav64_t *vine_audio(vine_t *v) {
    assertf(v->state != VINE_WARMING, "vine: no audio while warming");
    return v->audio;
}

double vine_audio_wait(vine_t *v, double audio_latency, double video_latency, double vblank) {
    assertf(v->state == VINE_PLAYING, "vine: its audio's start asked while not playing");
    return vine_sync_start_wait(audio_latency, video_latency, vblank);
}

// --------------------------------------------------------------------------
// Its life

vine_state_t vine_state(vine_t *v) {
    return v->state;
}

void vine_set_active(vine_t *v, bool active) {
    v->active = active;
    // Its streams' reads go first while it's the active Vine, playing or
    // still getting ready (hi_stream.h).
    hi_stream_set_active(v->video_stream, active);
    hi_stream_set_active(v->audio_stream, active);
}

// Ready to start: enough frames decoded and waiting, and enough of the
// audio cached (pre-roll, above).
static bool ready(vine_t *v) {
    return video_frames_waiting(v->video) >= VINE_READY_FRAMES &&
        hi_stream_cached_ahead(v->audio_stream) >= VINE_READY_AUDIO_BYTES;
}

// Its clock starts, from its audio's first sample: the loop puts that audio
// on the speaker in the same turn (DESIGN, "A Vine's life": the loop
// connects).
static void start(vine_t *v) {
    double fps = video_get_info(v->video).framerate;
    double loop = v->audio->wave.loop_len / (double)v->audio->wave.frequency;
    vine_sync_init(&v->sync, fps, loop);
    v->state = VINE_PLAYING;
}

// Starting over. Two parts, in this order: its clock halts (no newer frame
// comes due), then it goes back to its start. The frames it holds go back;
// its decoder starts over (it keeps the header it read and its buffers, and
// a frame still on loan to the RDP stays valid); both streams' readers go
// back to the clip's start, so that's what the I/O brings next. Never waits
// on the card. Afterwards it's as if just opened: open, ready again after
// its pre-roll.
static void stop_and_rewind(vine_t *v) {
    v->state = VINE_OPEN;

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
    // (its reader goes back to 0, and the stream with it, so its read
    // brings the beginning in next; nothing is read now).
    video_rewind(v->video);
    frame_hash_rewound();

    // The audio's reader goes back to its first sample, and the stream with
    // it, so its read brings that in next too. The mixer reads from there
    // when the audio is played again.
    wav64_rewind(v->audio);
}

bool vine_work(vine_t *v) {
    switch (v->state) {
    case VINE_WARMING:
        if (!stream_warm(v->video_stream, VINE_VIDEO_WARM_BYTES) ||
            !stream_warm(v->audio_stream, VINE_AUDIO_WARM_BYTES)) {
            return false;           // their reads are still bringing the start
        }
        open_codecs(v);
        v->state = VINE_OPEN;
        return true;
    case VINE_OPEN:
        if (v->active && ready(v)) {
            start(v);
            return true;
        }
        return video_poll(v->video);
    case VINE_PLAYING:
        if (!v->active) {
            stop_and_rewind(v);
            return true;
        }
        return video_poll(v->video);
    }
    return false;
}

void vine_restart(vine_t *v) {
    assertf(v->state == VINE_PLAYING, "vine: restarted while %s",
        v->state == VINE_WARMING ? "warming" : "open");
    stop_and_rewind(v);
}

// --------------------------------------------------------------------------
// Frames and time

bool vine_advance(vine_t *v, double mixed, double audio_latency, double video_latency) {
    if (v->state != VINE_PLAYING) {
        return false;               // not playing: no newer frame is due
    }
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
