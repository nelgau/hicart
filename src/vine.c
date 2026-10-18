#include <libdragon.h>
#include <malloc.h>
#include <string.h>

#include "vine.h"
#include "frame_log.h"
#include "hi_stream.h"
#include "stream_reader.h"

// See vine.h.

// Decoded pictures the decoder may queue ahead of the one on screen.
#define VINE_BUFFERED_PICS      4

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
    video_reader_t video_reader = hi_stream_video_reader(clip,
        &(hi_stream_parms_t){ .slots = deck->video_cache, .num_slots = VINE_VIDEO_SLOTS,
                              .byte_rate = VINE_VIDEO_BYTE_RATE });
    v->video = video_open_reader(&mpeg1_codec, &video_reader,
        &(video_parms_t){ .buffered_pics = VINE_BUFFERED_PICS });
    video_set_loop(v->video, true);

    char sound_fn[256];
    sound_filename(sound_fn, sizeof(sound_fn), clip);
    wav64_reader_t sound_reader = hi_stream_wav64_reader(sound_fn,
        &(hi_stream_parms_t){ .slots = deck->audio_cache, .num_slots = VINE_AUDIO_SLOTS,
                              .byte_rate = VINE_AUDIO_BYTE_RATE });
    v->sound = wav64_load_reader(&sound_reader, sound_fn, NULL);

    v->sync = video_sync_create(v->video, NULL);
    v->head.video = v->video;
}

void vine_close(vine_t *v) {
    // Closing the sound and the decoder closes their streams; the deck's
    // memory stays with the deck.
    wav64_close(v->sound);
    video_sync_destroy(v->sync);
    video_close(v->video);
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

// Is the picture just taken already late, by time? Then it isn't shown.
// Frame 0 is always shown: showing it is what starts the sound (the loop),
// so there's no clock before it; nor is there while no sound is playing.
static bool too_late(vine_t *v, const video_frame_t *frame, double time) {
    if (frame->index == 0 || time < 0) {
        return false;
    }
    video_sync_action_t a = video_sync_step(v->sync, time, frame->index);
    // SEEK_AND_RENDER (way behind) would need video_seek, which libdragon's
    // MPEG-1 codec doesn't implement; such a picture is just shown.
    return a.kind == VIDEO_SYNC_SKIP_NEXT;
}

bool vine_advance(vine_t *v, double time) {
    // Taking the next picture lets go of the one before (video_next_frame);
    // if the RDP is still drawing it, its reference keeps it intact.
    video_frame_t frame;
    video_status_t st = video_next_frame(v->video, &frame);
    if (st == VIDEO_NEED_DATA) {
        return false;               // nothing decoded yet: the loader brings data
    }
    assertf(st == VIDEO_FRAME, "looping video ended");
    v->head.frame = frame;
    if (too_late(v, &frame, time)) {
        frame_log_skip(frame.index);
        return false;
    }
    return true;
}

const vine_picture_t *vine_head(vine_t *v) {
    return &v->head;
}

void vine_start(vine_t *v) {
    video_sync_reset(v->sync, 0);
}
