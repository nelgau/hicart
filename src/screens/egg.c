#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <libdragon.h>

#include "screens/egg.h"
#include "screens/input.h"
#include "screens/screen.h"
#include "screens/sound.h"
#include "core/fade.h"

// See egg.h. The page (alexferko.github.io/404.html, 2018) drew four copies
// of one GIF over a dark gradient: one in the middle, three that wait for
// the song to pass 4 s, then ease out onto a circle and orbit it, each one's
// distance breathing, falling out of step between 8 and 11 s of song. The
// same here, its sizes a third of the page's (the GIF's frames are made a
// third of their size: scripts/egg-media.py), and drawn every frame the TV
// shows, where the page moved them 24 times a second.
//
// Changed from the page (Nelson, 10-24): the circle is stretched into a wide
// oval, and the middle copy, which stood still on the page, bumps on every
// beat of the song and sways a little side to side, once a bar. And the
// oval is read as a ring tilted away from the TV: a copy along its bottom
// is the nearest, drawn over the others and a little bigger; along its top
// the farthest, behind the middle copy and a little smaller. All of it
// comes in with the orbit, after the song's first 4 s, so the start is
// still the page's.

#define EGG_DIR             "card:/egg/"
#define EGG_FRAMES          50      // the GIF's frames (scripts/egg-media.py checks them)
// The loop: the GIF's first 49. Its last frame is the same picture as the
// one before it, and shown twice it reads as a stall just before the loop
// jumps back to its start (Nelson saw it, 10-24). It stays on the card,
// which keeps the GIF's frames one for one, and isn't shown.
#define EGG_LOOP_FRAMES     49
#define EGG_FRAME_MS        100     // each
#define EGG_FADE_IN_MS      500
#define EGG_FADE_OUT_MS     300     // after B: the picture and the song
#define EGG_WAITS_S         4.0     // the song played this long before anything moves
#define EGG_SCALE           (1.0f / 3.0f)   // the page's sizes to the screen's
#define GRADIENT_LINES      200     // the page's 600 px down to black, a third
#define GRADIENT_TOP        0x26    // the page's #333333, a little darker (Nelson, 10-24)
#define OVAL_WIDE           1.25f   // the page's circle, this much wider
#define OVAL_TALL           0.72f   // and this much shorter

// The song's beat, measured from egg.mp3 (10-24): steady from start to end,
// within about 25 ms wherever its beat is clear.
#define SONG_BPM            125.76f
#define SONG_FIRST_BEAT_S   0.100f  // where its beats fall, in its own seconds
#define BEATS_A_BAR         4
#define BUMP                0.10f   // the middle copy, this much bigger on a beat
#define BUMP_FALLS          6.0f    // and back, e^-BUMP_FALLS of it left by the next
#define SWAY_PX             4.0f    // and side to side, this far each way
#define DEPTH_SCALE         0.10f   // the nearest copy this much bigger, the farthest this much smaller

// A copy to draw: its middle at (x, y), scale times its size, and how near
// it is, from -1 (the far side of the ring) to 1 (the near side). The
// middle copy is at the ring's middle, 0.
typedef struct {
    float x, y;
    float scale;
    float near;
} copy_t;

static sprite_t *frames[EGG_LOOP_FRAMES];
static wav64_t *song;

// TRIAL (10-24): A switches the copies between moving in whole pixels and
// moving smoothly, so Nelson can compare the two on one screen. Whichever
// he keeps stays, and the other goes, with this switch.
static bool smooth = true;

// TRIAL (10-24): Z switches between the ring with depth and the page's one
// flat layer (the three in turn, then the middle copy over them, all one
// size), the same way.
static bool depth = true;

bool egg_here(void) {
    static int here = -1;
    if (here < 0) {
        FILE *f = fopen(EGG_DIR "song.wav64", "rb");
        here = f != NULL;
        if (f) {
            fclose(f);
        }
    }
    return here;
}

static int output_samples(int ms) {
    return ms * audio_get_frequency() / 1000;
}

// The song's own clock: how far into it the mixer has played, in seconds.
// It loops by itself; the motion only needs its first 4 s.
static float song_seconds(void) {
    return mixer_ch_get_pos(SOUND_MUSIC_CH) / song->wave.frequency;
}

// Where the song is as this frame will be seen, in beats since its first:
// the mixer's position, less what's queued and not yet heard, plus how long
// until a frame drawn now is up (the way the player times a Vine's frames,
// vine_sync.h). The song's own clock, so the beat can't drift from it. Read
// before the framebuffer is taken (display_get_output_latency).
static float beats_seen(void) {
    float s = song_seconds() - audio_get_output_latency() + display_get_output_latency();
    return (s - SONG_FIRST_BEAT_S) * SONG_BPM / 60.0f;
}

// The page's easing: 0 before start, 1 after start + length, smooth between
// (3q^2 - 2q^3).
static float ease(float t, float start, float length) {
    float q = (t - start) / length;
    q = q < 0.0f ? 0.0f : (q > 1.0f ? 1.0f : q);
    return q * q * q + 3.0f * (1.0f - q) * q * q;
}

// The gradient, a line at a time: GRADIENT_TOP's grey at the top, black by
// GRADIENT_LINES, black below.
static void draw_background(void) {
    rdpq_set_mode_fill(RGBA32(0, 0, 0, 255));
    rdpq_fill_rectangle(0, 0, 320, 240);
    for (int y = 0; y < GRADIENT_LINES; y++) {
        uint8_t grey = GRADIENT_TOP * (GRADIENT_LINES - y) / GRADIENT_LINES;
        rdpq_set_fill_color(RGBA32(grey, grey, grey, 255));
        rdpq_fill_rectangle(0, y, 320, y + 1);
    }
}

// One copy of the GIF's current frame, its middle at (x, y), scale times
// its size. Smooth: between pixels, the RDP blending the frame's
// neighboring pixels (bilinear, set in draw_egg); the blit is told, so
// where it splits a frame into pieces that fit the RDP's texture memory,
// the seams don't show. Otherwise its middle on the nearest whole pixel.
static void draw_copy(sprite_t *frame, float x, float y, float scale) {
    if (!smooth) {
        x = roundf(x);
        y = roundf(y);
    }
    rdpq_sprite_blit(frame, x, y, &(rdpq_blitparms_t){
        .cx = frame->width / 2, .cy = frame->height / 2,
        .scale_x = scale, .scale_y = scale,
        .filtering = smooth,
    });
}

// For qsort: the farther copy first, so the nearer are drawn over it.
static int farther_first(const void *a, const void *b) {
    float near_a = ((const copy_t *)a)->near;
    float near_b = ((const copy_t *)b)->near;
    return (near_a > near_b) - (near_a < near_b);
}

// One frame of the egg: the three orbiting copies at t seconds since they
// began to move (t 0 until then), the fourth in the middle, keeping the
// song's beats (beats_seen), drawn farthest first, over the gradient, then
// black over it all for the fade's alpha.
static void draw_egg(sprite_t *frame, float t, float beats, float alpha) {
    surface_t *fb = screen_framebuffer();
    rdpq_attach(fb, NULL);
    draw_background();
    // Standard mode, not copy: the display is 32-bit (boot.c), and the RDP
    // copies only onto 16-bit pictures; asked to copy onto a 32-bit one, it
    // hangs. The GIF has no see-through pixels, so the texture as it is.
    rdpq_set_mode_standard();
    rdpq_mode_filter(smooth ? FILTER_BILINEAR : FILTER_POINT);
    float out = ease(t, 0.0f, 2.0f);            // out from the middle, over 2 s
    float apart = ease(t, 4.0f, 3.0f);          // out of step, between 4 and 7 s of moving
    copy_t copies[4];
    for (int i = 0; i < 3; i++) {
        float s = i * (2.0f * M_PI / 3.0f);
        float r = out * EGG_SCALE * (200.0f + 200.0f * 0.5f * (1.0f + sinf(0.15f * t + apart * s)));
        float around = t + s + 0.5f;
        float near = cosf(around);              // the ring's bottom, its near side
        copies[i] = (copy_t){
            .x = 160.0f + OVAL_WIDE * r * sinf(around),
            .y = 120.0f + OVAL_TALL * r * cosf(around),
            .scale = depth ? 1.0f + out * DEPTH_SCALE * near : 1.0f,
            .near = near,
        };
    }
    // The middle copy: at its biggest on a beat, back by the next (into_beat
    // runs 0 to 1 between them), and a sway that takes a bar there and back.
    float into_beat = beats - floorf(beats);
    float bump = 1.0f + out * BUMP * expf(-BUMP_FALLS * into_beat);
    float sway = out * SWAY_PX * sinf(2.0f * M_PI * beats / BEATS_A_BAR);
    copies[3] = (copy_t){ .x = 160.0f + sway, .y = 120.0f, .scale = bump, .near = 0.0f };

    if (depth) {
        qsort(copies, 4, sizeof(copies[0]), farther_first);
    }
    for (int i = 0; i < 4; i++) {
        draw_copy(frame, copies[i].x, copies[i].y, copies[i].scale);
    }
    fade_cover(alpha);
    rdpq_detach_show();
}

// The loop's frames from the card, and the song, opened to stream from it.
static void egg_open(void) {
    for (int i = 0; i < EGG_LOOP_FRAMES; i++) {
        char path[64];
        snprintf(path, sizeof(path), EGG_DIR "frame-%02d.sprite", i);
        frames[i] = sprite_load(path);
    }
    song = wav64_load(EGG_DIR "song.wav64", NULL);
}

static void egg_close(void) {
    mixer_ch_stop(SOUND_MUSIC_CH);
    wav64_close(song);
    for (int i = 0; i < EGG_LOOP_FRAMES; i++) {
        sprite_free(frames[i]);
    }
}

// The song from its start and the picture fading in; the copies wait for
// the song to pass EGG_WAITS_S, then move. B: the picture and the song fade
// out together, one last frame of black, everything closed.
void egg_play(void) {
    egg_open();
    mixer_ch_set_vol(SOUND_MUSIC_CH, 1.0f, 1.0f);
    wav64_play(song, SOUND_MUSIC_CH);

    uint64_t began_at = get_ticks_ms();
    uint64_t moving_since = 0;          // when the copies began to move; 0: not yet
    fade_t in = fade_in(EGG_FADE_IN_MS);
    fade_t out = fade_none();
    bool leaving = false;
    for (;;) {
        uint64_t now = get_ticks_ms();
        float beats = beats_seen();
        if (moving_since == 0 && song_seconds() > EGG_WAITS_S) {
            moving_since = now;
        }
        float t = moving_since ? (now - moving_since) / 1000.0f : 0.0f;
        sprite_t *frame = frames[(now - began_at) / EGG_FRAME_MS % EGG_LOOP_FRAMES];

        joypad_buttons_t pressed = input_pressed();
        if (pressed.a) {
            smooth = !smooth;
        }
        if (pressed.z) {
            depth = !depth;
        }
        if (!leaving && pressed.b) {
            out = fade_out(EGG_FADE_OUT_MS);
            mixer_ch_set_vol_ramp(SOUND_MUSIC_CH, 0.0f, 0.0f, output_samples(EGG_FADE_OUT_MS));
            leaving = true;
        }
        if (leaving && fade_done(&out)) {
            break;
        }
        draw_egg(frame, t, beats, fade_alpha(&in) * fade_alpha(&out));
    }
    draw_egg(frames[0], 0.0f, 0.0f, 0.0f);
    egg_close();
}
