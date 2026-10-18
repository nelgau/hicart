#include <libdragon.h>

#include "core/player.h"
#include "core/vine.h"
#include "core/renderer.h"
#include "core/speaker.h"
#include "sd/hi_stream.h"
#include "logging/frame_budget.h"
#include "logging/frame_log.h"
#include "logging/av_log.h"
#include "logging/mem_probe.h"
#include "logging/frame_hash.h"

// ---------------------------------------------------------------------------
// The player: the loop that plays one Vine (src/core/vine.c), drawing its
// frames with the renderer (src/core/renderer.c) and playing its audio on the
// speaker (src/core/speaker.c). DESIGN, "The Vine: the story"; this is step 4:
// the Vine's clock is its audio, as heard.
//
//   pre_roll           make the Vine ready: its first frames decoded, the
//                      beginning of its audio cached. Nothing on screen yet.
//   start              play its audio (it loops by itself, never restarted)
//                      and start its clock. Frame 0 is due when the audio's
//                      first sample comes out, a little later.
//
// Then, turn after turn:
//
//   pump               keep the audio buffers full, release the frames
//                      the RDP has finished.
//   advance            is a newer frame due, by how far the audio is mixed,
//                      how long until that's heard and how long until a
//                      frame drawn now appears? (vine_advance; never waits.)
//   draw               if so: a framebuffer, the frame into it, shown once
//                      the RDP has drawn it.
//   spare              if not: one step of spare-time work, decoding ahead
//                      and loading (both, every time, so neither starves the
//                      other; decoding first, since that's what's needed when
//                      the decoder is behind), or nothing: free time.
//
// The helpers below are those steps with the instrumentation around them:
// the frame budget (frame_budget.h) and the frame log (frame_log.h), which
// are the loop's, not the Vine's (the Vine logs only a frame it let go).
// ---------------------------------------------------------------------------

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

// Decode a step ahead (timed as FB_AHEAD), with the frames the RDP has
// finished free again first. False when there's nothing to decode: the
// queue is full.
static bool work(vine_t *v) {
    fb_phase_t old = frame_budget_enter(FB_AHEAD);
    renderer_release_drawn();
    bool decoded = vine_work(v);
    if (!decoded) {
        frame_budget_relabel(old);      // no work: not decoding time
    }
    frame_budget_enter(old);
    return decoded;
}

static void pump(void) {
    mix();
    renderer_release_drawn();
}

// Is a newer frame due (timed as FB_NEXT)? Asking costs a few register
// reads; when the answer is no, that's not time spent getting frames.
//
// The Vine is handed three things read together: where the mixer has
// written the audio (speaker_mixed), how long until a sample mixed now is
// heard (audio_get_output_latency), and how long until a frame obtained
// next appears (display_get_output_latency: the next vblank that can show
// one, plus one for each frame queued ahead of it). The mixed position only
// moves in speaker_mix, on this thread, so it and the audio latency read
// now describe the same moment. They're read here, before the framebuffer
// is obtained (framebuffer, below), as libdragon requires of the display's. There's no allowance for drawing: the RDP
// takes about 1.4 ms of a field, so only a frame drawn in the last ms or two
// before a vblank appears a field later than it says.
static bool advance(vine_t *v) {
    fb_phase_t old = frame_budget_enter(FB_NEXT);
    bool due = vine_advance(v, speaker_mixed(), audio_get_output_latency(), display_get_output_latency());
    if (!due) {
        frame_budget_relabel(old);
    }
    frame_budget_enter(old);
    return due;
}

// Spare time: decode ahead and load, both, every time round (|, not ||), so
// neither starves the other. When neither has anything to do, that's the
// loop's free time (FB_IDLE) until there's work again.
static void spare(vine_t *v) {
    bool busy = work(v) | load();
    if (!busy) {
        frame_budget_enter(FB_IDLE);
    }
}

// A free framebuffer. Normally there is one at once (the frame before
// went up at least a vblank ago); meanwhile, spare time.
static surface_t *framebuffer(vine_t *v) {
    surface_t *fb;
    while ((fb = renderer_framebuffer()) == NULL) {
        spare(v);
        mix();
    }
    return fb;
}

static void draw(surface_t *fb, const video_frame_t *frame) {
    frame_budget_enter(FB_BLIT);
    renderer_draw(fb, frame);
    frame_budget_enter(FB_OTHER);
    frame_log_show(frame->index);
}

static void start(vine_t *v) {
    frame_budget_enter(FB_AUDIO);
    speaker_play(vine_audio(v));
    vine_start(v);
    frame_budget_enter(FB_OTHER);
}

// The passes: the test harness's, not the player's (the product plays
// PLAYER_FOREVER). A pass starts when the frame to draw is a pass ahead of
// the one before (its pass bit flipped: usually frame 0, or the one after it
// if frame 0 was let go). Returns false once the clip has played `passes`
// times. With PLAYER_FOREVER it never does and nothing is counted, so the
// frame log gets no loop markers (the product prints no summary).
// last_index is the frame shown before, for the frame log's loop marker.
static bool start_pass(int *played, int passes, int last_index) {
    if (passes == PLAYER_FOREVER) {
        return true;
    }
    if (*played > 0) {
        frame_log_loop(last_index);
        mem_probe("playing");
    }
    if (*played == passes) {
        return false;
    }
    (*played)++;
    return true;
}

// Pre-roll: before its clock starts, make the Vine ready (vine_ready): its
// first frames decoded and waiting, the beginning of its audio cached.
// Nothing is on screen and no audio plays yet. Then frame 0 goes up with
// frames 1.. already behind it, instead of them being decoded in a race
// with the clock just started (DESIGN item 4).
static void pre_roll(vine_t *v) {
    while (!vine_ready(v)) {
        pump();
        spare(v);
    }
}

void hi_video_play(const char *clip, int passes)
{
    uint32_t t_open = TICKS_READ();
    vine_deck_t deck;
    vine_deck_alloc(&deck);
    vine_t vine, *v = &vine;
    vine_open(v, &deck, clip);
    video_info_t info = vine_info(v);
    renderer_open(&info);
    waveform_t *wave = &vine_audio(v)->wave;
    av_log_init(SPEAKER_MIXER_CH, info.framerate, wave->frequency, wave->loop_len);
    mem_probe("clip open");

    pre_roll(v);
    uint32_t t_ready = TICKS_READ();
    start(v);
    frame_budget_start();

    int played = 0, last_index = 0;
    bool pass = false, first = true;
    while (true) {
        pump();
        if (!advance(v)) {
            spare(v);
            continue;
        }
        // A newer frame is due: draw it (after the harness's count).
        bool frame_pass = vine_current_pass(v);
        if (first || frame_pass != pass) {
            if (!start_pass(&played, passes, last_index)) {
                break;                                  // every pass played
            }
            pass = frame_pass;
        }
        last_index = vine_current_frame(v)->index;
        draw(framebuffer(v), vine_current_frame(v));
        if (first) {
            debugf("pre-roll: ready %.1f ms after open, frame 0 drawn %.1f ms after open\n",
                TICKS_TO_US(t_ready - t_open) / 1000.0, TICKS_TO_US(TICKS_READ() - t_open) / 1000.0);
            first = false;
        }
        frame_budget_frame();
    }

    renderer_close();       // every frame back from the RDP first
    frame_hash_finish();    // (an instrument: HI_FRAME_HASH builds only)
    speaker_stop();
    vine_close(v);
    vine_deck_free(&deck);
    mem_probe("clip closed");
}
