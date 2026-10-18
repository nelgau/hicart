#include <libdragon.h>

#include "player.h"
#include "vine.h"
#include "renderer.h"
#include "speaker.h"
#include "hi_stream.h"
#include "frame_budget.h"
#include "frame_log.h"
#include "av_log.h"
#include "mem_probe.h"
#include "picture_hash.h"

// ---------------------------------------------------------------------------
// The player: the loop that plays one Vine (src/vine.c), drawing its
// pictures with the renderer (src/renderer.c) and playing its sound on the
// speaker (src/speaker.c). DESIGN, "The Vine: the story"; this is step 2:
// today's behavior in that shape.
//
// One frame:
//
//   pump               keep the audio buffers full, give the loader a turn,
//                      take back the pictures the RDP has finished.
//   take_picture       must: the next picture to show. vine_advance takes
//                      it, and lets go of pictures that are already late by
//                      the speaker's time; until one is decoded, pump.
//   wait_for_framebuffer
//                      may: until a framebuffer is free, decode ahead and
//                      load; when neither has work, that's free time.
//   draw               the renderer blits it and shows it once drawn.
//   restart_sound      frame 0 starts the sound over, every pass: frame 0
//                      and the first sample begin together (today's rule;
//                      it goes away when the sound loops by itself).
//
// The helpers below are those steps with the instrumentation around them:
// the frame budget (frame_budget.h) and the frame log (frame_log.h), which
// are the loop's, not the Vine's (the Vine logs only a skipped picture).
// ---------------------------------------------------------------------------

// How many times the clip plays before hi_video_play() returns.
// scripts/ares-test.sh and the frame-log baselines assume 10.
#define PLAYER_LOOPS            10

// Keep the audio buffers full (timed as FB_AUDIO). With every buffer already
// queued there's nothing to mix, and that time isn't audio time.
static void mix(void) {
    fb_phase_t old = frame_budget_enter(FB_AUDIO);
    if (!speaker_mix()) {
        frame_budget_relabel(old);      // every buffer queued: nothing to mix
    }
    frame_budget_enter(old);
}

// One transfer for the stream with the least runway (timed as FB_LOAD).
// False when no stream needs anything.
static bool load(void) {
    fb_phase_t old = frame_budget_enter(FB_LOAD);
    bool loaded = hi_loader_poll();
    if (!loaded) {
        frame_budget_relabel(old);      // no work: not loading time
    }
    frame_budget_enter(old);
    return loaded;
}

// Decode a step ahead (timed as FB_AHEAD), with the pictures the RDP has
// finished free again first. False when there's nothing to decode: the
// queue is full.
static bool work(vine_t *v) {
    fb_phase_t old = frame_budget_enter(FB_AHEAD);
    renderer_take_back();
    bool decoded = vine_work(v);
    if (!decoded) {
        frame_budget_relabel(old);      // no work: not decoding time
    }
    frame_budget_enter(old);
    return decoded;
}

static void pump(void) {
    mix();
    load();
    renderer_take_back();
}

// Must: the next picture to show (timed as FB_NEXT). If none is decoded yet,
// keep the current one on screen and the sound going, and let the loader
// bring the data in: nothing else will.
static void take_picture(vine_t *v) {
    frame_budget_enter(FB_NEXT);
    while (!vine_advance(v, speaker_time())) {
        pump();
    }
    frame_budget_enter(FB_OTHER);
}

// May: wait for a free framebuffer. Meanwhile, decode ahead and load: both,
// every time round (|, not ||), so neither starves the other. When neither
// has anything to do, keep waiting without blocking, so the mixer and the
// loader keep running: that time is the loop's free time (FB_IDLE).
static surface_t *wait_for_framebuffer(vine_t *v) {
    surface_t *fb = renderer_framebuffer();
    while (fb == NULL) {
        bool busy = work(v) | load();
        if (!busy) {
            frame_budget_enter(FB_IDLE);
            mix();
        }
        fb = renderer_framebuffer();
    }
    return fb;
}

static void draw(surface_t *fb, const video_frame_t *picture) {
    frame_budget_enter(FB_BLIT);
    renderer_draw(fb, picture);
    frame_budget_enter(FB_OTHER);
    frame_log_show(picture->index);
}

static void restart_sound(vine_t *v) {
    frame_budget_enter(FB_AUDIO);
    speaker_play(vine_sound(v));
    vine_start(v);
    frame_budget_enter(FB_OTHER);
}

// The passes: frame 0 starts one. Returns false once the clip has played
// PLAYER_LOOPS times. last_index is the picture shown before frame 0, for
// the frame log's loop marker.
static bool start_pass(int *passes, int last_index) {
    if (*passes > 0) {
        frame_log_loop(last_index);
        mem_probe("playing");
    }
    if (*passes == PLAYER_LOOPS) {
        return false;
    }
    (*passes)++;
    return true;
}

// Pre-roll: before its clock starts, make the Vine ready (vine_ready): its
// first pictures decoded and waiting, the beginning of its sound cached.
// Nothing is on screen and no sound plays yet. Then frame 0 goes up with
// frames 1.. already behind it, instead of them being decoded in a race
// with the clock just started (DESIGN item 4).
static void pre_roll(vine_t *v) {
    while (!vine_ready(v)) {
        pump();
        work(v);
    }
}

void hi_video_play(const char *clip)
{
    uint32_t t_open = TICKS_READ();
    vine_deck_t deck;
    vine_deck_alloc(&deck);
    vine_t vine, *v = &vine;
    vine_open(v, &deck, clip);
    video_info_t info = vine_info(v);
    renderer_open(&info);
    av_log_init(SPEAKER_MIXER_CH, info.framerate, vine_sound(v)->wave.frequency);
    mem_probe("clip open");

    pre_roll(v);
    uint32_t t_ready = TICKS_READ();

    int passes = 0, last_index = 0;
    bool first = true;
    frame_budget_start();
    while (true) {
        pump();
        take_picture(v);                                // must
        int index = vine_head(v)->index;
        if (index == 0 && !start_pass(&passes, last_index)) {
            break;                                      // ten passes played
        }
        last_index = index;
        mix();
        surface_t *fb = wait_for_framebuffer(v);        // may
        draw(fb, vine_head(v));
        if (index == 0) {
            restart_sound(v);
        }
        if (first) {
            debugf("pre-roll: ready %.1f ms after open, frame 0 drawn %.1f ms after open\n",
                TICKS_TO_US(t_ready - t_open) / 1000.0, TICKS_TO_US(TICKS_READ() - t_open) / 1000.0);
            first = false;
        }
        frame_budget_frame();
    }

    renderer_close();       // every picture back from the RDP first
    picture_hash_finish();  // (an instrument: HI_PICTURE_HASH builds only)
    speaker_stop();
    vine_close(v);
    vine_deck_free(&deck);
    mem_probe("clip closed");
}
