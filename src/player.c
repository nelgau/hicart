#include <libdragon.h>
#include <malloc.h>

#include <video.h>
#include <video_sync.h>
#include <yuv.h>
#include <display.h>
#include <vi.h>
#include <wav64.h>
#include <mixer.h>
#include <rdpq.h>
#include <rdpq_attach.h>

#include "frame_budget.h"
#include "frame_log.h"
#include "av_log.h"
#include "player.h"
#include "mem_probe.h"
#include "hi_stream.h"
#include "stream_reader.h"

// ---------------------------------------------------------------------------
// Player: one clip (video + its audio), played in a loop.
//
// The decoder loops by itself (video_set_loop): it never reaches the end,
// it keeps decoding ahead across the loop, and each frame says where it is
// in the clip (video_frame_t::index). Each step of the main loop is:
//
//   1. take a frame    video_next_frame(). Frame 0 starts a pass:
//                      player_pass_start counts it (and stops after
//                      PLAYER_LOOPS).
//   2. player_sync     audio is the clock; the sync controller decides,
//                      from the frame's own index, whether to show it or
//                      drop it (behind). Frame 0 is always shown.
//   3. player_present  wait for a free framebuffer (decoding ahead while we
//                      wait), blit the frame, show it. Showing frame 0
//                      starts the audio: frame 0 and the first sample begin
//                      together, every pass.
//
// Drawing a frame lends its picture to the RDP until the RDP has finished
// that frame (rdp_lend, rdp_take_back): only then may the decoder reuse it.
//
// mixer_try_play() runs around these steps to keep the audio buffers full.
// Video and audio read their bytes through libdragon readers
// (video_reader_t, wav64_reader_t) over streams: each file comes from the
// card through a small cache (stream_reader.c, hi_stream.c), filled by
// hi_loader_poll in the time the loop would otherwise wait.
// ---------------------------------------------------------------------------

// How many times the clip plays before hi_video_play() returns.
// scripts/ares-test.sh and the frame-log baselines assume 10.
#define PLAYER_LOOPS            10

// Decoded pictures the video codec may queue ahead of display.
#define PLAYER_BUFFERED_PICS    4

// Mixer channel used for the clip's audio.
#define PLAYER_AUDIO_CH         0

// The streams. The loader ranks them by runway, in ms at these rates.
// Audio: every clip's is ~16 KB/s (VADPCM); 10 slots (40 KB) is ~2.5 s.
// Video: our clips are 66-95 KB/s; 24 slots (96 KB) is ~1 s at the most,
// plus what the decoder's own buffer holds (32 KB).
#define PLAYER_AUDIO_SLOTS      10
#define PLAYER_AUDIO_BYTE_RATE  (16 * 1024)
#define PLAYER_VIDEO_SLOTS      24
#define PLAYER_VIDEO_BYTE_RATE  (96 * 1024)

typedef struct {
    video_t *video;
    video_sync_t *vsync;
    yuv_blitter_t yuv;
    wav64_t *audio;
    uint8_t *video_slots;   // the streams' cache memory (hi_stream.h): the
    uint8_t *audio_slots;   // player's, allocated at open, freed at close

    int passes;         // passes started (frame 0 taken)
    int last_index;     // index of the last frame taken (for the loop marker)
} player_t;

// ---------------------------------------------------------------------------
// Pictures lent to the RDP
//
// Drawing a frame queues commands that the RDP runs later: it reads the
// picture's Y plane whenever it gets to them, after the CPU has moved on. So
// a drawn picture stays referenced (video_frame_ref) from when its blit is
// queued until the RDP has finished that frame; the decoder reuses it only
// once nobody references it. The RDP says it has finished with the callback
// of the full sync that ends the frame (rdpq_detach_cb, rdpq.c's RDP
// interrupt). That runs under interrupt, so it only shows the frame and
// counts it as drawn; the main loop drops the references (rdp_take_back),
// never the interrupt.

#define RDP_LENT_MAX    4       // frames in flight: one per framebuffer is plenty

static struct {
    video_t *video;
    video_frame_t frame;
    uint32_t frame_no;          // the frame it was drawn in
} rdp_lent[RDP_LENT_MAX];
static int rdp_num_lent;
static uint32_t rdp_frames_sent;            // frames queued for the RDP
static volatile uint32_t rdp_frames_drawn;  // ...and finished (under interrupt)
static uint32_t rdp_lent_total, rdp_back_total;

// The full sync's callback, under interrupt: what rdpq_detach_show does,
// plus counting the frame.
static void rdp_frame_drawn(void *disp) {
    display_show((surface_t *)disp);
    rdp_frames_drawn++;
}

// The picture is read by the RDP in frame frame_no.
static void rdp_lend(video_t *video, const video_frame_t *frame, uint32_t frame_no) {
    assertf(rdp_num_lent < RDP_LENT_MAX, "player: more than %d pictures lent to the RDP", RDP_LENT_MAX);
    video_frame_ref(video, frame);
    rdp_lent[rdp_num_lent++] = (typeof(rdp_lent[0])){ video, *frame, frame_no };
    rdp_lent_total++;
}

// Drop the references of the pictures whose frames the RDP has finished.
static void rdp_take_back(void) {
    uint32_t drawn = rdp_frames_drawn;
    int kept = 0;
    for (int i = 0; i < rdp_num_lent; i++) {
        if ((int32_t)(drawn - rdp_lent[i].frame_no) >= 0) {
            video_frame_unref(rdp_lent[i].video, &rdp_lent[i].frame);
            rdp_back_total++;
        } else {
            rdp_lent[kept++] = rdp_lent[i];
        }
    }
    rdp_num_lent = kept;
}

// "dir/clip.m1v" -> "dir/clip.wav64" (the media pipeline writes them in pairs).
static void audio_filename(char *dst, size_t size, const char *video_fn) {
    const char *ext = strrchr(video_fn, '.');
    assertf(ext, "video filename has no extension: %s", video_fn);
    size_t base_len = ext - video_fn;
    assertf(base_len + sizeof(".wav64") <= size, "video filename too long: %s", video_fn);
    memcpy(dst, video_fn, base_len);
    strcpy(dst + base_len, ".wav64");
}

// Cache memory for a stream of n slots (hi_stream.h).
static uint8_t *slots_alloc(int n) {
    uint8_t *m = memalign(HI_STREAM_SLOTS_ALIGN, HI_STREAM_SLOTS_SIZE(n));
    assertf(m, "player: out of memory for a stream's %d slots", n);
    return m;
}

static void player_open(player_t *p, const char *video_fn) {
    *p = (player_t){0};

    // Our clips are MPEG-1 (scripts/encode-media.sh), so the codec is fixed.
    p->video_slots = slots_alloc(PLAYER_VIDEO_SLOTS);
    video_reader_t video_reader = hi_stream_video_reader(video_fn,
        &(hi_stream_parms_t){ .slots = p->video_slots, .num_slots = PLAYER_VIDEO_SLOTS,
                              .byte_rate = PLAYER_VIDEO_BYTE_RATE });
    p->video = video_open_reader(&mpeg1_codec, &video_reader,
        &(video_parms_t){ .buffered_pics = PLAYER_BUFFERED_PICS });
    video_set_loop(p->video, true);
    video_info_t info = video_get_info(p->video);

    bool vi_16bpp = display_get_bitdepth() == 2;

    yuv_init();
    // Pixel for pixel: the 224x224 picture is centered on the 320x240 screen
    // with a black border (48 px left and right, 8 px top and bottom), not
    // scaled up to 240x240. Scaling would filter pictures that already lost
    // resolution when they were encoded for the N64. 320x240 has square
    // pixels on a 4:3 screen, so the picture stays square.
    p->yuv = yuv_blitter_new_fmv(
        info.width, info.height,
        display_get_width(), display_get_height(),
        &(yuv_fmv_parms_t){
            .cs = &info.colorspace,
            .zoom = YUV_ZOOM_NONE,
            .enable_dithering = vi_16bpp, // YUV blitter will dither in 16bpp mode
        }
    );

    // Engage the fps limiter to ensure proper video pacing.
    display_set_fps_limit(info.framerate);

    char audio_fn[256];
    audio_filename(audio_fn, sizeof(audio_fn), video_fn);
    p->audio_slots = slots_alloc(PLAYER_AUDIO_SLOTS);
    wav64_reader_t audio_reader = hi_stream_wav64_reader(audio_fn,
        &(hi_stream_parms_t){ .slots = p->audio_slots, .num_slots = PLAYER_AUDIO_SLOTS,
                              .byte_rate = PLAYER_AUDIO_BYTE_RATE });
    p->audio = wav64_load_reader(&audio_reader, audio_fn, NULL);
    av_log_init(PLAYER_AUDIO_CH, info.framerate, p->audio->wave.frequency);

    // The audio doesn't start here: it starts when frame 0 is shown.
    p->vsync = video_sync_create(p->video, NULL);
}

static void player_close(player_t *p) {
    rspq_wait();
    rdp_take_back();        // the RDP is idle: every lent picture comes back
    assertf(rdp_num_lent == 0, "player: %d pictures still lent to the RDP", rdp_num_lent);
    debugf("rdp: %lu pictures lent, %lu taken back\n", rdp_lent_total, rdp_back_total);

    mixer_ch_stop(PLAYER_AUDIO_CH);
    wav64_close(p->audio);

    yuv_blitter_free(&p->yuv);
    yuv_close();

    video_sync_destroy(p->vsync);
    video_close(p->video);

    // Their streams are closed now (wav64_close and video_close close their
    // readers), so the cache memory can go.
    free(p->audio_slots);
    free(p->video_slots);

    display_set_fps_limit(0);
}

// Step 1 (frame 0 only). Returns false once the clip has played
// PLAYER_LOOPS times.
static bool player_pass_start(player_t *p) {
    if (p->passes > 0) {
        frame_log_loop(p->last_index);
        mem_probe("playing");
    }
    if (p->passes == PLAYER_LOOPS) {
        return false;
    }
    p->passes++;
    return true;
}

// Step 2. Returns true if this frame should be dropped (not shown).
static bool player_sync(player_t *p, const video_frame_t *frame) {
    // Frame 0 is always shown: showing it is what starts the audio clock.
    if (frame->index == 0 || !mixer_ch_playing(PLAYER_AUDIO_CH)) {
        return false;
    }

    double master_time_sec = mixer_ch_get_pos(PLAYER_AUDIO_CH) / (double)p->audio->wave.frequency;
    video_sync_action_t a = video_sync_step(p->vsync, master_time_sec, frame->index);

    // SEEK_AND_RENDER (way behind) would need video_seek, which libdragon's
    // MPEG-1 codec doesn't implement; such a frame is just shown.
    if (a.kind == VIDEO_SYNC_SKIP_NEXT) {
        frame_log_skip(frame->index);
        return true;
    }
    return false;
}

// Keep the audio buffers full (timed as FB_AUDIO). With every buffer already
// queued there's nothing to mix, so the mixer isn't called (it would return
// at once) and the time isn't audio time. Every call that can mix is
// bracketed for the A/V log.
static void player_mix(void) {
    fb_phase_t old = frame_budget_enter(FB_AUDIO);
    if (audio_get_queued_buffers() < audio_get_num_buffers()) {
        av_log_mix_begin();
        mixer_try_play();
        av_log_mix_end();
    } else {
        frame_budget_relabel(old);      // every buffer queued: nothing to mix
    }
    frame_budget_enter(old);
}

// Decode a step ahead into the codec's picture queue (timed as FB_AHEAD).
// False when there's nothing to decode: the queue is full.
static bool player_decode_ahead(player_t *p) {
    fb_phase_t old = frame_budget_enter(FB_AHEAD);
    rdp_take_back();        // pictures the RDP has finished are free again
    bool decoded = video_poll(p->video);
    if (!decoded) {
        frame_budget_relabel(old);      // no work: not decoding time
    }
    frame_budget_enter(old);
    return decoded;
}

// One transfer for the stream with the least runway (timed as FB_LOAD).
// False when no stream needs anything.
static bool player_load(void) {
    fb_phase_t old = frame_budget_enter(FB_LOAD);
    bool loaded = hi_loader_poll();
    if (!loaded) {
        frame_budget_relabel(old);      // no work: not loading time
    }
    frame_budget_enter(old);
    return loaded;
}

// Step 3. Show a frame. Frame 0 starts the audio.
static void player_present(player_t *p, video_frame_t *frame) {
    // Wait for a free framebuffer. Meanwhile, decode ahead and load: both,
    // every time round (|, not ||), so neither starves the other. When
    // neither has anything to do, keep waiting without blocking, so the pump
    // (the mixer, the loader) keeps running: that time is the loop's free
    // time (FB_IDLE).
    surface_t *disp = display_try_get();
    while (disp == NULL) {
        bool busy = player_decode_ahead(p) | player_load();
        if (!busy) {
            frame_budget_enter(FB_IDLE);
            player_mix();
        }
        disp = display_try_get();
    }

    frame_budget_enter(FB_BLIT);
    rdpq_attach(disp, NULL);
    // The blit first has the RSP interleave the picture's U and V planes into
    // libdragon's one U/V buffer (yuv.c, internal_buffer), which the RDP reads
    // while drawing. Reusing it every frame is safe only because there are two
    // framebuffers: the next frame can't start until this one has been shown,
    // and with rdpq_detach_cb that's after the RDP finished drawing it. Two
    // pictures in one frame (a flip) would need a U/V buffer each (DESIGN,
    // the Vine story, open question 4).
    yuv_blitter_run(&p->yuv, &frame->yuv);
    rdp_lend(p->video, frame, ++rdp_frames_sent);
    rdpq_detach_cb(rdp_frame_drawn, disp);
    av_log_drawn(frame->index, disp);
    frame_budget_enter(FB_OTHER);
    frame_log_show(frame->index);

    if (frame->index == 0) {
        frame_budget_enter(FB_AUDIO);
        av_log_mix_begin();
        mixer_ch_stop(PLAYER_AUDIO_CH);
        mixer_ch_play(PLAYER_AUDIO_CH, &p->audio->wave);
        av_log_mix_end();
        video_sync_reset(p->vsync, 0);
        frame_budget_enter(FB_OTHER);
    }
    frame_budget_frame();
}

void hi_video_play(const char *video_fn)
{
    player_t p;
    player_open(&p, video_fn);
    mem_probe("clip open");

    frame_budget_start();
    while (true) {
        // Every frame, whatever happens in the wait below: keep the audio
        // buffers full, and give the loader a turn.
        player_mix();
        player_load();
        rdp_take_back();

        // Step 1. If the reader has no data yet, keep the current frame on
        // screen and the audio going, and let the loader bring the data in:
        // nothing else will. The video loops, so it never ends.
        video_frame_t frame;
        video_status_t st;
        frame_budget_enter(FB_NEXT);
        while ((st = video_next_frame(p.video, &frame)) == VIDEO_NEED_DATA) {
            player_mix();
            player_load();
            rdp_take_back();
        }
        frame_budget_enter(FB_OTHER);
        assertf(st == VIDEO_FRAME, "looping video ended");

        if (frame.index == 0 && !player_pass_start(&p)) {
            break;
        }
        p.last_index = frame.index;

        bool drop = player_sync(&p, &frame);

        player_mix();

        if (!drop) {
            player_present(&p, &frame);
        }
    }

    player_close(&p);
    mem_probe("clip closed");
}
