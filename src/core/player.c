#include <libdragon.h>
#include <stdlib.h>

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
// It opens the Vines and makes the playing one active; each does the rest by
// itself (DESIGN, "A Vine's life"): it warms its streams, opens its codecs,
// pre-rolls, and the active one starts. The loop only connects. Each turn has three parts
// (DESIGN, "Choosing the start, then the loop's shape"; Nelson):
//
//   the world      is a newer frame due, by the time a frame drawn now would
//                  appear? Told that, the caller says what's next
//                  (the callback, player.h): keep playing, start over, or stop
//   the outputs    the frame drawn, if a newer one is due; the speaker
//                  following the Vine (update_speaker), and the audio mixed
//   work for later spare time, once a turn: loading from the card, and the
//                  Vines' steps
//
// The turn is the same whatever the Vine's state: one that isn't playing
// never has a newer frame due, so nothing is drawn.
//
// The logging stays out of the steps' way. Each step is followed by one
// line for the frame budget (where the loop's time goes, frame_budget.h);
// the other logs (the frame log, the A/V log, memory) each get a line of
// their own where something happens.

// The speaker plays the Vine's audio while the Vine plays, and stops when it
// doesn't (DESIGN, "A Vine's life": the loop connects; it doesn't decide).
// One of the outputs: checked every turn, after whatever could change it
// (the Vine's step in the turn before, a restart in this one). The audio
// starts from its first sample, on the sample the Vine's sync chose: heard
// just before the vblank frame 0 appears at (DESIGN, "Choosing the start"),
// with the latencies read here, together; so where in the turn this runs
// doesn't move the start. The logs mark the moment the audio starts: the
// frame log's "ready", the clip's numbers for the A/V log, and the memory.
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

// --------------------------------------------------------------------------
// The decks
//
// The playing Vine's, and one for each of its neighbors in the feed: as many
// as the feed can fill, up to three, made once when the player starts. A
// deck holds the Vine at its position in the feed, or none (a neighbor past
// the feed's end). Only the playing Vine is active; its neighbors get
// themselves ready, and wait.

#define PLAYER_DECKS    3

typedef struct {
    vine_deck_t memory;
    vine_t vine;
    int position;           // its Vine's place in the feed, or -1: none
} deck_t;

static deck_t decks[PLAYER_DECKS];
static int num_decks;
static int feed_count;              // the feed's length (player_play's count)

// The position n Vines along the feed from p. A feed of three or more goes
// round (Nelson: it wraps): after the last Vine comes the first, and before
// the first, the last. A shorter one doesn't (with two, the Vine before and
// the Vine after would be the same one): past its ends there's nothing, -1.
static int along(int p, int n) {
    int q = p + n;
    if (feed_count >= 3) {
        return ((q % feed_count) + feed_count) % feed_count;
    }
    return q >= 0 && q < feed_count ? q : -1;
}

// How many Vines apart two positions are, the short way round in a feed
// that wraps.
static int apart(int a, int b) {
    int d = abs(a - b);
    if (feed_count >= 3 && feed_count - d < d) {
        return feed_count - d;
    }
    return d;
}

// The deck holding the Vine at position p in the feed, or NULL.
static deck_t *deck_at(int p) {
    if (p < 0) {
        return NULL;
    }
    for (int i = 0; i < num_decks; i++) {
        if (decks[i].position == p) {
            return &decks[i];
        }
    }
    return NULL;
}

// The feed's clip at position p, opened in deck d (warming: it gets itself
// ready from here).
static void load(deck_t *d, const char *const *feed, int p) {
    vine_open(&d->vine, &d->memory, feed[p]);
    d->position = p;
}

// The deck for a neighbor that isn't in one: an empty one if there is, or
// else the one holding the Vine farthest from position p (two away or more:
// never p's or a neighbor's).
static deck_t *spare_deck(int p) {
    deck_t *far = NULL;
    for (int i = 0; i < num_decks; i++) {
        deck_t *d = &decks[i];
        if (d->position < 0) {
            return d;
        }
        int distance = apart(d->position, p);
        if (distance >= 2 && (far == NULL || distance > apart(far->position, p))) {
            far = d;
        }
    }
    return far;
}

// The flip (DESIGN, "The crash cut"): the active mark moves from the Vine at
// position from to its neighbor at to. The Vine that was playing stops and
// goes back to its start by itself, ready again for a flip back; the new one
// starts once it's ready, usually at once. Then each neighbor of the new
// playing Vine is in a deck: one that isn't goes into the empty deck, or
// the one holding the Vine left farthest behind, which closes its clip and
// opens the new one at once (DESIGN, "Decks own the memory").
static void flip(const char *const *feed, int from, int to) {
    deck_t *incoming = deck_at(to);
    assertf(incoming != NULL, "player: no Vine to flip to from %d (a feed of %d)", from, feed_count);
    vine_set_active(&deck_at(from)->vine, false);
    vine_set_active(&incoming->vine, true);

    static const int neighbors[] = { +1, -1 };
    for (int i = 0; i < (int)(sizeof(neighbors) / sizeof(neighbors[0])); i++) {
        int p = along(to, neighbors[i]);
        if (p < 0 || deck_at(p) != NULL) {
            continue;
        }
        deck_t *d = spare_deck(to);
        if (d == NULL) {
            continue;                   // fewer decks than neighbors: a feed of two
        }
        if (d->position >= 0) {
            vine_close(&d->vine);
        }
        load(d, feed, p);
    }
}

// Spare time: one step of the I/O, then a Vine's step (decoding ahead, or
// whatever its state needs: vine_work): the playing one's, and only if it
// had nothing to do, its neighbors', the one ahead and then the one behind.
// The playing Vine comes first until it's as far ahead as it goes (DESIGN,
// "The crash cut"): a neighbor's step (opening its codecs, the first
// picture of its clip) taken while the playing Vine is still decoding its
// first frames made one of them late (NOTES, "the first Vine's start"). The
// I/O first: a read that lands is in its stream for its Vine's step, and the
// card gets its next job before the Vines decode, so it works while the CPU
// does. The frames the RDP has finished drawing are released first, so the
// decoders can reuse them.
static void spare_time(int current)
{
    renderer_release_drawn();
    bool loaded = io_poll();
    frame_budget_step(FB_LOAD, loaded);

    bool worked = vine_work(&deck_at(current)->vine);
    if (!worked) {
        static const int neighbors[] = { +1, -1 };
        for (int i = 0; i < (int)(sizeof(neighbors) / sizeof(neighbors[0])); i++) {
            deck_t *d = deck_at(along(current, neighbors[i]));
            if (d == NULL) {
                continue;
            }
            worked = vine_work(&d->vine);
            if (worked) {
                break;
            }
        }
    }
    frame_budget_step(FB_AHEAD, worked);

    if (!worked && !loaded) {
        frame_budget_idle();
    }
}

// --------------------------------------------------------------------------
// The loop

void player_play(const char *const *feed, int count, int start, player_callback_t callback, void *ctx)
{
    assertf(count > 0 && start >= 0 && start < count, "player: start %d in a feed of %d", start, count);

    // The renderer, for every clip's frames, and the A/V log, watching the
    // speaker's channel. They're the player's, not a clip's: the frame log's
    // clock for the clip's open starts after them.
    renderer_open(HI_MEDIA_WIDTH, HI_MEDIA_HEIGHT, &HI_MEDIA_COLORSPACE);
    av_log_init(SPEAKER_MIXER_CH);

    frame_log_opening();

    // The decks, made once, and the Vines in them: the one at start, made
    // active (it gets itself ready, and starts), and its neighbors, the one
    // after it and the one before (they get themselves ready, and wait). The
    // frame budget counts from here, the pre-roll included, as it always
    // counted a restart's.
    feed_count = count;
    num_decks = count < PLAYER_DECKS ? count : PLAYER_DECKS;
    for (int i = 0; i < num_decks; i++) {
        vine_deck_alloc(&decks[i].memory);
        decks[i].position = -1;
    }
    int current = start;                // where the playing Vine is in the feed
    load(&decks[0], feed, current);
    int filled = 1;                     // decks holding a Vine
    int ahead = along(current, +1), behind = along(current, -1);
    if (ahead >= 0 && filled < num_decks) {
        load(&decks[filled], feed, ahead);
        filled++;
    }
    if (behind >= 0 && behind != ahead && filled < num_decks) {
        load(&decks[filled], feed, behind);
        filled++;
    }
    vine_t *playing = &deck_at(current)->vine;  // the Vine on screen and on the speaker
    vine_set_active(playing, true);

    frame_budget_start();

    player_next_t next = PLAYER_KEEP_PLAYING;
    while (next != PLAYER_STOP) {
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
        bool due = vine_advance(playing, mixed, audio_latency, video_latency);
        frame_budget_step(FB_NEXT, due);

        // The caller says what's next, every turn, told whether a new frame
        // is going up, which, and whether it begins a pass. Its answer
        // changes the world before the outputs show it: starting over sends a
        // playing Vine back to its start (it starts again by itself once it's
        // pre-rolled), and a new frame isn't drawn, the one on screen staying
        // up meanwhile; stopping draws nothing, and the loop ends after this
        // turn.
        player_event_t event = { .kinds = 0, .frame_index = -1, .position = current };
        if (due) {
            event.kinds |= PLAYER_NEW_FRAME;
            event.frame_index = vine_current_frame(playing)->index;
            if (vine_current_begins_pass(playing)) {
                event.kinds |= PLAYER_PASS_BEGAN;
            }
        }
        next = callback(ctx, event);
        switch (next) {
        case PLAYER_KEEP_PLAYING:
            break;
        case PLAYER_RESTART:
            if (vine_state(playing) == VINE_PLAYING) {
                vine_restart(playing);
                frame_log_restart();
                av_log_restart();
            }
            due = false;
            break;
        case PLAYER_STOP:
            due = false;
            break;
        case PLAYER_FLIP_NEXT:
        case PLAYER_FLIP_PREVIOUS: {
            int to = along(current, next == PLAYER_FLIP_NEXT ? +1 : -1);
            flip(feed, current, to);
            current = to;
            playing = &deck_at(current)->vine;
            frame_log_restart();
            av_log_restart();
            due = false;
            break;
        }
        }

        // The outputs, from the world. The frame first, right after the
        // facts it was judged by: in a free framebuffer, usually free at once
        // (the frame before went up at least a vblank ago); until one is,
        // spare time.
        bool ran_spare_time = false;
        if (due) {
            surface_t *fb = renderer_framebuffer();
            while (fb == NULL) {
                spare_time(current);
                ran_spare_time = true;
                fb = renderer_framebuffer();
            }
            const video_frame_t *frame = vine_current_frame(playing);
            renderer_draw(fb, frame);
            frame_budget_drawn();
            frame_log_show(frame->index);
        }
        // Then the audio: the speaker follows the Vine, and the buffers are
        // kept full (of silence, until the Vine plays).
        update_speaker(playing);
        bool did_mix = speaker_mix();
        frame_budget_step(FB_AUDIO, did_mix);

        // Work for later, once a turn: here, unless the wait for a
        // framebuffer already did it.
        if (!ran_spare_time) {
            spare_time(current);
        }
    }

    // Close. The renderer goes first: it waits for the RDP and releases every
    // frame lent to it. The frame hash hashes its last frames while their
    // decoder is still open.
    renderer_close();
    frame_hash_finish();
    speaker_stop();
    for (int i = 0; i < num_decks; i++) {
        if (decks[i].position >= 0) {
            vine_close(&decks[i].vine);
        }
        vine_deck_free(&decks[i].memory);
    }

    mem_probe("clip closed");
}
