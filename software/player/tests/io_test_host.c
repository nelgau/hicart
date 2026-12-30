// Host tests for the I/O layer (src/io/io.c): its order, a transfer's life,
// cancel in each state, and its asserts, against a fake card and a fake ROM
// whose reads and copies finish when the test says so. make io-test-host; prints IO TEST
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
// The fake ROM: a copy finishes when the test says so

#define ROM_BASE 0x10000000u

static struct {
    bool copying, copy_finished;
    uint64_t ticket;            // the latest copy's
    uint32_t pi;
    unsigned long len;
    void *dst;
    int copies, waits;
    void *invalidated;          // the latest cache writeback and invalidate
    unsigned long invalidated_len;
} rom;

uint64_t dma_read_raw_async(void *ram_address, uint32_t pi_address, unsigned long len) {
    rom.copying = true;
    rom.copy_finished = false;
    rom.pi = pi_address;
    rom.len = len;
    rom.dst = ram_address;
    rom.copies++;
    return ++rom.ticket;
}

// The copy finishes: each byte is the low byte of its sector's number in the
// ROM, so a test can see where its data came from.
static void finish_rom_copy(void) {
    uint8_t *dst = rom.dst;
    for (unsigned long i = 0; i < rom.len; i++) {
        dst[i] = (uint8_t)(((rom.pi - ROM_BASE) + i) / 512);
    }
    rom.copy_finished = true;
}

bool dma_finished(uint64_t ticket) {
    check(ticket == rom.ticket, "the ROM copy asked about is the latest");
    if (rom.copying && rom.copy_finished) {
        rom.copying = false;
    }
    return !rom.copying;
}

// Waiting for a copy: it finishes now.
void dma_wait_finished(uint64_t ticket) {
    check(ticket == rom.ticket, "the ROM copy waited for is the latest");
    rom.waits++;
    if (rom.copying) {
        finish_rom_copy();
        rom.copying = false;
    }
}

void data_cache_hit_writeback_invalidate(volatile void *addr, unsigned long len) {
    rom.invalidated = (void *)addr;
    rom.invalidated_len = len;
}

// --------------------------------------------------------------------------
// Transfers, and who heard back

static uint8_t memory[4][2 * 512] __attribute__((aligned(16)));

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

// A new transfer of two sectors from the ROM, from its sector, into memory[i].
static io_transfer_t make_rom(uint32_t sector, int i) {
    return (io_transfer_t){ .from = IO_FROM_ROM, .rom_address = ROM_BASE + sector * 512,
        .num_sectors = 2, .dst = memory[i], .done = on_done };
}

// The next transfer goes through: on the card (admitted by this io_poll if
// the card was free, or already, by the call that delivered the one
// before), its card read, its copy, done.
static void run_one(void) {
    io_poll();
    check(io_busy(), "a transfer is on the card");
    finish_read();
    check(io_poll(), "the card read done starts the copy");
    finish_copy();
    check(io_poll(), "the copy done is delivered");
}

static void start(const char *name) {
    printf("%s\n", name);
    num_heard = 0;
    card = (typeof(card)){0};
    uint64_t ticket = rom.ticket;           // tickets only go up, as the PI's do
    rom = (typeof(rom)){0};
    rom.ticket = ticket;
}

// Every test ends with nothing waiting and nothing under way.
static void finish(void) {
    check(!io_busy(), "nothing under way at the end");
    check(!io_poll(), "nothing waiting at the end");
}

// --------------------------------------------------------------------------
// The tests

static void test_a_transfers_life(void) {
    start("a transfer's life: each call does what's ready");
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

static void test_a_call_goes_round(void) {
    start("a call goes round: delivered, and the next onto the card at once");
    io_transfer_t a = make(1, 0), b = make(2, 1);
    io_submit(&a, 1);
    io_submit(&b, 2);
    check(io_poll(), "a admitted");
    check(a.io.state == IO_ADMITTED && b.io.state == IO_WAITING, "b waits: the card is a's");
    finish_read();
    check(io_poll(), "a's card read done: its copy starts");
    finish_copy();
    check(io_poll(), "one call: a's copy done...");
    check(num_heard == 1 && heard[0] == &a, "...a told...");
    check(b.io.state == IO_ADMITTED && card.reads == 2 && card.sector == 2, "...and b on the card");
    check(!io_poll(), "b's card read isn't done: nothing to do");
    finish_read();
    io_poll();
    finish_copy();
    io_poll();
    check(num_heard == 2 && heard[1] == &b, "then b told");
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
    check(follow.io.state == IO_ADMITTED, "the follow-up onto the card in the same call");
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
    check(b.io.state == IO_CANCELLED, "canceled");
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
    check(a.io.state == IO_CANCELLED, "canceled at once");
    a = make(2, 0);                                     // the same memory, a new transfer
    io_submit(&a, 1);
    check(a.io.state == IO_WAITING, "a new transfer in the same memory waits");
    check(!io_poll(), "the canceled card read isn't done: nothing to do");
    finish_read();
    check(io_poll(), "the card read done: its data is discarded...");
    check(card.copies == 0, "no copy");
    check(a.io.state == IO_ADMITTED && card.sector == 2, "...and the new transfer onto the card");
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
    check(a.io.state == IO_CANCELLED, "canceled");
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
    start("submitted once; done and canceled are final");
    io_transfer_t a = make(1, 0), b = make(2, 1);
    io_submit(&a, 1);
    EXPECT_ASSERT(io_submit(&a, 1), "submitting a waiting transfer");
    run_one();
    EXPECT_ASSERT(io_submit(&a, 1), "submitting a done transfer");
    io_submit(&b, 1);
    io_cancel(&b);
    EXPECT_ASSERT(io_submit(&b, 1), "submitting a canceled transfer");
    io_transfer_t none = make(3, 2), many = make(4, 3);
    none.num_sectors = 0;
    many.num_sectors = SD_BUFFER_SECTORS + 1;
    EXPECT_ASSERT(io_submit(&none, 1), "0 sectors");
    EXPECT_ASSERT(io_submit(&many, 1), "more sectors than the SD buffer holds");
    finish();
}

static void test_cancel_leaves_finished_alone(void) {
    start("cancel leaves new, done and canceled transfers alone");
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
    check(b.io.state == IO_CANCELLED, "canceled stays canceled");
    finish();
}

// --------------------------------------------------------------------------
// From the ROM

static void test_a_rom_transfers_life(void) {
    start("from the ROM: admitted straight to its copy, the card untouched");
    io_transfer_t a = make_rom(7, 0);
    memset(memory[0], 0, sizeof(memory[0]));
    io_submit(&a, 1);
    check(a.io.state == IO_WAITING && !io_busy(), "submitted: waiting");
    check(io_poll(), "admits");
    check(a.io.state == IO_ADMITTED && io_busy(), "admitted, under way");
    check(card.reads == 0 && card.copies == 0, "the card isn't touched");
    check(rom.copies == 1 && rom.pi == ROM_BASE + 7 * 512 && rom.len == 2 * 512 && rom.dst == memory[0],
        "one copy of its whole sectors from the ROM into its memory");
    check(rom.invalidated == memory[0] && rom.invalidated_len == 2 * 512,
        "the cache over its memory written back and invalidated first");
    check(!io_poll(), "the copy isn't done: nothing to do");
    check(num_heard == 0, "not told before the copy is done");
    finish_rom_copy();
    check(io_poll(), "the copy done: delivered");
    check(num_heard == 1 && heard[0] == &a && a.io.state == IO_DONE, "told once, done");
    check(memory[0][0] == 7 && memory[0][1023] == 8, "the ROM's sectors 7 and 8 are in its memory");
    finish();
}

static void test_one_line_for_both(void) {
    start("the card and the ROM wait in one line: the lowest key first, one thing under way");
    io_transfer_t a = make(1, 0), b = make_rom(2, 1), c = make(3, 2), d = make_rom(4, 3);
    io_submit(&a, 5);
    io_submit(&b, 3);
    io_submit(&c, 3);
    io_submit(&d, 0);
    check(io_poll(), "admits");
    check(d.io.state == IO_ADMITTED && rom.copies == 1 && card.reads == 0, "d (key 0, the ROM) first");
    check(!io_poll(), "d's copy under way: the card waits, though it's idle");
    finish_rom_copy();
    check(io_poll(), "one call: d delivered...");
    check(b.io.state == IO_ADMITTED && rom.copies == 2, "...and b (3, the ROM) next");
    finish_rom_copy();
    check(io_poll(), "one call: b delivered...");
    check(c.io.state == IO_ADMITTED && card.reads == 1 && card.sector == 3, "...and c (3, the card) onto it");
    run_one();
    run_one();
    check(num_heard == 4 && heard[0] == &d && heard[1] == &b && heard[2] == &c && heard[3] == &a,
        "d, b, c, a");
    finish();
}

static void test_cancel_rom_copying(void) {
    start("cancel while copying from the ROM: waits for the copy, nobody told");
    io_transfer_t a = make_rom(1, 0), b = make(2, 1);
    memset(memory[0], 0, sizeof(memory[0]));
    io_stats_t before = io_stats();
    io_submit(&a, 1);
    io_submit(&b, 2);
    io_poll();
    check(rom.copying, "a's copy is under way");
    io_cancel(&a);
    check(a.io.state == IO_CANCELLED, "canceled");
    check(rom.waits == 1 && !rom.copying && memory[0][0] == 1, "the copy ended inside the cancel");
    check(!io_busy(), "the slot is free when the cancel returns");
    check(io_stats().cancel_waits == before.cancel_waits + 1, "the wait is counted");
    memset(memory[0], 0, sizeof(memory[0]));
    run_one();
    check(num_heard == 1 && heard[0] == &b, "a never told; b goes next");
    check(memory[0][0] == 0, "nothing writes a's memory after its cancel");
    finish();
}

static void test_cancel_rom_waiting(void) {
    start("cancel from the ROM while waiting: gone, never copied");
    io_transfer_t a = make(1, 0), b = make_rom(2, 1);
    io_submit(&a, 1);
    io_submit(&b, 2);
    io_cancel(&b);
    check(b.io.state == IO_CANCELLED, "canceled");
    run_one();
    check(num_heard == 1 && heard[0] == &a && rom.copies == 0, "only a told; nothing copied from the ROM");
    finish();
}

static void test_rom_asserts(void) {
    start("from the ROM: any number of sectors but 0, into aligned memory");
    static uint8_t big[200 * 512] __attribute__((aligned(16)));
    io_transfer_t many = { .from = IO_FROM_ROM, .rom_address = ROM_BASE, .num_sectors = 200, .dst = big, .done = on_done };
    io_submit(&many, 1);
    check(many.io.state == IO_WAITING, "more sectors than the SD buffer holds: fine from the ROM");
    io_poll();
    check(rom.len == 200 * 512, "one copy of all of them");
    finish_rom_copy();
    io_poll();
    check(num_heard == 1 && heard[0] == &many, "told");
    io_transfer_t none = make_rom(1, 0), crooked = make_rom(1, 1), nowhere = make(1, 2);
    none.num_sectors = 0;
    crooked.dst = memory[1] + 8;
    nowhere.from = (io_source_t)7;
    EXPECT_ASSERT(io_submit(&none, 1), "0 sectors from the ROM");
    EXPECT_ASSERT(io_submit(&crooked, 1), "a ROM transfer into memory not aligned to 16");
    EXPECT_ASSERT(io_submit(&nowhere, 1), "neither the card nor the ROM");
    finish();
}

// --------------------------------------------------------------------------
// Jobs

static struct {
    int runs;
    void *ctx;                  // the latest run's
    io_transfer_t *t;
    bool slot_busy;             // io_busy() as the job ran
    int card_reads, rom_copies; // under way elsewhere as it ran (should be none)
} job;

static void a_job(void *ctx, io_transfer_t *t) {
    job.runs++;
    job.ctx = ctx;
    job.t = t;
    job.slot_busy = io_busy();
    job.card_reads = card.reading;
    job.rom_copies = rom.copying;
}

static io_transfer_t make_job(void *ctx) {
    return (io_transfer_t){ .from = IO_JOB, .run = a_job, .done = on_done, .ctx = ctx };
}

static void start_jobs(const char *name) {
    start(name);
    job = (typeof(job)){0};
}

static void test_a_jobs_life(void) {
    start_jobs("a job: runs when it's its turn, then is told once, inside the poll");
    int owner;
    io_transfer_t j = make_job(&owner);
    io_submit(&j, 1);
    check(j.io.state == IO_WAITING && job.runs == 0, "submitted: waiting, not run");
    check(io_poll(), "the poll runs it");
    check(job.runs == 1 && job.ctx == &owner && job.t == &j, "run once, with its ctx");
    check(job.slot_busy, "it runs holding the slot");
    check(card.reads == 0 && rom.copies == 0, "nothing on the card or the ROM");
    check(num_heard == 1 && heard[0] == &j && j.io.state == IO_DONE, "told once, in the same poll");
    check(!io_busy(), "the slot is free after");
    check(!io_poll(), "nothing more to do");
    check(job.runs == 1, "never run again");
    finish();
}

static void test_jobs_wait_their_turn(void) {
    start_jobs("a job waits in the one line: by key, and never while anything is under way");
    io_transfer_t a = make(1, 0), j = make_job(NULL), b = make_rom(2, 1);
    io_submit(&a, 1);
    io_poll();
    check(a.io.state == IO_ADMITTED && card.reading, "a (the card) under way");
    io_submit(&j, 0);
    io_submit(&b, 2);
    check(!io_poll(), "a still reading: the job waits, though its key is lowest");
    check(job.runs == 0, "not run while the card is busy");
    finish_read();
    check(io_poll(), "a's card read done: its copy starts");
    check(job.runs == 0, "not run while a copy is under way");
    finish_copy();
    check(io_poll(), "one call: a delivered, the job run and delivered, b's copy started");
    check(job.runs == 1 && job.card_reads == 0 && job.rom_copies == 0, "the job ran with the bus idle");
    check(num_heard == 2 && heard[0] == &a && heard[1] == &j, "a, then the job");
    check(b.io.state == IO_ADMITTED && rom.copying, "then b, from the ROM");
    finish_rom_copy();
    io_poll();
    check(num_heard == 3 && heard[2] == &b, "a, the job, b");
    finish();
}

static void test_cancel_a_waiting_job(void) {
    start_jobs("cancel a job while it waits: never run, never told");
    io_transfer_t a = make(1, 0), j = make_job(NULL);
    io_submit(&a, 1);
    io_submit(&j, 2);
    io_cancel(&j);
    check(j.io.state == IO_CANCELLED, "canceled");
    run_one();
    io_poll();
    check(job.runs == 0 && num_heard == 1 && heard[0] == &a, "only a: the job never ran");
    finish();
}

static io_transfer_t submitted_from_a_job;

static void a_job_that_submits(void *ctx, io_transfer_t *t) {
    (void)ctx; (void)t;
    submitted_from_a_job = make(9, 3);
    io_submit(&submitted_from_a_job, 1);
}

// Last: the assert leaves the I/O layer mid-job, so nothing runs after it.
static void test_a_job_may_not_call_io(void) {
    start_jobs("a job may not call into the I/O layer, and asserts if it does");
    io_transfer_t none = make_job(NULL);
    none.run = NULL;
    EXPECT_ASSERT(io_submit(&none, 1), "a job with no work");
    io_transfer_t j = { .from = IO_JOB, .run = a_job_that_submits, .done = on_done };
    io_submit(&j, 1);
    EXPECT_ASSERT(io_poll(), "io_submit from inside a job");
    printf("  (the I/O layer is left mid-job: this test is the last)\n");
}

int main(void) {
    test_a_transfers_life();
    test_a_call_goes_round();
    test_lowest_key_first();
    test_key_0_goes_next();
    test_set_key();
    test_callback_rules();
    test_cancel_waiting();
    test_cancel_on_the_card();
    test_cancel_copying();
    test_submitted_once();
    test_cancel_leaves_finished_alone();
    test_a_rom_transfers_life();
    test_one_line_for_both();
    test_cancel_rom_copying();
    test_cancel_rom_waiting();
    test_rom_asserts();
    test_a_jobs_life();
    test_jobs_wait_their_turn();
    test_cancel_a_waiting_job();
    test_a_job_may_not_call_io();   // last (see there)
    printf(failures ? "IO TEST FAILED (%d)\n" : "IO TEST PASSED\n", failures);
    return failures ? 1 : 0;
}
