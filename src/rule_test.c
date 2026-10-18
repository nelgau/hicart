#include <stdio.h>
#include <stdbool.h>
#include <string.h>
#include <math.h>

#include "vine_rule.h"
#include "rule_test.h"

// The rule's tests (make rule-test): made-up timings, no decoder, no sound,
// no display. Each test is a small simulation of the player: a display that
// refreshes at hz, a sound that starts at a given moment and loops every
// `loop` seconds, and pictures 0..frames-1 that loop too, each available
// (decoded) from some moment on. At every vblank the picture on screen is
// decided exactly as the Vine decides it (src/vine.c, vine_advance): take
// the next picture while it's due by the sound's time at that vblank, the
// newest one wins, the ones passed over are let go. Then it checks what came
// out: how long each picture stayed on screen, which were let go, when the
// first one appeared.
//
// It prints a RULE line per test and RULE TEST PASSED (or FAILED).

#define MAX_SHOWN   4096

typedef struct {
    const char *name;
    double fps, hz;
    int frames;         // pictures per pass
    double loop;        // the sound's loop, seconds
    double start;       // when the sound's first sample comes out, seconds after vblank 0
    int vblanks;        // how long to run
    // A late decoder: pictures [late_from, late_to) of the first pass are
    // only available from late_at (seconds after vblank 0); 0: none late.
    int late_from, late_to;
    double late_at;
} sim_t;

typedef struct {
    int index, pass;    // the picture
    int pass_no;        // which pass of the clip, counting from 0
    int first_vblank;   // when it went on screen
    int held;           // vblanks on screen
} shown_t;

typedef struct {
    shown_t shown[MAX_SHOWN];
    int num_shown;
    int skipped;                // pictures let go without being shown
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

// The sound's place at time `now` (seconds after vblank 0), with its pass
// bit as the Vine keeps it: flipped each time the heard time goes down.
static rule_sound_t sound_at(const sim_t *s, double now, double *last, int *pass) {
    double t = now - s->start;              // seconds since its first sample came out
    double in_loop = t < 0 ? t : fmod(t, s->loop);
    if (in_loop < *last - s->loop / 2) {
        *pass = !*pass;
    }
    *last = in_loop;
    return (rule_sound_t){ in_loop, *pass, s->loop };
}

static void simulate(const sim_t *s, result_t *r) {
    memset(r, 0, sizeof(*r));
    bool has_current = false;
    rule_picture_t current = {0}, next = { 0, 0 };
    int current_pass_no = 0, next_pass_no = 0;
    double last = -1e9;
    int sound_pass = 0;

    for (int vb = 0; vb < s->vblanks; vb++) {
        double now = vb / s->hz;
        // The picture decided now appears at the next vblank, so it's judged
        // by the sound's time then (the renderer's lead).
        double appears = (vb + 1) / s->hz;
        rule_sound_t sound = sound_at(s, appears, &last, &sound_pass);
        int became = 0;
        while (available(s, next_pass_no, next.index, now) && rule_due(next, sound, s->fps)) {
            if (became > 0 && r->skipped < 64) {
                // It came due and went in the same moment: never on screen.
                r->skipped_index[r->skipped] = current.index;
                r->skipped_pass_no[r->skipped] = current_pass_no;
                r->skipped++;
                r->num_shown--;
            }
            current = next;
            current_pass_no = next_pass_no;
            has_current = true;
            int after = (next.index + 1) % s->frames;
            next = rule_place_after(current, after);
            next_pass_no = current_pass_no + (after == 0);
            if (r->num_shown < MAX_SHOWN) {
                r->shown[r->num_shown++] = (shown_t){ current.index, current.pass, current_pass_no, vb + 1, 0 };
            }
            became++;
        }
        if (has_current && r->num_shown > 0) {
            // What's on screen during the field starting at vblank vb + 1.
            r->shown[r->num_shown - 1].held++;
        }
    }
    // The last one is still on screen: its hold isn't over.
    if (r->num_shown > 0) r->num_shown--;
}

static void check(bool ok, const char *name, const char *what) {
    if (!ok) {
        printf("RULE %s: %s FAIL\n", name, what);
        failures++;
    }
}

// Holds of the pictures shown from `from` on, as a histogram 0..5+.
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
    printf("RULE %s: %d shown, %d let go; held 1:%d 2:%d 3:%d 4:%d 5+:%d\n",
        name, r->num_shown - from, r->skipped, h[1], h[2], h[3], h[4], h[5]);
}

static result_t res;

// Steady cadence: from the second picture on, every hold is one of `allowed`
// and the holds repeat with period `period`, summing to `sum` over a period.
static void cadence(const char *name, double fps, double hz, const char *pattern,
                    int period, int sum, int lo, int hi) {
    sim_t s = { .name = name, .fps = fps, .hz = hz, .frames = 1000, .loop = 1000 / fps,
                .start = 0.0005, .vblanks = (int)(hz * 4) };
    simulate(&s, &res);
    print_holds(name, &res, 1);
    check(res.skipped == 0, name, "a picture was let go");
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
    printf("RULE %s: first holds", name);
    for (int i = 1; i < 10 && i < res.num_shown; i++) printf(" %d", res.shown[i].held);
    printf(" (want %s)\n", pattern);
}

// The seam: audio `mismatch` seconds longer (positive) or shorter than the
// video's frames / fps, over several passes, 30 fps on 60 Hz. Every picture
// away from the seam is held 2; at each seam only the last picture or two of
// the pass change, by at most what the mismatch is worth: audio shorter, the
// last picture is cut short or let go; audio longer, it's held longer (there
// is no picture for that stretch of sound).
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
    printf("RULE %s: %d passes; away from the seam %d held other than 2; at the seams %d changed "
        "(longest %d vblanks), %d let go; last pictures per seam:",
        name, passes, away, at_seam, max_seam, res.skipped);
    for (int i = 1; i < res.num_shown; i++) {
        if (res.shown[i].index == frames - 1) printf(" %d", res.shown[i].held);
    }
    printf("\n");
    check(away == 0, name, "a picture away from the seam held other than 2");
    check(skips_at_seam, name, "a picture away from the seam was let go");
    // Every pass shows frame 0.
    int zeros = 0;
    for (int i = 0; i < res.num_shown; i++) zeros += res.shown[i].index == 0;
    check(zeros >= passes, name, "a pass didn't show frame 0");
    double extra = fabs(mismatch) * hz;     // vblanks the mismatch is worth
    check(max_seam <= 2 + (int)ceil(extra), name, "the seam held longer than the mismatch accounts for");
    check(mismatch < 0 || res.skipped == 0, name, "audio longer, yet a picture was let go");
}

int hi_rule_test(void) {
    failures = 0;

    // Places: the pass bit flips when the index goes down, only then.
    rule_picture_t a = { 92, 0 };
    rule_picture_t b = rule_place_after(a, 93);
    rule_picture_t c = rule_place_after(b, 0);
    rule_picture_t d = rule_place_after(c, 1);
    check(b.pass == 0 && c.pass == 1 && d.pass == 1, "places", "the pass bit");
    // The wrap, both ways (94 frames at 30 fps, a 3.1 s loop).
    rule_sound_t end = { 3.09, 0, 3.1 }, begin = { 0.02, 1, 3.1 };
    check(!rule_due((rule_picture_t){ 0, 1 }, end, 30), "places", "frame 0 of the next pass, sound not wrapped yet");
    check(rule_due((rule_picture_t){ 93, 0 }, begin, 30), "places", "the old pass's last picture, sound wrapped");
    check(rule_due((rule_picture_t){ 0, 1 }, (rule_sound_t){ 3.105, 0, 3.1 }, 30), "places",
        "frame 0 of the next pass, the sound past its loop's end at the moment it appears");
    printf("RULE places: pass bits and the wrap both ways checked\n");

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

    // A late decoder: pictures 40..49 only arrive at picture 50's time. The
    // picture on screen is held until they do (nothing else to show), then the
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
        printf("RULE %s: picture %d held %d vblanks waiting; then %d let go, picture %d shown, then every picture held 2: %s\n",
            name, first_after > 0 ? res.shown[first_after - 1].index : -1,
            first_after > 0 ? res.shown[first_after - 1].held : 0, res.skipped,
            first_after >= 0 ? res.shown[first_after].index : -1, resumed ? "yes" : "no");
        check(first_after > 0 && res.shown[first_after - 1].index == 39, name, "the picture before the late ones held");
        check(first_after >= 0 && res.shown[first_after].index >= 49, name, "caught up to the newest due");
        check(res.skipped >= 9, name, "the late pictures already past were let go");
        check(resumed, name, "the cadence resumed");
    }

    // The first pass: the sound's first sample comes out 150 ms after vblank 0
    // (a little more: not exactly on a vblank). Before that the sound's time
    // is negative: nothing is due, nothing is shown; frame 0 appears at the
    // first vblank at or after the first sample.
    {
        const char *name = "first pass, sound 150 ms away";
        sim_t s = { .name = name, .fps = 30, .hz = 60, .frames = 1000, .loop = 1000 / 30.0,
                    .start = 0.1503, .vblanks = 120 };
        simulate(&s, &res);
        int first = res.num_shown > 0 ? res.shown[0].first_vblank : -1;
        double lag = first / 60.0 - s.start;
        printf("RULE %s: frame %d appears at vblank %d, %.1f ms after the first sample; held %d, then %d\n",
            name, res.num_shown > 0 ? res.shown[0].index : -1, first, lag * 1000,
            res.num_shown > 0 ? res.shown[0].held : 0, res.num_shown > 1 ? res.shown[1].held : 0);
        check(res.num_shown > 0 && res.shown[0].index == 0, name, "frame 0 first");
        check(lag >= 0 && lag < 1 / 60.0, name, "frame 0 with its first sample (within a vblank)");
        check(res.shown[0].held == 2, name, "frame 0 held 2");
    }

    printf("RULE TEST %s\n", failures ? "FAILED" : "PASSED");
    return failures;
}
