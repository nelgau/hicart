#include <stdio.h>
#include <libdragon.h>

#include <n64sys.h>
#include <video.h>
#include <video_sync.h>
#include <yuv.h>
#include <display.h>
#include <vi.h>
#include <wav64.h>
#include <mixer.h>
#include <graphics.h>
#include <rdpq.h>
#include <rdpq_attach.h>

#include "sdhi.h"
#include "frame_log.h"

#ifdef HI_FAKE_SD
#include "sd_fake.h"
#endif

void hi_video_play(const char *video_fn);

// Where the media lives. The fake-SD emulator build (-DHI_FAKE_SD) reads it
// through FatFs and the SD card driver, from a simulated card (src/sd_fake.c).
#ifdef HI_FAKE_SD
#define HI_MEDIA_PREFIX "sdhi:/"
#else
#define HI_MEDIA_PREFIX "rom:/"
#endif

// Maximum target audio frequency.
//
// Needs to be 48 kHz if Opus audio compression is used.
// In this example, we are using VADPCM audio compression
// which means we can use the real frequency of the audio track.
#define AUDIO_HZ 32000.0f

int main(void)
{
    debug_init_emulog();
    debug_init_usblog();

    dfs_init(DFS_DEFAULT_LOCATION);
    sdhi_init();

    rdpq_init();
    yuv_init();
    joypad_init();

    audio_init(AUDIO_HZ, 4);
    mixer_init(8);

    video_register_codec(&mpeg1_codec);
    video_register_codec(&h264_codec);

    display_init(RESOLUTION_320x240, DEPTH_32_BPP, 2, GAMMA_NONE, FILTERS_RESAMPLE);

    frame_log_init();

    hi_video_play(HI_MEDIA_PREFIX "2013-06-21.huXPjbKqlra.m1v");

    display_close();

    console_init();

    frame_log_print_summary();

#ifdef HI_FAKE_SD
    sd_fake_report();
#endif

    // End marker for scripts/ares-test.sh: everything above is the summary.
    printf("DONE\n");
}

// ---------------------------------------------------------------------------
// Player: one clip (video + its audio), played in a loop.
//
// Each pass of the loop is:
//
//   1. player_sync     audio is the clock; the sync controller decides
//                      whether this frame is skipped (behind) or the video
//                      jumps (way behind).
//   2. advance         video_next_frame() moves to the next frame; at the end
//                      of the clip, player_loop_point restarts video and
//                      audio together (or stops after PLAYER_LOOPS).
//   3. player_present  wait for a free framebuffer (decoding ahead while we
//                      wait), blit the frame, show it.
//
// mixer_try_play() runs around these steps to keep the audio buffers full.
// Where data comes from (ROM, or SD through FatFs) is hidden in video_open()
// and wav64_load(); that's the boundary the streaming work will replace.
// ---------------------------------------------------------------------------

// How many times the clip plays before hi_video_play() returns.
// scripts/ares-test.sh and the frame-log baselines assume 10.
#define PLAYER_LOOPS            10

// Decoded pictures the video codec may queue ahead of display.
#define PLAYER_BUFFERED_PICS    4

// Mixer channel used for the clip's audio.
#define PLAYER_AUDIO_CH         0

typedef struct {
    video_t *video;
    video_sync_t *vsync;
    yuv_blitter_t yuv;
    wav64_t *audio;

    int frame_idx;      // frame of the clip being decoded/shown
    int loop_idx;       // completed passes through the clip
} player_t;

// "dir/clip.m1v" -> "dir/clip.wav64" (the media pipeline writes them in pairs).
static void audio_filename(char *dst, size_t size, const char *video_fn) {
    const char *ext = strrchr(video_fn, '.');
    assertf(ext, "video filename has no extension: %s", video_fn);
    size_t base_len = ext - video_fn;
    assertf(base_len + sizeof(".wav64") <= size, "video filename too long: %s", video_fn);
    memcpy(dst, video_fn, base_len);
    strcpy(dst + base_len, ".wav64");
}

static void player_open(player_t *p, const char *video_fn) {
    *p = (player_t){0};

    p->video = video_open(video_fn, &(video_parms_t){ .buffered_pics = PLAYER_BUFFERED_PICS });
    video_info_t info = video_get_info(p->video);

    bool vi_16bpp = display_get_bitdepth() == 2;

    yuv_init();
    p->yuv = yuv_blitter_new_fmv(
        info.width, info.height,
        display_get_width(), display_get_height(),
        &(yuv_fmv_parms_t){
            .cs = &info.colorspace,
            .video_aspect_ratio = info.aspect_ratio,
            .display_aspect_ratio = vi_get_aspect_ratio(),
            .enable_dithering = vi_16bpp, // YUV blitter will dither in 16bpp mode
        }
    );

    // Engage the fps limiter to ensure proper video pacing.
    display_set_fps_limit(info.framerate);

    char audio_fn[256];
    audio_filename(audio_fn, sizeof(audio_fn), video_fn);
    p->audio = wav64_load(audio_fn, NULL);

    mixer_ch_play(PLAYER_AUDIO_CH, &p->audio->wave);
    p->vsync = video_sync_create(p->video, NULL);
}

static void player_close(player_t *p) {
    rspq_wait();

    mixer_ch_stop(PLAYER_AUDIO_CH);
    wav64_close(p->audio);

    yuv_blitter_free(&p->yuv);
    yuv_close();

    video_sync_destroy(p->vsync);
    video_close(p->video);

    display_set_fps_limit(0);
}

// Step 1. Returns true if this frame should be decoded but not shown.
static bool player_sync(player_t *p) {
    if (!mixer_ch_playing(PLAYER_AUDIO_CH)) {
        return false;
    }

    double master_time_sec = mixer_ch_get_pos(PLAYER_AUDIO_CH) / (double)p->audio->wave.frequency;
    video_sync_action_t a = video_sync_step(p->vsync, master_time_sec, p->frame_idx);

    if (a.kind == VIDEO_SYNC_SKIP_NEXT) {
        frame_log_skip(p->frame_idx);
        return true;
    }

    if (a.kind == VIDEO_SYNC_SEEK_AND_RENDER) {
        // libdragon's MPEG-1 codec implements neither seek nor seekfast, so
        // for our clips video_seek returns -1 and nothing happens here (the
        // .seek files aren't even loaded). Kept for codecs that can seek.
        int new_idx = video_seek(p->video, a.seek_frame);
        if (new_idx >= 0) {
            frame_log_seek(new_idx, p->frame_idx);
            p->frame_idx = new_idx;
        }
    }
    return false;
}

// End of the clip: restart video and audio together. Returns false once the
// clip has played PLAYER_LOOPS times.
static bool player_loop_point(player_t *p) {
    frame_log_loop(p->frame_idx);

    p->frame_idx = 0;
    p->loop_idx++;

    if (p->loop_idx >= PLAYER_LOOPS) {
        return false;
    }

    video_rewind(p->video);
    mixer_ch_stop(PLAYER_AUDIO_CH);
    mixer_ch_play(PLAYER_AUDIO_CH, &p->audio->wave);
    video_sync_reset(p->vsync, p->frame_idx);
    return true;
}

// Step 3. Show the current frame.
static void player_present(player_t *p) {
    // Wait for a free framebuffer. While none is free, keep decoding ahead
    // into the codec's picture queue; once the queue is full, block.
    surface_t *disp = display_try_get();
    while (disp == NULL) {
        if (!video_poll(p->video)) {
            disp = display_get();
            break;
        }
        disp = display_try_get();
    }

    rdpq_attach(disp, NULL);

    yuv_frame_t frame = video_get_frame(p->video);
    yuv_blitter_run(&p->yuv, &frame);

    rdpq_detach_show();
    frame_log_show(p->frame_idx);
}

void hi_video_play(const char *video_fn)
{
    player_t p;
    player_open(&p, video_fn);

    while (true) {
        mixer_try_play();

        bool skip_render = player_sync(&p);

        // Step 2. At the end of the clip, loop (and start the pass over)
        // or stop.
        if (!video_next_frame(p.video)) {
            if (player_loop_point(&p)) {
                continue;
            }
            break;
        }

        mixer_try_play();

        if (!skip_render) {
            player_present(&p);
        }

        p.frame_idx++;
    }

    player_close(&p);
}
