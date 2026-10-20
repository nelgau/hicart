// Host tests for the I/O layer (src/io/io.c): its order, a transfer's life,
// cancel in each state, and its asserts, against a fake card whose reads and
// copies finish when the test says so. make io-test-host; prints IO TEST
// PASSED or FAILED.

#include <setjmp.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "io/io.h"
#include "sd/sd_card.h"

// --------------------------------------------------------------------------
// Checks, and expected asserts

static int failures;

static void check(bool ok, const char *what) {
    if (!ok) {
        printf("  FAILED: %s\n", what);
        failures++;
    }
}

static jmp_buf assert_jump;
static bool expecting_assert;

void host_assert_failed(const char *file, int line, const char *cond, const char *fmt, ...) {
    if (expecting_assert) {
        expecting_assert = false;
        longjmp(assert_jump, 1);
    }
    va_list ap;
    va_start(ap, fmt);
    printf("%s:%d: assert failed: %s: ", file, line, cond);
    vprintf(fmt, ap);
    printf("\nIO TEST FAILED\n");
    va_end(ap);
    exit(1);
}

// The statement must assert, and the assert must come before it changes
// anything (every assert in io.c does).
#define EXPECT_ASSERT(stmt, what) do {                  \
        expecting_assert = true;                        \
        if (setjmp(assert_jump) == 0) {                 \
            stmt;                                       \
            expecting_assert = false;                   \
            check(false, "asserts: " what);             \
        }                                               \
    } while (0)

// --------------------------------------------------------------------------
// The fake card: a read or a copy finishes when the test says so

static struct {
    bool reading, read_finished;
    bool copying, copy_finished;
    uint32_t sector, count;
    void *dst;
    int reads, copies;          // how many were started
} card;

void sd_read_start(sd_read_t *r, uint32_t sector, uint32_t count) {
    *r = (sd_read_t){ .sector = sector, .count = count };
    card.reading = true;
    card.read_finished = false;
    card.sector = sector;
    card.count = count;
    card.reads++;
}

bool sd_read_ready(sd_read_t *r) {
    if (card.reading && card.read_finished) {
        card.reading = false;
        r->done = true;
    }
    return r->done;
}

void sd_read_dma_start(sd_read_t *r, void *dst, uint32_t first, uint32_t n) {
    (void)r; (void)first; (void)n;
    card.copying = true;
    card.copy_finished = false;
    card.dst = dst;
    card.copies++;
}

static void finish_copy(void);

// Waiting for a copy: it finishes now.
void sd_read_dma_wait(sd_read_t *r) {
    (void)r;
    if (card.copying) {
        finish_copy();
        card.copying = false;
    }
}

bool sd_read_dma_ready(sd_read_t *r) {
    (void)r;
    if (card.copying && card.copy_finished) {
        card.copying = false;
        return true;
    }
    return !card.copying;
}

// The card read finishes.
static void finish_read(void) {
    card.read_finished = true;
}

// The copy finishes: the sectors land in dst (each byte is the low byte of
// the first sector, so a test can see whose data it is).
static void finish_copy(void) {
    memset(card.dst, (int)(card.sector & 0xff), card.count * 512);
    card.copy_finished = true;
}

// --------------------------------------------------------------------------
// Transfers, and who heard back

static uint8_t memory[4][2 * 512];

static io_transfer_t *heard[8];         // done, in the order they were told
static int num_heard;

static void on_done(void *ctx, io_transfer_t *t) {
    (void)ctx;
    heard[num_heard++] = t;
}

// A new transfer of two sectors from sector, into memory[i].
static io_transfer_t make(uint32_t sector, int i) {
    return (io_transfer_t){ .first_sector = sector, .num_sectors = 2,
        .dst = memory[i], .done = on_done };
}

// The next transfer goes through, one io_poll per part: admitted, the card
// read, the copy, done.
static void run_one(void) {
    check(io_poll(), "a waiting transfer is admitted");
    finish_read();
    check(io_poll(), "the card read done starts the copy");
    finish_copy();
    check(io_poll(), "the copy done is delivered");
}

static void start(const char *name) {
    printf("%s\n", name);
    num_heard = 0;
    card = (typeof(card)){0};
}

// Every test ends with nothing waiting and nothing under way.
static void finish(void) {
    check(!io_busy(), "nothing under way at the end");
    check(!io_poll(), "nothing waiting at the end");
}

// --------------------------------------------------------------------------
// The tests

static void test_one_thing_per_call(void) {
    start("one thing per call");
    io_transfer_t a = make(100, 0);
    io_submit(&a, 1);
    check(a.io.state == IO_WAITING, "submitted: waiting");
    check(!io_busy(), "waiting isn't under way");
    check(io_poll(), "admits");
    check(a.io.state == IO_ADMITTED && io_busy(), "admitted, under way");
    check(card.reads == 1 && card.sector == 100 && card.count == 2, "the card reads its sectors");
    check(!io_poll(), "the card read isn't done: nothing to do");
    finish_read();
    check(io_poll(), "the card read done: the copy starts");
    check(card.copies == 1 && card.dst == memory[0], "copying into its memory");
    check(num_heard == 0, "not told before the copy is done");
    check(!io_poll(), "the copy isn't done: nothing to do");
    finish_copy();
    check(io_poll(), "the copy done: delivered");
    check(num_heard == 1 && heard[0] == &a && a.io.state == IO_DONE, "told once, done");
    check(memory[0][0] == 100 && memory[0][1023] == 100, "its data is in its memory");
    finish();
}

static void test_lowest_key_first(void) {
    start("the lowest key first, ties in submission order");
    io_transfer_t a = make(1, 0), b = make(2, 1), c = make(3, 2);
    io_submit(&a, 5);
    io_submit(&b, 3);
    io_submit(&c, 3);
    run_one();
    run_one();
    run_one();
    check(num_heard == 3 && heard[0] == &b && heard[1] == &c && heard[2] == &a,
        "b (3), then c (3, submitted after b), then a (5)");
    finish();
}

static void test_key_0_goes_next(void) {
    start("key 0 goes next, after what's on the card");
    io_transfer_t a = make(1, 0), b = make(2, 1), urgent = make(3, 2);
    io_submit(&a, 7);
    io_submit(&b, 8);
    check(io_poll(), "a admitted");
    io_submit(&urgent, 0);
    finish_read();
    io_poll();
    finish_copy();
    io_poll();
    run_one();
    run_one();
    check(num_heard == 3 && heard[0] == &a && heard[1] == &urgent && heard[2] == &b,
        "a (already on the card), then the key-0 one, then b");
    finish();
}

static void test_set_key(void) {
    start("a waiting transfer's key moves; an admitted one's doesn't matter");
    io_transfer_t a = make(1, 0), b = make(2, 1);
    io_submit(&a, 9);
    io_submit(&b, 5);
    io_set_key(&a, 1);
    check(a.io.key == 1, "the waiting one's key is set");
    check(io_poll(), "admits");
    check(a.io.state == IO_ADMITTED, "a goes first, by its new key");
    io_set_key(&a, 100);
    check(a.io.key == 1, "admitted: setting its key does nothing");
    finish_read();
    io_poll();
    finish_copy();
    io_poll();
    run_one();
    check(num_heard == 2 && heard[0] == &a && heard[1] == &b, "a, then b");
    finish();
}

static io_transfer_t follow;

static void on_done_submitting(void *ctx, io_transfer_t *t) {
    (void)ctx;
    heard[num_heard++] = t;
    check(t->io.state == IO_DONE, "in its callback: done");
    check(!io_busy(), "in its callback: the slot is free (the DMA engine is idle)");
    EXPECT_ASSERT(io_poll(), "io_poll from inside a callback");
    follow = make(9, 1);
    io_submit(&follow, 4);
    check(follow.io.state == IO_WAITING, "a callback may submit");
}

static void test_callback_rules(void) {
    start("a callback: the slot free, no io_poll, may submit");
    io_transfer_t a = make(1, 0);
    a.done = on_done_submitting;
    io_submit(&a, 1);
    run_one();
    check(num_heard == 1 && heard[0] == &a, "a told");
    check(!io_busy(), "the follow-up waits, not yet admitted (one thing per call)");
    run_one();
    check(num_heard == 2 && heard[1] == &follow, "then the follow-up");
    finish();
}

static void test_cancel_waiting(void) {
    start("cancel while waiting: gone");
    io_transfer_t a = make(1, 0), b = make(2, 1);
    io_submit(&a, 1);
    io_submit(&b, 2);
    io_cancel(&b);
    check(b.io.state == IO_CANCELLED, "cancelled");
    run_one();
    check(num_heard == 1 && heard[0] == &a, "only a told");
    check(card.reads == 1, "b never reached the card");
    finish();
}

static void test_cancel_on_the_card(void) {
    start("cancel on the card: its data discarded, its memory reusable at once");
    io_transfer_t a = make(1, 0);
    io_submit(&a, 1);
    io_poll();
    io_cancel(&a);
    check(a.io.state == IO_CANCELLED, "cancelled at once");
    a = make(2, 0);                                     // the same memory, a new transfer
    io_submit(&a, 1);
    check(a.io.state == IO_WAITING, "a new transfer in the same memory waits");
    check(!io_poll(), "the cancelled card read isn't done: nothing to do");
    finish_read();
    check(io_poll(), "the card read done: its data is discarded");
    check(card.copies == 0, "no copy");
    check(!io_busy(), "the slot is free");
    run_one();
    check(num_heard == 1 && heard[0] == &a && card.sector == 2, "only the new transfer told");
    finish();
}

static void test_cancel_copying(void) {
    start("cancel while copying: waits for the copy, nobody told, the memory quiet after");
    io_transfer_t a = make(1, 0), b = make(2, 1);
    memset(memory[0], 0, sizeof(memory[0]));
    io_stats_t before = io_stats();
    io_submit(&a, 1);
    io_submit(&b, 2);
    io_poll();
    finish_read();
    io_poll();
    check(card.copying, "a's copy is under way");
    io_cancel(&a);
    check(a.io.state == IO_CANCELLED, "cancelled");
    check(!card.copying && memory[0][0] == 1, "the copy ended inside the cancel");
    check(!io_busy(), "the slot is free when the cancel returns");
    check(io_stats().cancel_waits == before.cancel_waits + 1, "the wait is counted");
    memset(memory[0], 0, sizeof(memory[0]));
    run_one();
    check(num_heard == 1 && heard[0] == &b, "a never told; b goes next");
    check(memory[0][0] == 0, "nothing writes a's memory after its cancel");
    finish();
}

static void test_submitted_once(void) {
    start("submitted once; done and cancelled are final");
    io_transfer_t a = make(1, 0), b = make(2, 1);
    io_submit(&a, 1);
    EXPECT_ASSERT(io_submit(&a, 1), "submitting a waiting transfer");
    run_one();
    EXPECT_ASSERT(io_submit(&a, 1), "submitting a done transfer");
    io_submit(&b, 1);
    io_cancel(&b);
    EXPECT_ASSERT(io_submit(&b, 1), "submitting a cancelled transfer");
    io_transfer_t none = make(3, 2), many = make(4, 3);
    none.num_sectors = 0;
    many.num_sectors = SD_BUFFER_SECTORS + 1;
    EXPECT_ASSERT(io_submit(&none, 1), "0 sectors");
    EXPECT_ASSERT(io_submit(&many, 1), "more sectors than the SD buffer holds");
    finish();
}

static void test_cancel_leaves_finished_alone(void) {
    start("cancel leaves new, done and cancelled transfers alone");
    io_transfer_t a = make(1, 0), b = make(2, 1);
    io_cancel(&a);
    check(a.io.state == IO_NEW, "new stays new");
    io_submit(&a, 1);
    run_one();
    io_cancel(&a);
    check(a.io.state == IO_DONE, "done stays done");
    io_submit(&b, 1);
    io_cancel(&b);
    io_cancel(&b);
    check(b.io.state == IO_CANCELLED, "cancelled stays cancelled");
    finish();
}

static void test_move_admitted(void) {
    start("io_move_admitted: the admitted transfer goes on, nothing is admitted");
    io_transfer_t a = make(1, 0), b = make(2, 1);
    io_submit(&a, 1);
    check(!io_move_admitted(), "nothing admitted: nothing to do (a waits)");
    check(a.io.state == IO_WAITING, "a still waits");
    io_poll();
    io_submit(&b, 0);
    finish_read();
    check(io_move_admitted(), "the card read done: the copy starts");
    finish_copy();
    check(io_move_admitted(), "the copy done: delivered");
    check(num_heard == 1 && heard[0] == &a, "a told");
    check(!io_busy() && !io_move_admitted(), "the card is idle, and b wasn't admitted");
    check(b.io.state == IO_WAITING, "b still waits");
    run_one();
    check(num_heard == 2 && heard[1] == &b, "io_poll admits b");
    finish();
}

static void on_done_moving(void *ctx, io_transfer_t *t) {
    (void)ctx;
    heard[num_heard++] = t;
    EXPECT_ASSERT(io_move_admitted(), "io_move_admitted from inside a callback");
}

static void test_move_admitted_not_in_callbacks(void) {
    start("io_move_admitted isn't for callbacks either");
    io_transfer_t a = make(1, 0);
    a.done = on_done_moving;
    io_submit(&a, 1);
    run_one();
    check(num_heard == 1, "a told");
    finish();
}

int main(void) {
    test_one_thing_per_call();
    test_lowest_key_first();
    test_key_0_goes_next();
    test_set_key();
    test_callback_rules();
    test_cancel_waiting();
    test_cancel_on_the_card();
    test_cancel_copying();
    test_submitted_once();
    test_cancel_leaves_finished_alone();
    test_move_admitted();
    test_move_admitted_not_in_callbacks();
    printf(failures ? "IO TEST FAILED (%d)\n" : "IO TEST PASSED\n", failures);
    return failures ? 1 : 0;
}
