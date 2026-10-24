#include <math.h>
#include <stdio.h>
#include <string.h>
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

#define EGG_DIR             "card:/egg/"
#define EGG_FRAMES          50      // the GIF's frames (scripts/egg-media.py checks them)
#define EGG_FRAME_MS        100     // each
#define EGG_FADE_IN_MS      500
#define EGG_FADE_OUT_MS     300     // after B: the picture and the song
#define EGG_WAITS_S         4.0     // the song played this long before anything moves
#define EGG_SCALE           (1.0f / 3.0f)   // the page's sizes to the screen's
#define GRADIENT_LINES      200     // the page's 600 px down to black, a third
#define GRADIENT_TOP        0x26    // the page's #333333, a little darker (Nelson, 10-24)

static sprite_t *frames[EGG_FRAMES];
static int frame_count;             // the frames shown (egg_open)
static wav64_t *song;

// TRIAL (10-24): A switches the copies between moving in whole pixels and
// moving smoothly, so Nelson can compare the two on one screen. Whichever
// he keeps stays, and the other goes, with this switch.
static bool smooth = true;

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

// One copy of the GIF's current frame, its top-left corner at (x, y).
// Smooth: between pixels, the RDP blending the frame's neighboring pixels
// (bilinear, set in draw_egg); the blit is told, so where it splits a
// frame into pieces that fit the RDP's texture memory, the seams don't
// show. Otherwise to the nearest whole pixel.
static void draw_copy(sprite_t *frame, float x, float y) {
    if (smooth) {
        rdpq_sprite_blit(frame, x, y, &(rdpq_blitparms_t){ .filtering = true });
    } else {
        rdpq_sprite_blit(frame, lroundf(x), lroundf(y), NULL);
    }
}

// One frame of the egg: the three orbiting copies at t seconds since they
// began to move (t 0 until then), the fourth in the middle, over the
// gradient, then black over it all for the fade's alpha.
static void draw_egg(sprite_t *frame, float t, float alpha) {
    surface_t *fb = screen_framebuffer();
    rdpq_attach(fb, NULL);
    draw_background();
    // Standard mode, not copy: the display is 32-bit (boot.c), and the RDP
    // copies only onto 16-bit pictures; asked to copy onto a 32-bit one, it
    // hangs. The GIF has no see-through pixels, so the texture as it is.
    rdpq_set_mode_standard();
    rdpq_mode_filter(smooth ? FILTER_BILINEAR : FILTER_POINT);
    float w = frame->width, h = frame->height;
    float cx = 160.0f - w / 2, cy = 120.0f - h / 2;
    float out = ease(t, 0.0f, 2.0f);            // out from the middle, over 2 s
    float apart = ease(t, 4.0f, 3.0f);          // out of step, between 4 and 7 s of moving
    for (int i = 0; i < 3; i++) {
        float s = i * (2.0f * M_PI / 3.0f);
        float r = out * EGG_SCALE * (200.0f + 200.0f * 0.5f * (1.0f + sinf(0.15f * t + apart * s)));
        draw_copy(frame, cx + r * sinf(t + s + 0.5f), cy + r * cosf(t + s + 0.5f));
    }
    draw_copy(frame, cx, cy);
    fade_cover(alpha);
    rdpq_detach_show();
}

// Whether two frames are the same picture, pixel for pixel.
static bool same_picture(sprite_t *a, sprite_t *b) {
    surface_t pa = sprite_get_pixels(a);
    surface_t pb = sprite_get_pixels(b);
    return pa.width == pb.width && pa.height == pb.height && pa.stride == pb.stride
        && memcmp(pa.buffer, pb.buffer, pa.stride * pa.height) == 0;
}

// The frames from the card, each picture shown once: a frame the same as
// the one before it is left out. The GIF's last frame repeats the one
// before it, and shown twice it reads as a stall just before the loop
// jumps back to its start (Nelson saw it, 10-24). Then the song, opened to
// stream from the card.
static void egg_open(void) {
    frame_count = 0;
    for (int i = 0; i < EGG_FRAMES; i++) {
        char path[64];
        snprintf(path, sizeof(path), EGG_DIR "frame-%02d.sprite", i);
        sprite_t *frame = sprite_load(path);
        if (frame_count > 0 && same_picture(frames[frame_count - 1], frame)) {
            sprite_free(frame);
        } else {
            frames[frame_count] = frame;
            frame_count++;
        }
    }
    song = wav64_load(EGG_DIR "song.wav64", NULL);
}

static void egg_close(void) {
    mixer_ch_stop(SOUND_MUSIC_CH);
    wav64_close(song);
    for (int i = 0; i < frame_count; i++) {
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
        if (moving_since == 0 && song_seconds() > EGG_WAITS_S) {
            moving_since = now;
        }
        float t = moving_since ? (now - moving_since) / 1000.0f : 0.0f;
        sprite_t *frame = frames[(now - began_at) / EGG_FRAME_MS % frame_count];

        joypad_buttons_t pressed = input_pressed();
        if (pressed.a) {
            smooth = !smooth;
        }
        if (!leaving && pressed.b) {
            out = fade_out(EGG_FADE_OUT_MS);
            mixer_ch_set_vol_ramp(SOUND_MUSIC_CH, 0.0f, 0.0f, output_samples(EGG_FADE_OUT_MS));
            leaving = true;
        }
        if (leaving && fade_done(&out)) {
            break;
        }
        draw_egg(frame, t, fade_alpha(&in) * fade_alpha(&out));
    }
    draw_egg(frames[0], 0.0f, 0.0f);
    egg_close();
}
