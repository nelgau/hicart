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

// The player plays one Vine of a feed at a time: its frames through the
// renderer, its audio through the speaker, with the audio as the clock
// (DESIGN, "The Vine: the story"). Its neighbors in the feed, the Vine
// before it and the Vine after it, are in decks of their own, getting ready
// (DESIGN, "The crash cut").
//
// It opens the Vines and makes the current one active; each does the rest by
// itself (DESIGN, "A Vine's life"): it warms its streams, opens its codecs,
// pre-rolls, and the active one starts. The loop only connects. Each turn has four parts
// (DESIGN, "Choosing the start, then the loop's shape"; Nelson):
//
//   the world      is a newer frame due, by the time a frame drawn now would
//                  appear?
//   the outputs    the frame drawn, if a newer one is due, the caller's
//                  overlay over it; the speaker following the Vine, and
//                  the audio mixed
//   work for later spare time, once a turn: loading from the card, and the
//                  Vines' steps
//   the question   the caller says what's next (the callback, player.h):
//                  keep playing, start over, flip, or stop; for the next
//                  turn
//
// The turn is the same whatever the Vine's state: one that isn't playing
// never has a newer frame due, so nothing is drawn.
//
// The logging stays out of the steps' way. Each step is followed by one
// line for the frame budget (where the loop's time goes, frame_budget.h);
// the other logs (the frame log, the A/V log, memory) each get a line of
// their own where something happens.

// The logs mark the moment a Vine's audio starts: the frame log's "ready",
// the clip's numbers for the A/V log, and the memory (taken as the clip
// plays, not as it opens).
static void log_audio_starting(vine_t *v)
{
    frame_log_ready();
    waveform_t *wave = &vine_audio(v)->wave;
    av_log_clip(vine_info(v).framerate, wave->frequency, wave->loop_len);
    mem_probe("clip playing");
}

// --------------------------------------------------------------------------
// The decks
//
// A conveyor of three tapes (DESIGN, "The crash cut"): behind, current and
// ahead hold the feed's Vines at current_position - 1, current_position and
// current_position + 1, round the feed (it wraps: after its last Vine comes
// its first). Made once when the player starts. A flip turns the conveyor
// by one, and the deck that comes round to the far side takes the Vine now
// one beyond. Only the current Vine is active; the other two get themselves
// ready, and wait. The current Vine isn't always playing (VINE_PLAYING):
// just after a flip it's ready, and starts in its own step (vine_work).

typedef struct {
    vine_deck_t memory;
    vine_t vine;
} deck_t;

static struct {
    const char *const *clips;
    int count;
} feed;                             // player_play's
static int current_position;        // where the current Vine is in the feed
static deck_t decks[3];
static deck_t *behind, *current, *ahead;

// The position n Vines along the feed from the current one (n is -1, 0 or
// +1), round its ends: after the last Vine comes the first, and before the
// first, the last.
static int position(int n) {
    int p = current_position + n;
    if (p < 0) {
        return p + feed.count;
    }
    if (p >= feed.count) {
        return p - feed.count;
    }
    return p;
}

// The feed's clip at position p, opened in deck d (warming: it gets itself
// ready from here).
static void load(deck_t *d, int p) {
    vine_open(&d->vine, &d->memory, feed.clips[p]);
}

// The flips: the conveyor turns by one. The Vine that was current stops and
// goes back to its start by itself, ready for a flip back; the one now
// current starts playing once it's ready, usually at once (it got ready
// meanwhile).
// The deck that came round to the far side closes its clip and opens the
// Vine now one beyond, at once (DESIGN, "Decks own the memory").

// To the next Vine: behind <- current <- ahead <- behind.
static void flip_next(void) {
    vine_set_active(&current->vine, false);
    deck_t *came_round = behind;
    behind = current;
    current = ahead;
    ahead = came_round;
    current_position = position(+1);
    vine_close(&ahead->vine);
    load(ahead, position(+1));
    vine_set_active(&current->vine, true);
}

// To the previous Vine: behind -> current -> ahead -> behind.
static void flip_previous(void) {
    vine_set_active(&current->vine, false);
    deck_t *came_round = ahead;
    ahead = current;
    current = behind;
    behind = came_round;
    current_position = position(-1);
    vine_close(&behind->vine);
    load(behind, position(-1));
    vine_set_active(&current->vine, true);
}

// Spare time: one step of the I/O, then a Vine's step (decoding ahead, or
// whatever its state needs: vine_work): the current one's, and only if it
// had nothing to do, the one ahead's, and only if that had nothing to do,
// the one behind's. The current Vine comes first until it's as far ahead as
// it goes (DESIGN, "The crash cut"): a neighbor's step (opening its codecs,
// the first picture of its clip) taken while the current Vine is still
// decoding its first frames made one of them late (NOTES, "the first Vine's
// start"). The I/O first: a read that lands is in its stream for its Vine's
// step, and the card gets its next job before the Vines decode, so it works
// while the CPU does. The frames the RDP has finished drawing are released
// first, so the decoders can reuse them.
static void spare_time(void)
{
    renderer_release_drawn();
    bool loaded = io_poll();
    frame_budget_step(FB_LOAD, loaded);

    // The current Vine's step, and only if it had nothing to do, the one
    // ahead's, and only if that had nothing to do, the one behind's.
    deck_t *const order[] = { current, ahead, behind };
    bool worked = false;
    for (int i = 0; i < 3; i++) {
        worked = vine_work(&order[i]->vine);
        if (worked) {
            break;
        }
    }
    frame_budget_step(FB_AHEAD, worked);

    if (!worked && !loaded) {
        frame_budget_idle();
    }
}

// --------------------------------------------------------------------------
// The loop

void player_fade_sound_out(int duration_ms) {
    speaker_fade_out(duration_ms);
}

void player_play(const player_parms_t *parms)
{
    assertf(parms->count >= 3, "player: a feed of %d; it takes three Vines or more (DESIGN, \"The crash cut\")",
        parms->count);
    assertf(parms->start >= 0 && parms->start < parms->count, "player: start %d in a feed of %d",
        parms->start, parms->count);

    // The renderer, for every clip's frames, and the A/V log, watching the
    // speaker's channel. They're the player's, not a clip's: the frame log's
    // clock for the clip's open starts after them.
    renderer_open(HI_MEDIA_WIDTH, HI_MEDIA_HEIGHT, &HI_MEDIA_COLORSPACE);
    av_log_init(SPEAKER_MIXER_CH);

    frame_log_opening();

    // The decks, made once, and the Vines in them: the one at start, made
    // active (it gets itself ready, and starts), then its neighbors, the one
    // ahead and the one behind (they get themselves ready, and wait). The
    // frame budget counts from here, the pre-roll included, as it always
    // counted a restart's.
    feed.clips = parms->clips;
    feed.count = parms->count;
    current_position = parms->start;
    for (int i = 0; i < 3; i++) {
        vine_deck_alloc(&decks[i].memory);
    }
    current = &decks[0];
    ahead = &decks[1];
    behind = &decks[2];
    load(current, position(0));
    load(ahead, position(+1));
    load(behind, position(-1));
    vine_set_active(&current->vine, true);

    frame_budget_start();

    // Every Vine's audio from full volume: a fade out (player_fade_sound_out)
    // the last time the player played is forgotten.
    speaker_full_volume();

    bool stopped = false;
    while (!stopped) {
        // The world. Is a newer frame due? The Vine is told three things read
        // at the same moment: how far the mixer has written the audio, how
        // long until a sample mixed now is heard, and how long until a frame
        // obtained now appears. They're read before a framebuffer is
        // obtained, as libdragon requires of the display's latency. There's
        // no allowance for drawing: a frame drawn in the last ms or two
        // before a vblank appears a vblank later than the Vine was told.
        double mixed = speaker_mixed();
        double audio_latency = audio_get_output_latency();
        double video_latency = display_get_output_latency();
        bool due = vine_advance(&current->vine, mixed, audio_latency, video_latency);
        frame_budget_step(FB_NEXT, due);

        // The outputs, from the world. The frame first, right after the
        // facts it was judged by, with the caller's overlay over it: in a free
        // framebuffer, usually free at once (the frame before went up at
        // least a vblank ago); until one is, spare time.
        bool ran_spare_time = false;
        if (due) {
            const video_frame_t *frame = vine_current_frame(&current->vine);
            while (!renderer_try_draw(frame, parms->overlay, parms->ctx)) {
                spare_time();
                ran_spare_time = true;
            }
            frame_budget_drawn();
            frame_log_show(frame->index);
        }

        // Then the sound: the speaker plays the Vine's audio while the Vine
        // plays, and stops when it doesn't (DESIGN, "A Vine's life": the loop
        // connects; it doesn't decide). Checked every turn, after whatever
        // could change it: the Vine's own step, in spare time, starts it; a
        // flip or a restart, the last turn's answer, stops its audio. The
        // audio starts from its first sample, on the sample the Vine's sync
        // chose: heard just before the vblank frame 0 appears at (DESIGN,
        // "Choosing the start"), from latencies read here, together, so where
        // in the turn this runs doesn't move the start.
        bool vine_playing = vine_state(&current->vine) == VINE_PLAYING;
        if (vine_playing && speaker_playing() != vine_audio(&current->vine)) {
            log_audio_starting(&current->vine);
            double wait = vine_audio_wait(&current->vine, audio_get_output_latency(),
                display_get_output_latency(), 1.0 / display_get_refresh_rate());
            speaker_play(vine_audio(&current->vine), wait);
        } else if (!vine_playing && speaker_playing() != NULL) {
            speaker_stop();
        }
        // The buffers kept full (of silence, until the Vine plays).
        bool did_mix = speaker_mix();
        frame_budget_step(FB_AUDIO, did_mix);

        // Work for later, once a turn: here, unless the wait for a
        // framebuffer already did it.
        if (!ran_spare_time) {
            spare_time();
        }

        // At the end of the turn, the caller says what's next, told whether
        // a new frame went up in it, which, and whether it began a pass. Its
        // answer changes the world for the next turn: starting over sends a
        // playing Vine back to its start (it starts again by itself once
        // it's pre-rolled), the frame on screen staying up meanwhile; a flip
        // turns the conveyor; stopping ends the loop here. Asked here, after
        // the outputs, nothing it answers can make what was drawn this turn
        // stale (NOTES, 2026-10-23, "the question at the bottom").
        player_event_t event = { .kinds = 0, .frame_index = -1, .position = current_position };
        if (due) {
            event.kinds |= PLAYER_NEW_FRAME;
            event.frame_index = vine_current_frame(&current->vine)->index;
            if (vine_current_begins_pass(&current->vine)) {
                event.kinds |= PLAYER_PASS_BEGAN;
            }
        }
        player_next_t next = parms->callback(parms->ctx, event);
        switch (next) {
        case PLAYER_KEEP_PLAYING:
            break;
        case PLAYER_RESTART:
            if (vine_state(&current->vine) == VINE_PLAYING) {
                vine_restart(&current->vine);
                frame_log_restart();
                av_log_restart();
            }
            break;
        case PLAYER_STOP:
            stopped = true;
            break;
        case PLAYER_FLIP_NEXT:
            flip_next();
            frame_log_restart();
            av_log_restart();
            break;
        case PLAYER_FLIP_PREVIOUS:
            flip_previous();
            frame_log_restart();
            av_log_restart();
            break;
        }
    }

    // Close everything opened above, so the player can be entered again
    // (DESIGN, "The front door: the shape": B leaves the Vines, and
    // comes back to them). The renderer goes first: it waits for the RDP
    // and releases every frame lent to it. The frame hash hashes its last
    // frames while their decoder is still open.
    speaker_probe_print("player");     // TEMP probe
    renderer_close();
    frame_hash_finish();
    speaker_stop();
    for (int i = 0; i < 3; i++) {
        vine_close(&decks[i].vine);
        vine_deck_free(&decks[i].memory);
    }
    av_log_close();

    mem_probe("clip closed");
}
