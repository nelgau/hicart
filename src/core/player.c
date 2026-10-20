#include <libdragon.h>

#include "core/player.h"
#include "core/vine.h"
#include "core/renderer.h"
#include "core/speaker.h"
#include "core/media.h"
#include "stream/hi_stream.h"
#include "io/io.h"

#include "logging/frame_budget.h"
#include "logging/frame_log.h"
#include "logging/av_log.h"
#include "logging/mem_probe.h"
#include "logging/frame_hash.h"

// The player plays one Vine: its frames through the renderer, its audio
// through the speaker, with the audio as the clock (DESIGN, "The Vine: the
// story").
//
// It opens the Vine and makes it active; the Vine does the rest by itself
// (DESIGN, "A Vine's life"): it warms its streams, opens its codecs,
// pre-rolls, and starts. The loop only connects: after the Vine's step, the
// speaker follows its state (update_speaker). Turn after
// turn, while the Vine plays, the loop asks it whether a newer frame is due
// by the time a frame drawn now would appear. If one is, it asks its caller
// what to do next (on_frame, player.h) and draws it, unless told to stop or
// to start over (then the Vine starts over, by itself again). Otherwise the
// turn is spare time: the Vine's step and loading from the card. The turn is
// the same whatever the Vine's state: one that isn't playing never has a
// newer frame due, so its turns are all spare time.
//
// The logging stays out of the steps' way. Each step is followed by one
// line for the frame budget (where the loop's time goes, frame_budget.h);
// the other logs (the frame log, the A/V log, memory) each get a line of
// their own where something happens.

// The speaker plays the Vine's audio while the Vine plays, and stops when it
// doesn't (DESIGN, "A Vine's life": the loop connects; it doesn't decide).
// Checked right after whatever can change that: the Vine's step, and a
// restart. The audio starts from its first sample, on the sample the Vine's
// sync chose: heard just before the vblank frame 0 appears at (DESIGN,
// "Choosing the start"), with the latencies read here, together. In the
// turn the Vine's clock started, the logs mark the moment: the frame log's
// "ready", the clip's numbers for the A/V log, and the memory.
static void update_speaker(vine_t *v)
{
    bool playing = vine_state(v) == VINE_PLAYING;
    if (playing && speaker_playing() != vine_audio(v)) {
        frame_log_ready();
        waveform_t *wave = &vine_audio(v)->wave;
        av_log_clip(vine_info(v).framerate, wave->frequency, wave->loop_len);
        mem_probe("clip open");
        double wait = vine_audio_wait(v, audio_get_output_latency(), display_get_output_latency(),
            1.0 / display_get_refresh_rate());
        speaker_play(vine_audio(v), wait);
    } else if (!playing && speaker_playing() != NULL) {
        speaker_stop();
    }
}

// Spare time: one step of the I/O, then the Vine's step (decoding ahead, or
// whatever its state needs: vine_work). Both, every time, so neither starves
// the other. The I/O first: a read that lands is in its stream for the
// Vine's step, and the card gets its next job before the Vine decodes, so it
// works while the CPU does. The frames the RDP has finished drawing are
// released first, so the decoder can reuse them.
static void spare_time(vine_t *v)
{
    renderer_release_drawn();
    bool loaded = io_poll();
    frame_budget_step(FB_LOAD, loaded);

    bool worked = vine_work(v);
    update_speaker(v);
    frame_budget_step(FB_AHEAD, worked);

    if (!worked && !loaded) {
        frame_budget_idle();
    }
}

void player_play(const char *clip, player_on_frame_t on_frame, void *ctx)
{
    // The renderer, for every clip's frames, and the A/V log, watching the
    // speaker's channel. They're the player's, not a clip's: the frame log's
    // clock for the clip's open starts after them.
    renderer_open(HI_MEDIA_WIDTH, HI_MEDIA_HEIGHT, &HI_MEDIA_COLORSPACE);
    av_log_init(SPEAKER_MIXER_CH);

    frame_log_opening();

    // Open the clip as a Vine, in a deck of its own, and make it active: it
    // gets itself ready, and starts. The frame budget counts from here, its
    // pre-roll included, as it always counted a restart's.
    vine_deck_t deck;
    vine_deck_alloc(&deck);
    vine_t vine;
    vine_t *playing = &vine;            // the Vine on screen and on the speaker
    vine_open(playing, &deck, clip);
    vine_set_active(playing, true);

    frame_budget_start();

    player_next_t next = PLAYER_KEEP_PLAYING;
    while (next != PLAYER_STOP) {
        // Keep the audio buffers full (of silence, until the Vine plays).
        bool did_mix = speaker_mix();
        frame_budget_step(FB_AUDIO, did_mix);

        // Is a newer frame due? The Vine is told three things read at the
        // same moment: how far the mixer has written the audio, how long
        // until a sample mixed now is heard, and how long until a frame
        // obtained now appears. They're read before a framebuffer is
        // obtained, as libdragon requires of the display's latency. There's
        // no allowance for drawing: a frame drawn in the last ms or two
        // before a vblank appears a vblank later than the Vine was told.
        double mixed = speaker_mixed();
        double audio_latency = audio_get_output_latency();
        double video_latency = display_get_output_latency();
        bool due = vine_advance(playing, mixed, audio_latency, video_latency);
        frame_budget_step(FB_NEXT, due);

        if (!due) {
            spare_time(playing);
            continue;
        }

        // A newer frame is due. Before drawing it, ask the caller what to do
        // next, telling it which frame this is and whether it begins a pass.
        const video_frame_t *frame = vine_current_frame(playing);
        player_event_t event = { .frame_index = frame->index, .kinds = 0 };
        if (vine_current_begins_pass(playing)) {
            event.kinds |= PLAYER_PASS_BEGAN;
        }
        next = on_frame(ctx, event);

        switch (next) {
        case PLAYER_KEEP_PLAYING: {
            // Draw it, in a free framebuffer. Usually one is free at once
            // (the frame before went up at least a vblank ago); until one
            // is, spare time, keeping the audio mixed.
            surface_t *fb = renderer_framebuffer();
            while (fb == NULL) {
                spare_time(playing);
                did_mix = speaker_mix();
                frame_budget_step(FB_AUDIO, did_mix);
                fb = renderer_framebuffer();
            }
            renderer_draw(fb, frame);

            frame_budget_drawn();
            frame_log_show(frame->index);
            break;
        }

        case PLAYER_RESTART:
            // Start over from the first frame: the Vine stops and goes back
            // to its start, and the speaker follows; the Vine starts again by
            // itself once it's pre-rolled. The frame on screen stays up
            // meanwhile.
            vine_restart(playing);
            update_speaker(playing);

            frame_log_restart();
            av_log_restart();
            break;

        case PLAYER_STOP:
            // The frame isn't drawn: the loop ends (its condition), and the
            // clip closes.
            break;
        }
    }

    // Close. The renderer goes first: it waits for the RDP and releases every
    // frame lent to it. The frame hash hashes its last frames while their
    // decoder is still open.
    renderer_close();
    frame_hash_finish();
    speaker_stop();
    vine_close(playing);
    vine_deck_free(&deck);

    mem_probe("clip closed");
}
