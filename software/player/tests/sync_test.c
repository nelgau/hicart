#include <stdio.h>
#include <stdbool.h>
#include <string.h>
#include <math.h>

#include "vines/vine_sync.h"
#include "tests/sync_test.h"

// The sync's tests (make sync-test-host, make sync-test): made-up timings,
// no decoder, no audio, no display. Each test is a small simulation of the
// player: a display that refreshes at hz, audio that starts at a given
// moment and loops every `loop` seconds, a mixer that keeps the audio
// written some way ahead of what's heard, and frames 0..frames-1 that loop
// too, each available (decoded) from some moment on. At every vblank the
// frame on screen is decided exactly as the Vine decides it (src/vines/vine.c,
// vine_advance): the audio reached where the mixer has written it; while
// the next frame is due when obtained now (it appears `queue` vblanks
// later), the video reaches it; the newest one wins, the ones passed over
// are let go. As in vine_advance, a pass starts at frame 0. Then it checks what came out: how long each frame stayed on
// screen, which were let go, when the first one appeared.
//
// It prints a SYNC line per test and SYNC TEST PASSED (or FAILED).

#define MAX_SHOWN   4096

typedef struct {
    const char *name;
    double fps, hz;
    int frames;         // frames per pass
    double loop;        // the audio's loop, seconds
    double start;       // when the audio's first sample comes out, seconds after vblank 0
    int vblanks;        // how long to run
    double ahead;       // how far the mixer writes ahead of what's heard, seconds (0: 0.1)
    int queue;          // vblanks until a frame obtained now appears (0: 1, the next one)
    // A late decoder: frames [late_from, late_to) of the first pass are
    // only available from late_at (seconds after vblank 0); 0: none late.
    int late_from, late_to;
    double late_at;
} sim_t;

typedef struct {
    int index;          // the frame
    bool pass;          // its pass bit
    int pass_no;        // which pass of the clip, counting from 0
    int first_vblank;   // when it went on screen
    int held;           // vblanks on screen
} shown_t;

typedef struct {
    shown_t shown[MAX_SHOWN];
    int num_shown;
    int skipped;                // frames let go without being shown
    int skipped_index[64];
    int skipped_pass_no[64];
} result_t;

static int failures;

static bool available(const sim_t *s, int pass_no, int index, double now) {
    if (s->late_at > 0 && pass_no == 0 && index >= s->late_from && index < s->late_to) {
        return now >= s->late_at;
    }
    return true;
}

// The mixer at time `now` (seconds after vblank 0): where it has written the
// audio up to (seconds within its loop) and how long until a sample written
// now is heard. It keeps `ahead` seconds written beyond what's heard; before
// it has started on the audio, it has written none of it, and what's still
// to come out before the first sample is silence.
static void mixer_at(const sim_t *s, double now, double *mixed, double *latency) {
    double ahead = s->ahead > 0 ? s->ahead : 0.1;
    double heard = now - s->start;          // seconds since the first sample came out
    double written = heard + ahead;
    if (written < 0) {
        written = 0;
    }
    *mixed = fmod(written, s->loop);
    *latency = written - heard;
}

static void simulate(const sim_t *s, result_t *r) {
    memset(r, 0, sizeof(*r));
    vine_sync_t sync;
    vine_sync_init(&sync, s->fps, s->loop);
    bool has_current = false;
    int current = 0, next = 0;              // frame indexes
    int current_pass_no = 0, next_pass_no = 0;

    int queue = s->queue > 0 ? s->queue : 1;
    for (int vb = 0; vb < s->vblanks; vb++) {
        double now = vb / s->hz;
        double mixed, audio_latency;
        mixer_at(s, now, &mixed, &audio_latency);
        double video_latency = queue / s->hz;   // a frame obtained now appears `queue` vblanks on
        vine_sync_audio_reached(&sync, mixed);
        int became = 0;
        while (available(s, next_pass_no, next, now) &&
               vine_sync_frame_due(&sync, next, next == 0, audio_latency, video_latency)) {
            if (became > 0 && r->skipped < 64) {
                // It came due and went in the same moment: never on screen.
                r->skipped_index[r->skipped] = current;
                r->skipped_pass_no[r->skipped] = current_pass_no;
                r->skipped++;
                r->num_shown--;
            }
            current = next;
            current_pass_no = next_pass_no;
            has_current = true;
            vine_sync_video_reached(&sync, current == 0);
            next = (current + 1) % s->frames;
            next_pass_no = current_pass_no + (next == 0);
            if (r->num_shown < MAX_SHOWN) {
                r->shown[r->num_shown++] = (shown_t){ current, sync.video_pass, current_pass_no, vb + queue, 0 };
            }
            became++;
        }
        if (has_current && r->num_shown > 0) {
            // What's on screen during the field starting at vblank vb + queue.
            r->shown[r->num_shown - 1].held++;
        }
    }
    // The last one is still on screen: its hold isn't over.
    if (r->num_shown > 0) r->num_shown--;
}

static void check(bool ok, const char *name, const char *what) {
    if (!ok) {
        printf("SYNC %s: %s FAIL\n", name, what);
        failures++;
    }
}

// Holds of the frames shown from `from` on, as a histogram 0..5+.
static void holds(const result_t *r, int from, int hist[6]) {
    memset(hist, 0, 6 * sizeof(int));
    for (int i = from; i < r->num_shown; i++) {
        int h = r->shown[i].held;
        hist[h > 5 ? 5 : h]++;
    }
}

static void print_holds(const char *name, const result_t *r, int from) {
    int h[6];
    holds(r, from, h);
    printf("SYNC %s: %d shown, %d let go; held 1:%d 2:%d 3:%d 4:%d 5+:%d\n",
        name, r->num_shown - from, r->skipped, h[1], h[2], h[3], h[4], h[5]);
}

static result_t res;

// Steady cadence: from the second frame on, every hold is one of `allowed`
// and the holds repeat with period `period`, summing to `sum` over a period.
static void cadence(const char *name, double fps, double hz, const char *pattern,
                    int period, int sum, int lo, int hi) {
    sim_t s = { .name = name, .fps = fps, .hz = hz, .frames = 1000, .loop = 1000 / fps,
                .start = 0.0005, .vblanks = (int)(hz * 4) };
    simulate(&s, &res);
    print_holds(name, &res, 1);
    check(res.skipped == 0, name, "a frame was let go");
    bool ok = true;
    for (int i = 1; i < res.num_shown; i++) {
        int h = res.shown[i].held;
        if (h < lo || h > hi) ok = false;
        if (i + period <= res.num_shown) {
            int total = 0;
            for (int k = 0; k < period; k++) total += res.shown[i + k].held;
            if (total != sum) ok = false;
        }
    }
    check(ok, name, pattern);
    printf("SYNC %s: first holds", name);
    for (int i = 1; i < 10 && i < res.num_shown; i++) printf(" %d", res.shown[i].held);
    printf(" (want %s)\n", pattern);
}

// The seam: audio `mismatch` seconds longer (positive) or shorter than the
// video's frames / fps, over several passes, 30 fps on 60 Hz. Every frame
// away from the seam is held 2; at each seam only the last frame or two of
// the pass change, by at most what the mismatch is worth: audio shorter, the
// last frame is cut short or let go; audio longer, it's held longer (there
// is no frame for that stretch of audio).
static void seam(const char *name, int frames, double mismatch) {
    double fps = 30, hz = 60;
    sim_t s = { .name = name, .fps = fps, .hz = hz, .frames = frames, .loop = frames / fps + mismatch,
                .start = 0.0005, .vblanks = (int)(hz * (frames / fps) * 6) };
    simulate(&s, &res);
    print_holds(name, &res, 1);
    int at_seam = 0, away = 0, max_seam = 0;
    for (int i = 1; i < res.num_shown; i++) {
        shown_t *p = &res.shown[i];
        bool near_seam = p->index >= frames - 2;
        if (near_seam) {
            if (p->held != 2) at_seam++;
            if (p->held > max_seam) max_seam = p->held;
        } else if (p->held != 2) {
            away++;
        }
    }
    bool skips_at_seam = true;
    for (int i = 0; i < res.skipped; i++) {
        if (res.skipped_index[i] < frames - 2) skips_at_seam = false;
    }
    int passes = res.shown[res.num_shown - 1].pass_no;
    printf("SYNC %s: %d passes; away from the seam %d held other than 2; at the seams %d changed "
        "(longest %d vblanks), %d let go; last frames per seam:",
        name, passes, away, at_seam, max_seam, res.skipped);
    for (int i = 1; i < res.num_shown; i++) {
        if (res.shown[i].index == frames - 1) printf(" %d", res.shown[i].held);
    }
    printf("\n");
    check(away == 0, name, "a frame away from the seam held other than 2");
    check(skips_at_seam, name, "a frame away from the seam was let go");
    // Every pass shows frame 0.
    int zeros = 0;
    for (int i = 0; i < res.num_shown; i++) zeros += res.shown[i].index == 0;
    check(zeros >= passes, name, "a pass didn't show frame 0");
    double extra = fabs(mismatch) * hz;     // vblanks the mismatch is worth
    check(max_seam <= 2 + (int)ceil(extra), name, "the seam held longer than the mismatch accounts for");
    check(mismatch < 0 || res.skipped == 0, name, "audio longer, yet a frame was let go");
}

// The latencies only move when a frame is decided, never what's on screen:
// the frame that appears at a vblank is the one due at the audio heard
// then, however far ahead the mixer writes and however many frames the
// display holds queued. The simulation `s` runs as given, then with the
// mixer 0.3 s ahead and three frames queued; the frame on screen at each
// vblank must be the same. (Not at the very start, which the queued run
// can't decide for, nor in the last few vblanks, which it decides beyond.)
static result_t res_latent;

// The frame on screen at vblank vb: its index and pass number, or false
// if none.
static bool on_screen(const result_t *r, int vb, int *index, int *pass_no) {
    for (int i = 0; i < r->num_shown; i++) {
        const shown_t *p = &r->shown[i];
        if (vb >= p->first_vblank && vb < p->first_vblank + p->held) {
            *index = p->index;
            *pass_no = p->pass_no;
            return true;
        }
    }
    return false;
}

static void same_with_latencies(sim_t s) {
    simulate(&s, &res);
    sim_t latent = s;
    latent.ahead = 0.3;
    latent.queue = 3;
    simulate(&latent, &res_latent);
    int compared = 0, differ = 0;
    for (int vb = 4; vb < s.vblanks - 4; vb++) {
        int ia, pa, ib, pb;
        bool a = on_screen(&res, vb, &ia, &pa);
        bool b = on_screen(&res_latent, vb, &ib, &pb);
        if (!a && !b) {
            continue;           // nothing on screen yet in either
        }
        if (a != b || ia != ib || pa != pb) {
            differ++;
        }
        compared++;
    }
    printf("SYNC %s, mixer 0.3 s ahead and 3 frames queued: %d vblanks compared, %d differ\n",
        s.name, compared, differ);
    check(compared > 0 && differ == 0, s.name, "the latencies changed what's on screen");
}

// The start, chosen (vine_sync_start_wait). Its arithmetic, at every
// latency and every place between two vblanks that "now" can be, with one
// to three frames queued: the first sample heard the lead before a vblank a
// frame can appear at, the first one it can reach; the wait never negative,
// at most a vblank.
static void start_arithmetic(const char *name, double hz) {
    double vblank = 1 / hz;
    int cases = 0, wrong = 0;
    for (double audio = 0.05; audio < 0.3; audio += 0.0037) {
        for (int i = 0; i < 37; i++) {
            for (int queued = 1; queued <= 3; queued++) {
                double video = vblank - i * vblank / 37 + (queued - 1) * vblank;
                double wait = vine_sync_start_wait(audio, video, vblank);
                double appears = wait + audio + VINE_SYNC_START_LEAD_S;
                double vblanks_on = (appears - video) / vblank;
                bool on_a_vblank = fabs(vblanks_on - round(vblanks_on)) < 1e-6 && vblanks_on > -1e-6;
                if (wait < 0 || wait > vblank + 1e-9 || !on_a_vblank) {
                    wrong++;
                }
                cases++;
            }
        }
    }
    printf("SYNC the start's arithmetic, %s: %d cases, %d wrong\n", name, cases, wrong);
    check(cases > 0 && wrong == 0, name, "the start's first sample isn't the lead before a vblank it can reach");
}

// The start, chosen, in the simulation: the latencies at a moment just after
// vblank 0, the wait from the arithmetic, so the audio's first sample comes
// out when the arithmetic says. Frame 0 then appears at the vblank after it,
// the lead behind its audio. And a pass of the hard clip's length at 30 fps
// on NTSC's 59.826 Hz, whose frames come a little faster than two vblanks
// (33.33 ms against 33.43): started this way, its offsets drift up from the
// lead and no frame of the pass is held 1; started at the worst phase (the
// first sample just after a vblank), one soon is.
static int held_1_in_first_pass(const result_t *r, int frames) {
    int n = 0;
    for (int i = 1; i < r->num_shown; i++) {
        n += r->shown[i].pass_no == 0 && r->shown[i].index < frames - 1 && r->shown[i].held == 1;
    }
    return n;
}

static void start_chosen(void) {
    const char *name = "the start, chosen";
    double hz = 59.826, fps = 30;
    int frames = 94;
    double now = 0.004, audio_latency = 0.15;
    double video_latency = 1 / hz - now;           // the next vblank: a frame obtained now appears there
    double wait = vine_sync_start_wait(audio_latency, video_latency, 1 / hz);
    sim_t s = { .name = name, .fps = fps, .hz = hz, .frames = frames, .loop = frames / fps,
                .start = now + wait + audio_latency, .vblanks = (int)(hz * 4) };
    simulate(&s, &res);
    double appears = res.shown[0].first_vblank / hz;
    double offset = appears - s.start;
    int chosen_held_1 = held_1_in_first_pass(&res, frames);

    sim_t worst = s;
    worst.start = 0.0005;
    simulate(&worst, &res);
    int worst_held_1 = held_1_in_first_pass(&res, frames);

    printf("SYNC %s: frame 0 appears %.2f ms after its first sample is heard; the first pass "
        "(%d frames, 30 fps on %.3f Hz) holds 1 vblank %d times (started at the worst phase: %d)\n",
        name, offset * 1000, frames, hz, chosen_held_1, worst_held_1);
    check(fabs(offset - VINE_SYNC_START_LEAD_S) < 1e-6, name, "frame 0 doesn't appear the lead after its audio");
    check(chosen_held_1 == 0, name, "a frame of the first pass is held 1");
}

int hi_sync_test(void) {
    failures = 0;

    // Places, in a clip of 94 frames at 30 fps with a 3.1 s loop. The
    // video's pass bit flips when a frame begins a pass (frame 0), only
    // then; the audio's when its position goes down, only then.
    vine_sync_t s;
    vine_sync_init(&s, 30, 3.1);
    vine_sync_video_reached(&s, true);  bool p0 = s.video_pass;     // frame 0, the first pass
    vine_sync_video_reached(&s, false); bool p1 = s.video_pass;     // frames 1..93
    vine_sync_video_reached(&s, true);  bool q0 = s.video_pass;     // frame 0, the next pass
    vine_sync_video_reached(&s, false); bool q1 = s.video_pass;
    check(p0 == s.audio_pass && p1 == p0 && q0 != p0 && q1 == q0, "places",
        "the video's pass bit: the first pass alongside the audio's, then a flip at each frame 0");
    vine_sync_init(&s, 30, 3.1);
    vine_sync_audio_reached(&s, 1.0);   bool a1 = s.audio_pass;
    vine_sync_audio_reached(&s, 3.09);  bool a2 = s.audio_pass;
    vine_sync_audio_reached(&s, 0.02);  bool a3 = s.audio_pass;     // the wrap
    vine_sync_audio_reached(&s, 0.5);   bool a4 = s.audio_pass;
    check(!a1 && !a2 && a3 && a4, "places", "the audio's pass bit");
    // The wrap, both ways (no latencies: what's mixed is heard, and a frame
    // appears video_latency from now). The video at frame 93 of the first
    // pass: frame 0 reached, then the frames after it.
    vine_sync_init(&s, 30, 3.1);
    vine_sync_video_reached(&s, true);
    vine_sync_video_reached(&s, false);
    vine_sync_audio_reached(&s, 3.09);
    check(!vine_sync_frame_due(&s, 0, true, 0, 0), "places", "frame 0 of the next pass, audio not wrapped yet");
    check(vine_sync_frame_due(&s, 0, true, 0, 0.015), "places",
        "frame 0 of the next pass, the audio past its loop's end at the moment it appears");
    vine_sync_init(&s, 30, 3.1);
    vine_sync_video_reached(&s, true);
    vine_sync_video_reached(&s, false);     // at frame 92
    vine_sync_audio_reached(&s, 3.09);
    vine_sync_audio_reached(&s, 0.02);
    check(vine_sync_frame_due(&s, 93, false, 0, 0), "places", "the old pass's last frame, audio wrapped");
    // The mixer has wrapped, but the old pass's end is still coming out:
    // mixed 0.05 s into the new pass with 0.2 s not heard yet, a frame
    // appearing 1/60 s from now appears at 2.967 s of the old pass. Frame 88
    // (2.933 s) is due then, frame 91 (3.033 s) isn't.
    vine_sync_init(&s, 30, 3.1);
    vine_sync_video_reached(&s, true);
    vine_sync_video_reached(&s, false);     // at frame 87
    vine_sync_audio_reached(&s, 3.09);
    vine_sync_audio_reached(&s, 0.05);
    check(vine_sync_frame_due(&s, 88, false, 0.2, 1 / 60.0), "places",
        "the mixer wrapped: an old-pass frame whose time has come at the moment it appears");
    vine_sync_video_reached(&s, false);     // at frame 90
    check(!vine_sync_frame_due(&s, 91, false, 0.2, 1 / 60.0), "places",
        "the mixer wrapped: an old-pass frame whose time hasn't come yet");
    // Before the first sample: mixed only 0.05 s in, 0.15 s of silence still
    // to come out first. Frame 0 isn't due; once the mixer is 0.2 s in with
    // 0.1 s not heard yet, frames 0..3 are (up to 0.1167 s), frame 4 isn't.
    vine_sync_init(&s, 30, 3.1);
    vine_sync_audio_reached(&s, 0.05);
    check(!vine_sync_frame_due(&s, 0, true, 0.2, 1 / 60.0), "places", "frame 0 before the first sample");
    vine_sync_audio_reached(&s, 0.2);
    bool due0 = vine_sync_frame_due(&s, 0, true, 0.1, 1 / 60.0);
    vine_sync_video_reached(&s, true);
    vine_sync_video_reached(&s, false);
    vine_sync_video_reached(&s, false);     // at frame 2
    bool due3 = vine_sync_frame_due(&s, 3, false, 0.1, 1 / 60.0);
    vine_sync_video_reached(&s, false);     // at frame 3
    bool due4 = vine_sync_frame_due(&s, 4, false, 0.1, 1 / 60.0);
    check(due0 && due3 && !due4, "places", "the first frames once the audio is heard");
    printf("SYNC places: pass bits and the wrap both ways checked\n");

    // Cadences, exact refresh rates (a 0.5 ms phase keeps clear of ties).
    cadence("30 fps on 60 Hz", 30, 60, "2,2,2,...", 1, 2, 2, 2);
    cadence("24 fps on 60 Hz", 24, 60, "3,2,3,2,...", 2, 5, 2, 3);
    cadence("30 fps on 50 Hz", 30, 50, "2,2,1,...", 3, 5, 1, 2);
    cadence("25 fps on 50 Hz", 25, 50, "2,2,2,...", 1, 2, 2, 2);

    // Real refresh rates: ares's NTSC and PAL. Drift shows as a rare 1 (or
    // 3); never a skip, never a stall.
    {
        sim_t s = { .name = "30 fps on 59.826 Hz", .fps = 30, .hz = 59.826, .frames = 1000,
                    .loop = 1000 / 30.0, .start = 0.0005, .vblanks = 59826 / 10 };
        simulate(&s, &res);
        print_holds(s.name, &res, 1);
        int h[6]; holds(&res, 1, h);
        check(res.skipped == 0 && h[3] + h[4] + h[5] == 0 && h[1] <= res.num_shown / 100, s.name, "drift only");
    }

    // The seam: the hard clip (94 frames, audio 21.9 ms shorter) and
    // 2014-05-11 (170 frames, audio 22.2 ms longer).
    seam("seam, audio 21.9 ms shorter", 94, -0.0219);
    seam("seam, audio 22.2 ms longer", 170, +0.0222);

    // A late decoder: frames 40..49 only arrive at frame 50's time. The
    // frame on screen is held until they do (nothing else to show), then the
    // newest due is shown, the rest let go, and the cadence resumes at once.
    {
        const char *name = "late decoder";
        sim_t s = { .name = name, .fps = 30, .hz = 60, .frames = 1000, .loop = 1000 / 30.0,
                    .start = 0.0005, .vblanks = 300, .late_from = 40, .late_to = 50, .late_at = 50 / 30.0 };
        simulate(&s, &res);
        print_holds(name, &res, 1);
        int first_after = -1;
        for (int i = 0; i < res.num_shown; i++) {
            if (res.shown[i].index >= 40) { first_after = i; break; }
        }
        bool resumed = first_after >= 0;
        for (int i = first_after + 1; resumed && i < res.num_shown; i++) {
            if (res.shown[i].held != 2) resumed = false;
        }
        printf("SYNC %s: frame %d held %d vblanks waiting; then %d let go, frame %d shown, then every frame held 2: %s\n",
            name, first_after > 0 ? res.shown[first_after - 1].index : -1,
            first_after > 0 ? res.shown[first_after - 1].held : 0, res.skipped,
            first_after >= 0 ? res.shown[first_after].index : -1, resumed ? "yes" : "no");
        check(first_after > 0 && res.shown[first_after - 1].index == 39, name, "the frame before the late ones held");
        check(first_after >= 0 && res.shown[first_after].index >= 49, name, "caught up to the newest due");
        check(res.skipped >= 9, name, "the late frames already past were let go");
        check(resumed, name, "the cadence resumed");
    }

    // The first pass: the audio's first sample comes out 150 ms after vblank 0
    // (a little more: not exactly on a vblank). Before that the audio's time
    // is negative: nothing is due, nothing is shown; frame 0 appears at the
    // first vblank at or after the first sample.
    {
        const char *name = "first pass, audio 150 ms away";
        sim_t s = { .name = name, .fps = 30, .hz = 60, .frames = 1000, .loop = 1000 / 30.0,
                    .start = 0.1503, .vblanks = 120 };
        simulate(&s, &res);
        int first = res.num_shown > 0 ? res.shown[0].first_vblank : -1;
        double lag = first / 60.0 - s.start;
        printf("SYNC %s: frame %d appears at vblank %d, %.1f ms after the first sample; held %d, then %d\n",
            name, res.num_shown > 0 ? res.shown[0].index : -1, first, lag * 1000,
            res.num_shown > 0 ? res.shown[0].held : 0, res.num_shown > 1 ? res.shown[1].held : 0);
        check(res.num_shown > 0 && res.shown[0].index == 0, name, "frame 0 first");
        check(lag >= 0 && lag < 1 / 60.0, name, "frame 0 with its first sample (within a vblank)");
        check(res.shown[0].held == 2, name, "frame 0 held 2");
    }

    // Latencies: a long audio buffer and a deep display queue change when
    // frames are decided, not which frame is on screen when.
    same_with_latencies((sim_t){ .name = "30 fps on 60 Hz", .fps = 30, .hz = 60, .frames = 1000,
                                 .loop = 1000 / 30.0, .start = 0.0005, .vblanks = 240 });
    same_with_latencies((sim_t){ .name = "30 fps on 50 Hz", .fps = 30, .hz = 50, .frames = 1000,
                                 .loop = 1000 / 30.0, .start = 0.0005, .vblanks = 200 });
    same_with_latencies((sim_t){ .name = "seam, audio 21.9 ms shorter", .fps = 30, .hz = 60, .frames = 94,
                                 .loop = 94 / 30.0 - 0.0219, .start = 0.0005, .vblanks = 1128 });
    same_with_latencies((sim_t){ .name = "seam, audio 22.2 ms longer", .fps = 30, .hz = 60, .frames = 170,
                                 .loop = 170 / 30.0 + 0.0222, .start = 0.0005, .vblanks = 2040 });
    same_with_latencies((sim_t){ .name = "first pass, audio 150 ms away", .fps = 30, .hz = 60,
                                 .frames = 1000, .loop = 1000 / 30.0, .start = 0.1503, .vblanks = 120 });

    start_arithmetic("NTSC", 59.826);
    start_arithmetic("PAL", 50);
    start_arithmetic("60 Hz", 60);
    start_chosen();

    printf("SYNC TEST %s\n", failures ? "FAILED" : "PASSED");
    return failures;
}
