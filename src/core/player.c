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

// The player plays one Vine: its frames through the renderer, its audio
// through the speaker, with the audio as the clock (DESIGN, "The Vine: the
// story").
//
// It opens the Vine and makes it ready before anything plays (pre-roll):
// the first frames decoded, the start of the audio cached. Then it starts
// the audio, which loops by itself from then on, and turn after turn asks
// the Vine whether a newer frame is due by the time a frame drawn now would
// appear. If one is, it draws it. If not, the turn is spare time: decoding
// ahead and loading from the card.
//
// The logging stays out of the steps' way. Each step is followed by one
// line for the frame budget (where the loop's time goes, frame_budget.h);
// the other logs (the frame log, the A/V log, memory) each get a line of
// their own where something happens.

// Spare time: decode a step ahead, then bring in one transfer from the
// card. Both, every time, so neither starves the other; decoding first,
// because that's what's needed when the decoder is behind. The frames the
// RDP has finished drawing are released first, so the decoder can reuse
// them.
static void decode_ahead_and_load(vine_t *v)
{
    renderer_release_drawn();
    bool decoded = vine_work(v);
    frame_budget_step(FB_AHEAD, decoded);

    bool loaded = hi_loader_poll();
    frame_budget_step(FB_LOAD, loaded);

    if (!decoded && !loaded) {
        frame_budget_idle();
    }
}

void player_play(const char *clip, int passes)
{
    frame_log_opening();

    // Open the clip as a Vine, in a deck of its own, and the renderer for
    // frames like its.
    vine_deck_t deck;
    vine_deck_alloc(&deck);
    vine_t vine;
    vine_t *playing = &vine;            // the Vine on screen and on the speaker
    vine_open(playing, &deck, clip);
    video_info_t info = vine_info(playing);
    renderer_open(&info);

    waveform_t *wave = &vine_audio(playing)->wave;
    av_log_init(SPEAKER_MIXER_CH, info.framerate, wave->frequency, wave->loop_len);
    mem_probe("clip open");

    // Pre-roll: decode the first frames and cache the start of the audio
    // before the clock starts, so frame 0 goes up with the frames after it
    // already decoded instead of racing the clock. Nothing plays yet; the
    // speaker keeps the audio buffers full of silence.
    while (!vine_ready(playing)) {
        speaker_mix();
        decode_ahead_and_load(playing);
    }

    frame_log_ready();

    // Start the audio from its first sample. It loops by itself from now
    // on, and the Vine's clock follows how far it has been mixed.
    speaker_play(vine_audio(playing));
    vine_start(playing);

    frame_budget_start();

    // The playback test plays `passes` passes; the product plays forever and
    // counts nothing.
    int passes_begun = 0;
    bool pass_bit_before = false;       // the pass bit of the frame drawn before
    int index_before = 0;               // the index of the frame drawn before

    while (true) {
        // Keep the audio buffers full.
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
            decode_ahead_and_load(playing);
            continue;
        }

        // A newer frame is due. In the playback test, it may begin a pass:
        // the first frame does, and so does a frame that is a pass ahead of
        // the frame before it (its pass bit flipped, usually at frame 0).
        if (passes != PLAYER_FOREVER) {
            bool pass_bit = vine_current_pass(playing);
            bool pass_begins = passes_begun == 0 || pass_bit != pass_bit_before;
            bool video_wrapped = pass_begins && passes_begun > 0;
            bool every_pass_played = pass_begins && passes_begun == passes;
            if (pass_begins) {
                passes_begun++;
                pass_bit_before = pass_bit;
            }

            if (video_wrapped) {
                frame_log_loop(index_before);
                mem_probe("playing");
            }

            if (every_pass_played) {
                break;
            }
        }

        // Draw it, in a free framebuffer. Usually one is free at once (the
        // frame before went up at least a vblank ago); until one is, spare
        // time, keeping the audio mixed.
        surface_t *fb = renderer_framebuffer();
        while (fb == NULL) {
            decode_ahead_and_load(playing);
            did_mix = speaker_mix();
            frame_budget_step(FB_AUDIO, did_mix);
            fb = renderer_framebuffer();
        }
        const video_frame_t *frame = vine_current_frame(playing);
        renderer_draw(fb, frame);
        index_before = frame->index;

        frame_budget_drawn();
        frame_log_show(frame->index);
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
