#include <stdio.h>
#include <malloc.h>
#include <libdragon.h>

#include "core/boot.h"
#include "stream/hi_stream.h"
#include "io/card_disk.h"
#include "io/io.h"
#include "sd/sd_card.h"

// The stream test (build/hicart-stream-test.z64, make ares-test-stream):
// reads files through streams (hi_stream.h) and compares every byte with the
// same file read through FatFs (VINES.md step 3: prove the cache before
// anything uses it). Prints a STREAM line per check, then STREAM TEST PASSED
// or FAILED, what the card saw, and DONE.

// Each test starts from the same seed (seed_rand), so what one test draws
// doesn't depend on another: the try_read test's reads, for one, depend on
// timing (how much the stream's reads have cached when each read comes).
// Cache size for every test: 16 slots, 64 KB (the reader-goes-back and seek
// tests, 4-6, depend on it). The seek tests jump to SEEK_TEST_UNIT, outside
// a run of 16 from the start (and its end).
#define BACK_TEST_SLOTS         16
#define SEEK_TEST_UNIT          18

static uint32_t rng;
static void seed_rand(void) {
    rng = 12345;
}
static uint32_t next_rand(void) {
    rng = rng * 1103515245u + 12345u;
    return rng >> 8;
}

static uint8_t *read_reference(const char *name, uint32_t *size) {
    char path[128];
    snprintf(path, sizeof(path), CARD_DISK_PREFIX "%s", name);
    FILE *f = fopen(path, "rb");
    assertf(f, "stream test: can't open %s", path);
    setvbuf(f, NULL, _IONBF, 0);
    fseek(f, 0, SEEK_END);
    *size = ftell(f);
    fseek(f, 0, SEEK_SET);
    uint8_t *data = malloc(*size);
    assertf(data, "stream test: no memory for %s", name);
    size_t n = fread(data, 1, *size, f);
    assertf(n == *size, "stream test: short read on %s", name);
    fclose(f);
    return data;
}

static int check(const char *what, const uint8_t *got, const uint8_t *want, uint32_t offset, int len) {
    for (int i = 0; i < len; i++) {
        if (got[i] != want[offset + i]) {
            printf("STREAM FAIL %s: byte %lu is %02x, want %02x\n", what, offset + i, got[i], want[offset + i]);
            return 1;
        }
    }
    return 0;
}

static void report(const char *what, hi_stream_t *s) {
    hi_stream_stats_t st = hi_stream_stats(s);
    printf("STREAM %s: extents=%lu transfers=%lu sectors=%lu blocking=%lu try_misses=%lu trace=%08lx\n",
        what, st.extents, st.transfers, st.sectors, st.blocking, st.try_misses, st.trace);
}

static int test_file(const char *name) {
    // The streams open it by its whole path, volume and all (io/file.h); the
    // report names it as the list does.
    char path[128];
    snprintf(path, sizeof(path), CARD_DISK_PREFIX "%s", name);
    uint32_t size;
    uint8_t *ref = read_reference(name, &size);
    uint8_t *buf = malloc(BACK_TEST_SLOTS * HI_STREAM_UNIT);   // test 4 reads the whole cache
    int fails = 0;

    // The streams' cache memory (hi_stream.h): one stream is open at a time,
    // and each test's stream uses the same memory.
    uint8_t *slots = memalign(HI_STREAM_SLOTS_ALIGN, HI_STREAM_SLOTS_SIZE(BACK_TEST_SLOTS));
    assertf(slots, "stream test: out of memory for the slots");
    const hi_stream_parms_t parms = { .slots = slots, .num_slots = BACK_TEST_SLOTS };

    // 1. Blocking reads: in order, with odd sizes, twice round the file.
    {
        seed_rand();
        hi_stream_t *s = hi_stream_open(path, &parms);
        assertf(hi_stream_size(s) == size, "stream test: %s size %lu, FatFs says %lu",
            name, hi_stream_size(s), size);
        for (int pass = 0; pass < 2; pass++) {
            uint32_t off = 0;
            while (off < size) {
                int len = 1 + next_rand() % 9000;
                int n = hi_stream_read(s, off, buf, len);
                int want = size - off < (uint32_t)len ? (int)(size - off) : len;
                if (n != want) {
                    printf("STREAM FAIL %s read: %d bytes at %lu, want %d\n", name, n, off, want);
                    fails++;
                    break;
                }
                fails += check(name, buf, ref, off, n);
                off += n;
            }
        }
        report("read", s);
        hi_stream_close(s);
    }

    // 2. Blocking reads at random offsets (like a codec seeking around).
    {
        seed_rand();
        hi_stream_t *s = hi_stream_open(path, &parms);
        for (int i = 0; i < 300 && !fails; i++) {
            uint32_t off = next_rand() % size;
            int len = 1 + next_rand() % 6000;
            int n = hi_stream_read(s, off, buf, len);
            fails += check(name, buf, ref, off, n);
        }
        report("random", s);
        hi_stream_close(s);
    }

    // 3. Non-blocking reads fed by the stream's reads, three times round the file,
    //    rewinding at the end like a looping decoder. After the first pass,
    //    the start should already be cached when the reader comes round. A
    //    read that misses is retried with the same size.
    {
        seed_rand();
        hi_stream_t *s = hi_stream_open(path, &parms);
        int wrap_hits = 0, wraps = 0;
        for (int pass = 0; pass < 3 && !fails; pass++) {
            uint32_t off = 0;
            bool first = true;
            int len = 0;
            while (off < size && !fails) {
                if (len == 0) {
                    len = 1 + next_rand() % 3000;
                }
                int n = hi_stream_try_read(s, off, buf, len);
                if (first && pass > 0) {
                    wraps++;
                    wrap_hits += n > 0;
                }
                first = false;
                if (n == 0) {
                    if (!io_poll() && !io_busy()) {
                        printf("STREAM FAIL %s: miss at %lu but the I/O layer had nothing to do\n", name, off);
                        fails++;
                    }
                    continue;
                }
                fails += check(name, buf, ref, off, n);
                off += n;
                len = 0;
                // Some prefetch in between, as the player would.
                io_poll();
            }
        }
        printf("STREAM %s: start cached at %d of %d rewinds\n", name, wrap_hits, wraps);
        report("try_read", s);
        hi_stream_close(s);
    }

    // 4. The reader goes back past what a read's reservation dropped
    //    (VINES.md, "Reserved slots"). Fill the cache from the start; move
    //    the reader on a few units, so the stream submits a read for the
    //    run's end, reserving its slot by dropping the first unit; let the
    //    card start reading it; then move the reader back to the start. The
    //    start is no longer in the run, so that's a seek: the read is
    //    canceled (its units never land: the stream's transfers don't count
    //    it), the run starts over at the start, and it fills again from there.
    if (size > (BACK_TEST_SLOTS + 1) * HI_STREAM_UNIT) {
        hi_stream_t *s = hi_stream_open(path, &parms);
        hi_stream_try_read(s, 0, buf, 1);
        while (io_poll() || io_busy()) {}
        uint32_t transfers = hi_stream_stats(s).transfers;
        hi_stream_try_read(s, 4 * HI_STREAM_UNIT, buf, 1);
        bool started = io_poll() && io_busy();                 // the card read starts
        int at_start = hi_stream_try_read(s, 0, buf, 1);        // the seek: the run starts over
        // The first call that does anything: the canceled read ends, its
        // data discarded. Nothing of the new run's has landed yet.
        while (!io_poll()) {}
        uint32_t after_cancel = hi_stream_stats(s).transfers;
        while (io_poll() || io_busy()) {}
        int len = BACK_TEST_SLOTS * HI_STREAM_UNIT;
        int n = hi_stream_try_read(s, 0, buf, len);
        if (!started || at_start != 0 || after_cancel != transfers || n != len) {
            printf("STREAM FAIL %s back: started=%d, %d at the start when it went back, "
                "transfers %lu -> %lu, %d of %d cached at 0 after\n",
                name, started, at_start, transfers, after_cancel, n, len);
            fails++;
        } else {
            fails += check(name, buf, ref, 0, n);
        }
        report("back", s);
        hi_stream_close(s);
    }

    // 5, 6. The reader seeks outside the run while a transfer is under way:
    //    5 while the card reads, 6 while the copy runs. Fill the cache from
    //    the start; move the reader on, so the stream submits a read for the
    //    run's end; then (6: after one more step, which starts the copy) seek
    //    to SEEK_TEST_UNIT. The run must start over there at once, the read
    //    be canceled (its units thrown away: the stream's transfers don't
    //    count it), and the new run fill correctly afterwards, including slot
    //    0, where in 6 the canceled copy was landing: the cancel waits for
    //    it, so nothing lands there after.
    if (size > (SEEK_TEST_UNIT + 1) * HI_STREAM_UNIT) {
        for (int copying = 0; copying <= 1 && !fails; copying++) {
            const char *what = copying ? "seek while copying" : "seek while reading";
            hi_stream_t *s = hi_stream_open(path, &parms);
            hi_stream_try_read(s, 0, buf, 1);
            while (io_poll() || io_busy()) {}
            hi_stream_try_read(s, 4 * HI_STREAM_UNIT, buf, 1);
            uint32_t transfers = hi_stream_stats(s).transfers;
            bool ok = io_poll() && io_busy();                   // the card read starts
            if (copying) {
                while (ok && !io_poll()) {}                     // the card read ends, the copy starts
                ok = ok && io_busy();
            }
            uint32_t seek = SEEK_TEST_UNIT * HI_STREAM_UNIT;
            int at_seek = hi_stream_try_read(s, seek, buf, 1);  // the seek: the run starts over
            // The first call that does anything: while reading, the canceled
            // read ends; while copying, the cancel already waited for the
            // copy, and this admits the new run's read. Either way nothing of
            // the new run's has landed yet.
            while (!io_poll()) {}
            int still = hi_stream_try_read(s, seek, buf, 1);
            uint32_t after = hi_stream_stats(s).transfers;
            ok = ok && at_seek == 0 && still == 0 && after == transfers;
            while (ok && (io_poll() || io_busy())) {}
            int len = BACK_TEST_SLOTS * HI_STREAM_UNIT;
            if (len > (int)(size - seek)) len = size - seek;    // the new run, to the end of the file
            int n = ok ? hi_stream_try_read(s, seek, buf, len) : 0;
            if (!ok || n != len) {
                printf("STREAM FAIL %s %s: transfers %lu -> %lu, %d/%d at the seek, "
                    "%d of %d cached after\n",
                    name, what, transfers, after, at_seek, still, n, len);
                fails++;
            } else {
                fails += check(name, buf, ref, seek, n);
            }
            report(copying ? "seek-copying" : "seek-reading", s);
            hi_stream_close(s);
        }
    }

    free(slots);
    free(buf);
    free(ref);
    printf("STREAM %s %s (%lu bytes)\n", name, fails ? "FAILED" : "ok", size);
    return fails;
}

int main(void) {
    boot();
    console_init();

    const char *names[] = {
        "vines/ntsc/2013-06-21.huXPjbKqlra.m1v",
        "vines/ntsc/2013-06-21.huXPjbKqlra.wav64",
        "frag.bin",     // in 4 pieces on the card (make-stream-test-image.sh)
    };
    int fails = 0;
    for (int i = 0; i < 3; i++) {
        fails += test_file(names[i]);
    }
    printf("STREAM TEST %s\n", fails ? "FAILED" : "PASSED");

    sd_report();
    printf("DONE\n");
}
