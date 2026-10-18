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
// speaker (src/speaker.c). DESIGN, "The Vine: the story"; this is step 4:
// the Vine's clock is its sound, as heard.
//
//   pre_roll           make the Vine ready: its first pictures decoded, the
//                      beginning of its sound cached. Nothing on screen yet.
//   start              play its sound (it loops by itself, never restarted)
//                      and start its clock. Frame 0 is due when the sound's
//                      first sample comes out, a little later.
//
// Then, turn after turn:
//
//   pump               keep the audio buffers full, take back the pictures
//                      the RDP has finished.
//   advance            is a newer picture due, by how much of the sound has
//                      been heard and when a picture drawn now would appear?
//                      (vine_advance; never waits.)
//   draw               if so: a framebuffer, the picture into it, shown once
//                      the RDP has drawn it.
//   spare              if not: one step of spare-time work, decoding ahead
//                      and loading (both, every time, so neither starves the
//                      other; decoding first, since that's what's needed when
//                      the decoder is behind), or nothing: free time.
//
// The helpers below are those steps with the instrumentation around them:
// the frame budget (frame_budget.h) and the frame log (frame_log.h), which
// are the loop's, not the Vine's (the Vine logs only a picture it let go).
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
    renderer_take_back();
}

// Is a newer picture due (timed as FB_NEXT)? Asking costs a few register
// reads; when the answer is no, that's not time spent getting pictures.
static bool advance(vine_t *v) {
    fb_phase_t old = frame_budget_enter(FB_NEXT);
    bool due = vine_advance(v, speaker_heard(), renderer_lead());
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

// A free framebuffer. Normally there is one at once (the picture before
// went up at least a vblank ago); meanwhile, spare time.
static surface_t *framebuffer(vine_t *v) {
    surface_t *fb;
    while ((fb = renderer_framebuffer()) == NULL) {
        spare(v);
        mix();
    }
    return fb;
}

static void draw(surface_t *fb, const video_frame_t *picture) {
    frame_budget_enter(FB_BLIT);
    renderer_draw(fb, picture);
    frame_budget_enter(FB_OTHER);
    frame_log_show(picture->index);
}

static void start(vine_t *v) {
    frame_budget_enter(FB_AUDIO);
    speaker_play(vine_sound(v));
    vine_start(v);
    frame_budget_enter(FB_OTHER);
}

// The passes: the test harness's, not the player's (a real player never
// stops). A pass starts when the picture to draw is a pass ahead of the one
// before (its pass bit flipped: usually frame 0, or the one after it if
// frame 0 was let go). Returns false once the clip has played PLAYER_LOOPS
// times. last_index is the picture shown before, for the frame log's loop
// marker.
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
        spare(v);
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
    waveform_t *wave = &vine_sound(v)->wave;
    av_log_init(SPEAKER_MIXER_CH, info.framerate, wave->frequency, wave->loop_len);
    mem_probe("clip open");

    pre_roll(v);
    uint32_t t_ready = TICKS_READ();
    start(v);
    frame_budget_start();

    int passes = 0, pass = -1, last_index = 0;
    bool first = true;
    while (true) {
        pump();
        if (!advance(v)) {
            spare(v);
            continue;
        }
        // A newer picture is due: draw it (after the harness's count).
        rule_picture_t place = vine_current_place(v);
        if (place.pass != pass) {
            if (!start_pass(&passes, last_index)) {
                break;                                  // ten passes played
            }
            pass = place.pass;
        }
        last_index = place.index;
        draw(framebuffer(v), vine_current_frame(v));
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
