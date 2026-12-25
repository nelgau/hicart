# The Vines: from Alex to the screen

Mastering, the cards and the player. Until 2026-12-25 this file was
DESIGN.md, "Streaming design" (NOTES, 2026-12-25).

Draft 2, 2026-10-15, after Nelson's first review. Decisions from that review
are folded in; the remaining open items are at the end.

## The repo's shape (11-02)

Source media, then three steps, each its own folder with its own Makefile
and its own `build/` (derived, never committed, safe to delete):
`mastering/` (media → masters), `cards/` (→ the SD cards), `software/` (the
code that runs on the N64: `player/`, the program, with its `src/`,
`tests/`, `Makefile.libdragon` and the rest; beside it `libdragon/` and the
libdragon CLI's `.libdragon/`, shared with the bring-up program once in
hicart; 12-06). Beside them, `art/` (11-03): the drawn things, the title screen
(and later the label), Python that draws to `art/build/`. The top Makefile knows the order. Paths in this document from
before 11-02 are as they were then: the program's `src/...` is now
`software/player/src/...` (NOTES, "The restructure" and "The move into
hicart, planned").

## Goal

Flipping between Vines feels effortless. Concretely: flips show the new clip
within ~100–200 ms, ordinary clips hold no frame for 4+ vblanks, the loop
point is invisible, A/V stays within ~40 ms, hammering the button can't break
it, and it survives a long soak.

## Rules the design must hold to

1. **Never assume a clip fits in RAM.** Memory per playing clip is bounded by
   runway (how far ahead we keep data), not by clip length. Clips can be
   much longer than a Vine.
2. **Don't bake today's hardware into the design.** Where the cart has a
   limit (one SD buffer, one read at a time), the device layer reports it
   and the loader works within it, so the gateware can change underneath.
3. **Us and Alex first.** We do what's right for this player. We'd like to
   contribute back to libdragon, but never at the cost of our design; fork
   changes are provisional until the player has used them for real.
4. **Frames are small.** The largest picture in this clip is 10.7 KB; even at
   a few times the bitrate, a picture stays small next to our buffers. So
   per-frame working memory stays small.
5. **A screen frees everything it allocated** (Nelson, 2026-10-17). Memory
   is allocated by lifetime: forever (subsystems, the display: at boot), per
   screen (the boot screen, the start screen, the player: allocated on
   entering it, all freed on leaving it), and never per flip (a flip moves
   Vines between slots that already exist). Tearing a screen down must bring
   everything it allocated down with it, so the heap is the same shape every
   time and going back to the start screen and in again can repeat forever.
   Checked by entering, leaving and entering again and comparing free memory
   and the largest free block. libdragon subsystems that allocate lazily, on
   first use, can land inside a screen's memory and stay: that check is
   what catches them.
6. **The project is application code; anything generic goes in libdragon**
   (Nelson, 2026-10-18). If a piece would make sense as part of a libdragon
   subsystem (how many samples the audio interface hasn't played yet, how
   long until a shown framebuffer appears, a decoder's buffers), it goes in
   our fork, in that subsystem, shaped the way upstream would take it, and
   the player calls it. The player never reads hardware registers or
   reaches into a subsystem's state itself. What stays ours is what only
   this player needs: the Vine, the loop, the renderer's choices, the
   streams and loader, and the SD stack (it serves this cart). The fork's
   API is ours to change (no compatibility wrappers), and libdragon will
   likely be vendored whole into the cart project for preservation, so
   keeping fork changes upstream-shaped keeps that copy readable.

## Programs and checks (2026-10-18)

**One product, and tests beside it.** `src/core/main.c` is the product and
nothing else: boot, then play (for now one clip, forever; later the start
screen and the carousel). Each test ROM is its own program with its own
main in `tests/` (the playback test, the rewind test, the stream test, two
decoders, the sync test), sharing the start-up in `src/core/boot.c`. Nothing in the product
exists only for testing.

**The player asks its caller one question** (`player.h`, 2026-10-18
night): once for each new frame of the playing Vine, before drawing it,
what should it do next? The answer is `PLAYER_KEEP_PLAYING`,
`PLAYER_RESTART` (the Vine starts over from its first frame) or
`PLAYER_STOP`; what the player says with the question is a
`player_event_t`, the frame's index and, as bits in `kinds`, what's
happening on it (`PLAYER_PASS_BEGAN`, reported by the Vine, which says
where a pass begins: `vine_advance`, at frame 0; never inferred by the
caller). The product's answer
is always to keep playing (later: its buttons); the playback test's counts
passes and stops. The rules that keep it small:

- One callback, one question, one answer. Logging never goes through it:
  the player logs for itself.
- An event that needs data gets a field in `player_event_t`, meaningful
  only when its bit in `kinds` is set. It grows by fields, not by hooks.
- Wanting a second hook is the signal to stop and design the next thing
  carefully, not to add it.

**Checks in tiers, by what a change can break** (`scripts/verify.sh`):

- **Tier 0, `make player-verify`, seconds:** every ROM builds, the host tests pass.
  For refactors, moves, renames and comments, add `BASE=<ref>`: every ROM's
  code must be the same bytes as BASE's, built with `__LINE__` and
  `__FILE__` neutralized so comments and moves don't count. Same bytes end
  the argument; no emulator needed.
- **Tier 1, `make player-verify-smoke`, under a minute:** the playback test (two
  passes of the hard clip: both directions of the pass bit, NTSC and PAL),
  the rewind test (NTSC) and the sync-test ROM in ares. For ordinary
  changes.
- **Tier 2, `make player-verify-full`, a few minutes:** everything in ares, in
  parallel. For anything that touches timing: the sync, the decoder, the
  loop.

Each tier prints one screen, PASS or exactly what differs, against
`tests/baselines/`: what each run promises, as facts. Some must match
exactly (frames held 3 or more, the frame hash, the tests' own lines);
some may move by stated amounts, because where the code sits in memory
moves near-ties by a vblank and A/V by a millisecond or two
(`scripts/verify_facts.py` has the rules and why). The baselines change
only with `make player-verify-baseline TIER=smoke|full`, after a change of
behavior Nelson approved.

**A failure that moves with layout is labelled, not counted** (2026-10-20,
for review). Where code and data sit in memory moves timing on this
console (direct-mapped caches: NOTES 10-19 and 10-20), sometimes past a
tolerance, and a change anywhere can move it. A check that's red for that
stops meaning anything. So:

- A run that fails only on **timing** facts (holds, frames shown late,
  skips, A/V, decode time), with a ROM that takes a layout padding (the
  playback and rewind tests), is built twice more with fixed paddings and
  run again: `HI_PAD_TEXT=4096` (moves the code, the decoder's tables and
  the data) and `HI_PAD_BSS=4096` (moves bss and the heap), each half the
  data cache's 8 KB period away from the plain build.
- If either padded run passes, the failure moves with layout alone: the
  run is **LAYOUT**, printed with what failed and what each padded run
  did, and not counted as a failure. If both fail too, it's **FAIL**.
- An **exact** fact (whether the run finished, the frame hash, the passes,
  the tests' own lines) is never labelled: layout can't change it.
- It costs nothing when every run passes, and about one more run's time
  for each labelled one, printed on its line.
- The blind spot: a real regression small enough to also move with layout
  shows as LAYOUT, not FAIL. It's still printed. As the layout's causes get
  fixed, the labels stop showing on their own.

**The time limits are real time, the host's:** they catch a hung run,
nothing else. Two decoders took 382 s alone and 523 to 600 s beside
another ares on this machine (2026-10-20), so it gets 900.

## Facts today (measured or read from code)

- **4 MB of RAM.** Assume no Expansion Pak.
- **One SD operation at a time.** The mailbox drops a command written while
  busy. A read of n sectors takes 342 + 52.8·n µs.
- **One SD buffer of 64 sectors, always filled from offset 0.** Today a
  read's data must be DMA'd out before the next read starts. (A split buffer
  is an easy future gateware/firmware change; the loader treats "buffer
  slots" as a device property, 1 for now.)
- **One PI DMA engine,** about 100 µs per 512 bytes from the cart. The CPU is
  free while it runs; every PI user (SD buffer, ROM/DFS, audio from ROM)
  takes turns.
- **Nothing on the cart's side contends with the PI** (Nelson, 10-24; the
  gateware in hicart, `gateware/src/hicart/`). The cart runs in two clock
  domains. On the PI's side, at 80 MHz (`sync`): the PI bridge, the only
  master there, and its decoder, which sends 0x10000000 up to the flash
  (through a prefetcher), 0x1FF00000 to the mailbox's registers and
  0x1FFF0000 to the SD buffer. On the other side, at 40 MHz (`cic`): the
  CIC, the SD controller and the MCU. Two things cross between them
  (`sys/crossing.py`): the mailbox, its doorbells through pulse
  synchronizers, and the SD buffer, 64 sectors of dual-port block RAM, read
  on the PI's side and written on the MCU's. So while the MCU fills the
  buffer from the card, the PI reads the flash, the mailbox or the buffer
  freely; the flash runs fast to feed the PI, which is why the crossing sits
  where it does. On the N64's side, libdragon's PI queue makes every DMA
  (ours, DFS's, a sound streamed from ROM) take its turn, and `io_read` /
  `io_write` wait for it to empty, so a mailbox access never lands inside a
  DMA. What's left is our own rule (`sd_card.c` asserts it): no SD read
  starts while a DMA out of the buffer is running, since the read would
  overwrite what's being copied.
- **This clip:** 578 KB of video (about 88 KB/s, largest picture 10.7 KB) plus
  107 KB of mono 32 kHz VADPCM audio (about 18 KB/s).
- **Several MPEG-1 decoders can take turns** (NOTES 2026-10-17
  afternoon, "two decoders side by side"): every picture as decoded alone,
  at slice granularity. The RSP holds one pair of quantization matrices,
  so each decoder sends its own again before a slice when they aren't the
  loaded ones (fork b950692; before it, the decoder opened first used the
  last-opened one's). Taking turns costs 2.6-3.5% per picture, alternating
  every slice.
- **Codecs read in different patterns.** wav64's codecs read forward with
  small local jumps (stereo VADPCM alternates between two nearby spots;
  Opus/ULC use seek tables on a seek). MPEG-1 reads strictly forward. All
  jump back to 0 at a loop.

### Transfer cost

One SD command plus its DMA costs about 342 + 152.8·n µs for n sectors:

| sectors | time | throughput |
|---|---|---|
| 1 | 0.5 ms | 1.0 MB/s |
| 8 (4 KB) | 1.6 ms | 2.6 MB/s |
| 16 (8 KB) | 2.8 ms | 2.9 MB/s |
| 64 (32 KB) | 10.1 ms | 3.2 MB/s |

We need about 106 KB/s for one clip. Small transfers keep ~25× headroom
while keeping any single blocking wait short, so big transfers buy little.

## What's wrong today (fake SD card, 10 loops)

- Audio is about 97% of SD commands: wav64 reads a few hundred bytes at a time
  through FatFs's one-sector window, so nearly every audio read is a
  single-sector SD command (about 395 µs each).
- Video refills pl_mpeg's 128 KB buffer in one blocking go (about 3 frames),
  and because that buffer isn't 8-byte aligned, every sector goes through the
  bounce buffer, one DMA per sector.
- Every loop restarts the decoder: the loop point is held 5 vblanks even from
  ROM.
- libdragon's MPEG-1 codec can't seek, so the sync controller can only skip.

## Architecture

```
            SD card (fake in ares, real on the cart)
                │  device reports: buffer slots, max sectors per read
                ▼
  ┌──────────────────────────────┐
  │ loader                       │  hi_loader_poll(): finish a transfer if
  │  - owns the SD card          │  done, then start the next one for the
  │  - per-stream traces, stats  │  stream with the least runway. Blocking
  └──────────────┬───────────────┘  reads jump the queue.
                 │ transfers of 1..64 sectors, DMA'd straight into cache units
       ┌─────────┴──────────┐
       ▼                    ▼
  ┌─────────┐          ┌─────────┐
  │ stream  │          │ stream  │   one per open file: a cache of 4 KB units
  │ (.m1v)  │          │ (.wav64)│   (each labeled with its place in the
  └────┬────┘          └────┬────┘   file), a read position, a loop flag
       │ hi_stream_try_read  │ hi_stream_read
       │ (never blocks)      │ (blocks: services the loader for this stream)
       ▼                    ▼
  video adapter        audio adapter
  video_reader_t;      wav64 reader
  pl_mpeg pulls;       (mixer can't say "no data",
  NEED_DATA = hold     so audio may block; it's kept
  the frame            seconds ahead so it rarely does)
       │                    │
       ▼                    ▼
   libdragon MPEG-1     libdragon wav64 + mixer
```

### Stream

A stream is one open file seen through a small cache. Three sizes are
separate on purpose:

- **Cache unit: 4 KB** (8 sectors). What the cache tracks; each unit is
  labeled with its offset in the file.
- **Transfer:** what one SD command fetches. Any contiguous run of missing
  units, up to the device's maximum (64 sectors today). Prefetch transfers
  start at 8–16 sectors; the fake card decides.
- **Blocking read:** the units covering the bytes requested, at least a
  configurable minimum (the bytes right after a miss are almost always
  needed next, and the minimum spreads the 342 µs fixed cost).

Reading at an offset asks "is that unit loaded?":

- **Hit:** copy the bytes out.
- **Miss, `hi_stream_try_read`:** return 0, "not yet". Never blocks.
- **Miss, `hi_stream_read`:** ask the loader for those units now, servicing it
  in place until they land. No reverse prefetch.

(The names follow libdragon: `display_try_get()` doesn't block,
`display_get()` does.)

Eviction drops the unit furthest behind the read position, which keeps some
slack behind it automatically. Prefetch is forward from the read position.
**A file is a circle** (Nelson, 2026-10-16): prefetch past the end continues
from offset 0, so a decoder that loops finds the start cached when it
rewinds, and the stream never needs to be told it loops. A **neighbor** clip is a stream that has
its first units loaded and hasn't started playing.

**Size comes from runway, not clip length:** video at 88 KB/s with ~1 s of
runway is ~96 KB; audio at 18 KB/s with ~2 s is ~40 KB. Under ~150 KB per
playing clip, a fraction of that per neighbor.

Units are 8-byte aligned and transfers are whole sectors, so loads DMA
straight into the cache: no bounce buffer, no FatFs window in the data path.

### Loader

The only code that talks to the SD card. `hi_loader_poll()` is safe to call
any number of times, and never waits: if a transfer is under way, it moves it
along (the card read is done: start the copy; the copy is done: the run
grows); otherwise it starts one for the stream with the **least runway**
(milliseconds of playback loaded ahead of its read position).

- **Where to call it:** once per frame at minimum, and in idle time, for
  example inside `player_present`'s wait for a free framebuffer, which
  currently just spins.
- **Asynchronous (2026-10-17):** a transfer is the card read, then the copy
  (a DMA from the SD buffer); both run in the background, one transfer at a
  time, and each poll does one step (it started synchronous: NOTES
  2026-10-16 and 2026-10-17). A deadline version ("keep going while time
  remains") is a later refinement. The loader is the PI's one owner for
  the card: nothing starts a card read, init or status under the DMA.
- **Blocking requests jump the queue.** They still wait for an in-flight
  transfer and its DMA, which small transfers keep short (about 3 ms worst
  case with 8-sector transfers).
- **Where the file's sectors are:** from FatFs, unit by unit (or fast seek's
  compact cluster table; a contiguous file is one entry). Fast seek is off
  in libdragon's FatFs; "I/O: the story" makes mapping a phase of a read,
  with FatFs as the test oracle.
- **Instrumentation:** a trace fingerprint per stream (each stream's loads are
  deterministic even though the interleaving between streams isn't), and a
  counter of blocking reads (a health metric; should stay near zero).

### Audio adapter

wav64 gets its bytes through a read-at strategy (libdragon change A). Ours
calls `hi_stream_read`. Audio is the only consumer allowed to block, because
the mixer has no way to say "no data"; it's tiny, so the loader keeps it
seconds ahead and blocking is a safety net, not the plan.

### Video adapter

A `video_reader_t` over the stream (libdragon change B): `read` is
`hi_stream_read` (used only at open, for the header), `try_read` is
`hi_stream_try_read`. pl_mpeg has a 32 KB buffer (three of this clip's
largest pictures; it asserts if a clip needs more instead of growing) and
pulls from the reader when it runs short. It refuses to decode a picture until
the next picture's start code is in the buffer, so NEED_DATA is native: we
hold the current frame and try again. The decoder copies the bytes, so no one
holds a pointer into the cache and there are no locks.

On NEED_DATA, the player can retry until its present deadline (polling the
loader in between), then hold. Retries are cheap (the decoder's scan
resumes), but the scheduler should only wake the video side when its stream
has new bytes to consume (Nelson). Runway is what keeps this rare; the
frame log says whether it's enough.

## libdragon changes (step 1: behavior-preserving, upstream-shaped)

Both are additions in libdragon's own style (naming, doc comments, preview
markers). Existing functions keep their behavior; old entry points become
thin wrappers over the new ones.

### A. wav64 read strategies

Today every codec reads with `lseek(current_fd, off)` + `read(current_fd,
dst, n)` (about eight such pairs across raw, VADPCM, Opus and ULC, plus a few
header reads at open), and two of them also special-case files in ROM: they
start an async PI DMA and leave its ticket on the sample buffer.

That async part is already a clean contract: **a sample buffer may have one
DMA in flight (`dma_ticket`); whoever touches its memory waits first**, and
`wave.async_read` tells the mixer it may request samples early so the DMA
overlaps mixing. What's messy is that the codecs implement it inline. So:

```c
typedef struct {
    // Read len bytes at offset into dst. Returns a DMA ticket if the data is
    // still in flight (async strategies only), or 0 if it's already there.
    uint32_t (*read_at)(void *ctx, uint32_t offset, void *dst, int len);
    void (*close)(void *ctx);
    void *ctx;
    bool async;     // may return tickets; sets wave.async_read
} wav64_reader_t;

void wav64_open_reader(wav64_t *wav, const wav64_reader_t *reader);
```

- **One helper for the codecs:** waits for the sample buffer's previous ticket,
  calls the strategy, stores any new ticket. The codecs lose their ROM
  branches and ticket juggling.
- **Three strategies:** *file* (`lseek` + `read`, synchronous), *ROM* (async PI
  DMA, with the "alignments differ, fall back to `read()`" logic inside it),
  and *user* (ours, synchronous, over a stream).
- **`wav64_open(fn)`** picks file or ROM exactly as today (ROM when the DFS
  ioctl reports an address) and calls `wav64_open_reader`. ROM games keep the
  same async behavior and performance.

### B. MPEG-1 reader mode and frame status

(Done 2026-10-15, see NOTES. A first version pushed bytes into the decoder;
it's replaced by this one.)

```c
typedef enum { VIDEO_FRAME, VIDEO_NEED_DATA, VIDEO_END } video_status_t;

typedef struct video_reader_s {
    void *ctx;
    int (*read)(void *ctx, void *dst, int len);      // may block; open only
    int (*try_read)(void *ctx, void *dst, int len);  // never blocks; 0 = not yet
    int (*rewind)(void *ctx);
    void (*close)(void *ctx);                         // optional
} video_reader_t;                                     // reads: VIDEO_READ_END at the end

video_t        *video_open_reader(video_codec_t *codec, const video_reader_t *reader,
                                  const video_parms_t *parms);
video_status_t  video_next_frame_status(video_t *v);
```

- **Frame status:** `video_next_frame()` returns false for both "end" and,
  with a reader, "no data yet". The new call returns the three states, and
  `video_next_frame()` becomes `return video_next_frame_status(v) ==
  VIDEO_FRAME;`. File-mode callers can never see NEED_DATA, so nothing
  existing changes.
- **The decoder pulls, as it always did:** pl_mpeg gets its bytes through a
  load callback (an `fread` in file mode). Reader mode installs one that asks
  the reader. Video and audio take data the same way.
- **Info valid after open, in both modes:** open blocks (through `read`)
  until the header is decoded. That's the only blocking read.
- **Video as a stream transformation (Nelson's framing):** still bytes in one
  end, frames out the other; the decoder asks for the bytes it needs.

**Proof step 1 changed nothing:** the existing ROMs use only the old entry
points, so the hardware path must still give `skips=2, held 4+:9`. A
video-only fake-SD trace (audio from ROM) must be unchanged for B, and an
audio-only one (video from ROM) for A.

### C. Pictures are reference counted (built 2026-10-17 evening, step 1; take/release, step 4)

The mechanism under "A picture has two holders" (the Vine story). The
names settled in step 4 (Nelson: the Vine takes and releases pictures, no
peek): a consumer **takes** a frame, which comes with a reference that is
now the taker's, and **releases** it when done. `video_take_frame`
replaced `video_next_frame` (fork, branch `clock`), with no compatibility
wrapper.

```c
video_status_t video_take_frame(video_t *v, video_frame_t *frame);  // the next frame, and a reference to it
void video_frame_ref(const video_frame_t *frame);    // another holder
void video_frame_unref(const video_frame_t *frame);  // a holder lets go (the taker too)
```

A frame knows the video it came from (`video_frame_t::video`, stamped by
`video_take_frame` next to `picture_id`), so ref and unref take only the
frame (fork 470c33e, 2026-10-17 evening): nobody carries a decoder
alongside a picture. A referenced frame must not outlive its video.

- A decoded picture's buffer is reused only once nobody references it: the
  output queue references what it holds, a taker the picture it took
  until it releases it, anyone else through `video_frame_ref`. Any number
  may be taken at once (the Vine holds two: current and next). In
  pl_mpeg, the 0/1 lock became a count, and `plm_video_take_output` hands
  the queue's reference to the caller.
- Rewinding drops the queue's references only: a picture taken or
  referenced elsewhere (a frozen picture on screen) stays intact, and
  decoding avoids its buffer like any referenced one.
- Closing asserts that no picture is still referenced (its memory is
  freed: whoever references it would read freed memory).
- The queue's capacity (4) counts only the pictures waiting in it
  (`video_frames_waiting`); taken ones don't count, but keep buffers busy.
  (Before step 4 the one picture `video_next_frame` had returned counted
  too: 3 waiting + 1.)
- Only MPEG-1 counts references. A codec that can't (h264) keeps the last
  frame taken itself, valid until the next take, and releasing does
  nothing. fmv.c takes and releases; the videoplayer example only calls
  `fmv_play`, and links.

The player lends each drawn picture to the RDP: a reference when the blit
is queued, dropped in the main loop once the frame's full-sync callback
(`rdpq_detach_cb`, under interrupt) has counted the frame as drawn. NOTES
2026-10-17 evening has the proof.

### D. Three homes in the data cache (2026-10-20 night, for review; fork `decoder-block`)

The CPU's data cache is 8 KB, direct-mapped: a line's slot (of 512) is its
address modulo 8 KB, and two hot lines on the same slot evict each other
on every use. Which lines meet depends on where the linker and the heap
put things, so any change anywhere can move the player's timing: step 3's
rewind miss was this (NOTES 2026-10-20). So the three hottest things while
decoding each get a home whose slots don't move:

| What | Home | Slots |
|---|---|---|
| The decoder's two structs, `plm_video_t` and `plm_buffer_t` | one block from the heap, 8 KB aligned | 0 to 56 |
| The small data: libdragon's hot globals (the RSP queue's cursor, the profiler's counters, the kernel's accounting) | starts 2048 bytes into the 8 KB period | 128 and up |
| The stack's hot frames | where it is, under the top of RAM (4 MB, a multiple of 8 KB) | the last ones (about 398 to 475) |

- **The block.** At open, mpeg1.c allocates
  `mpeg1_decoder_t { plm_video_t video; plm_buffer_t buffer; }` with
  `memalign(8192, ...)`, builds both structs in it, and frees it at close.
  pl_mpeg gains init and deinit functions to build a buffer or a video
  decoder in memory the caller provides (`plm_buffer_init_with_file`,
  `plm_buffer_init_with_capacity`, `plm_buffer_deinit`,
  `plm_video_init_with_buffer`, `plm_video_deinit`). Each create function
  is now allocate, then init; each destroy is deinit, then free. A variable
  has one home for its whole life: the decoder's buffer pointer always
  points into the block. (The overnight prototype copied the buffer onto
  the stack while a slice decoded, then back. Nelson: a variable that
  appears to be on the heap mustn't point to the stack for a while.)
- **The small data.** One line in n64.ld, before `.sdata`:
  `. = . + ((2048 - (. & 8191)) & 8191);`. It costs under 8 KB of RAM. A
  static assert in mpeg1.c keeps the block under 2048 bytes, so the block
  and the small data can't meet.
- **The stack** stays where it is.
- **The decoder's tables** (`qtable0` and the VLC tables) stay where the
  linker puts them. This is decided, not postponed. They can still meet the
  block in some layouts (`plm_video_t` against `qtable0`, NOTES
  2026-10-20).

Checked like any change: the frame hash is the same (942 frames, 2fe70bd0)
and `make player-verify-full` passes, or fails only on known layout effects.
Sweeps aren't part of the check.

## Memory budget (4 MB, measured)

Measured with `mem_probe` in ares at 4 MB (ares defaults to the 8 MB
Expansion Pak; `ares-test.sh` now turns it off). The heap was 3,460 KB
then (2026-10-15); the rest is code, data and stack.

| point | heap used | free |
|---|---|---|
| subsystems (RDPQ, YUV, audio, mixer, codecs) | 158 KB | 3,301 KB |
| display (2 × 320×240 × 32 bpp) | 758 KB | 2,701 KB |
| clip open (pictures, 128 KB bitstream buffer, audio, blitter) | 1,535 KB | 1,924 KB |
| peak while playing | 1,560 KB | **1,900 KB** |

Remeasured 2026-10-17, late afternoon (NOTES, "stream memory belongs to
its owner"): the heap is 3,383 KB; one Vine playing uses 1,492 KB at its
peak, **1,891 KB free**, all of it one block (largest free block 1,954 KB;
the heap stats undercount the top slightly). Per Vine:
- **video decoder: 547 KB** (7 pictures of 73.5 KB, 3 references plus 4
  ahead, and a 32 KB bitstream buffer; NOTES, "two decoders side by side");
- **streams: 136 KB** (24 video slots and 10 audio slots of 4 KB).

**Stream memory belongs to its owner.** Streams allocate nothing: whoever
opens a stream passes its slots (`hi_stream_parms_t.slots`, 16-byte
aligned) and keeps them while it's open. Today that's the player, at open;
later a Vine slot, allocated once when the player screen is entered
(rule 5). The fixed 512 KB pool that reserved 32 slots for each of 4
streams, whatever they asked for, is gone (that was 375 KB of the 1,516 KB
we had free before), and HI_STREAM_MAX is 6: three Vines.

So three equal Vine slots (each sized to play: 683 KB) fit: about 1,490 +
2 × 683 = 2,860 KB used, **about 525 KB free** for everything else (boot
and start screens, the flip animation). If that isn't enough: a shared
picture pool, so neighbors hold 5 pictures (2 ahead) instead of 7, frees
about 300 KB; 16-bit framebuffers would save 300 KB but cost picture
quality (Nelson: rather not).

(Superseded: on 2026-10-15 we estimated streams for the playing clip plus
two neighbor heads at roughly 250 KB, "plenty of room"; earlier on
2026-10-17, before the pool fix, 1,516 KB free.) The bitstream buffer is
already down from 128 to 32 KB.

**Allocate once.** Closing a clip leaves 773 KB of free memory in holes.
Opening and closing decoders per flip would fragment the heap over time, so
decoders and stream buffers are allocated once and reused across clips.

## Plan

Each step is its own branch, measured with the fake card, and proven or
justified with the frame log and traces.

0. **Measure memory.** Done: see the budget above (branch `mem-probe`).
1. **libdragon A and B.** Additions only; same numbers as today.
2. **Exercise the new hooks with the simplest source:** a whole file read into
   RAM (this clip fits; that's fine for a test, not a design assumption).
   Proves the adapters before any cache exists. Expect the audio
   single-sector reads and the 128 KB refill stall to disappear. Done
   2026-10-15 (`ram_file.c`): they did; fake SD now plays like ROM.
3. **Streams + loader, synchronous.** A test mode reads a clip through the
   cache and compares it byte for byte with FatFs. Then switch audio, then
   video, to streams. Tune unit, transfer and blocking-minimum sizes with the
   fake card.
4. **Neighbors and flipping.** Joypad flips between clips; measure flip
   latency.
5. **Then, only if the numbers say so:** async loader, deadline-driven polls,
   continuous-feed loop.

## Loop (decided 2026-10-16, built the same day: `video-loop`)

Feeding the decoder a looped byte stream felt wrong (the source would
misdescribe the content, and someone would have to rediscover the
boundary), and so did looping audio and video separately (it depends on
the two tracks having the same length). Instead:

- **The decoder loops itself:** `video_set_loop(v, true)`, like
  `wav64_set_loop`. At the end of the data it asks the reader to rewind and
  keeps decoding, so its queue never drains (the queue is full in steady
  state: 3 pictures waiting, 120 ms, against the 66 ms the first I + P
  costs). Without loop mode, END works as before.
- **Frames carry their index** (done: `video_frame_t`, frame-api). The
  index is tagged when a picture enters the queue, so the boundary travels
  with the pictures decoded ahead. Index 0 *is* the loop event. With
  looping, the index must restart at the first picture of the new pass
  (not at the rewind: the old pass's final P comes out after it).
- **The player takes a frame, then syncs:** `video_next_frame` first, then
  the sync controller decides show or drop using the frame's own index.
  The player's own frame counter goes away.
- **Audio starts when frame 0 is shown**, every pass including the first
  (today it starts at open, before the first decode). Audio is the clock
  between those points. The seam's A/V offset (audio already queued vs. the
  vblank frame 0 lands on) gets measured against the 40 ms target.
- **Checked:** the seam is clean (all 165 frames every pass, pictures
  identical to file mode, the first GOP is closed). The index comes from
  the stream (GOP time code + temporal reference), not a count. Still to
  measure: the A/V offset at the seam.

## Decided (2026-10-17): the clock, and who owns what

Talked through with Nelson, early afternoon. Supersedes, in item 4 and
item 7 below, starting the audio when frame 0 is shown and restarting it
at frame 0 of every pass.

**The clock is what's heard.** Audio is the master clock, measured as
samples *heard*, not mixed: the mixer's position minus what is still
queued in the audio interface. Today the player reads the mixed position
(`mixer_ch_get_pos`), and `audio_init(AUDIO_HZ, 4)` queues 4 buffers of
1/25 s, so up to 160 ms is mixed but not yet heard: the picture likely
leads the sound by several frames (to measure, item 6). Counting whole
buffers is too coarse (40 ms steps); the audio interface's remaining
length of the current buffer should give it to the sample (to confirm).

**The audio loops by itself; the video follows.** The audio plays
continuously and loops on its own: never stopped and restarted per pass.
The video's **set point** is the heard time within the loop times the
frame rate. Each frame the sync controller compares the head's index with
it: behind, pop without showing; on time, show; ahead, hold. Negative heard
time means the previous pass's tail is still coming out (on the first
pass: not yet). So there's no special case at the start or at the seam,
and every delay in the system is one offset in that mapping.

**Lengths needn't match.** Nothing drifts: every pass is derived from the
audio. A mismatch between the audio's and the video's length shows up
only at the seam, as one frame shortened or skipped: the audio is never
cut, the video gives way. Measured 2026-10-17 (frames / fps vs samples /
32 kHz): the hard clip's audio is 21.9 ms shorter than its 94 frames (the
last frame loses about a vblank); the other 30 fps clips are within
3-24 ms; 2013 is 52 ms short at 25 fps (one frame skipped). For an
invisible seam, the encode may pad the audio to the video's length; the
player doesn't depend on it (Nelson: as seamless as possible during
encode, and it still works if not).

**Who owns what.**
- **The Vine** owns its decoder, its streams, its audio and its clock
  (the sync controller). Operations: step (one bounded piece of work),
  ready (computed, not stored: K pictures queued and the audio's first
  units cached), start, stop (back to its start: keep the beginning
  ready), head (the picture due now), advance (pop what's due by its
  clock). It hands out pictures; it never draws.
- **The renderer** owns the framebuffers, the blitter, the animation and
  showing. It draws the heads it's given; it never thinks about time.
- **The speaker** is the one mixer channel and how much of it has been
  heard. Owned with the screen, not by a Vine: the Vine never knows a
  channel number.
- **The loop** owns the order of work and plugs the playing Vine into the
  screen and the speaker; it starts a Vine only when it's ready.

Found out (answers and evidence in NOTES, 2026-10-17 afternoon): today
the picture leads the sound by about 115 ms (80-140 ms, different every
pass); the AI's length register gives the heard clock to the sample; the
audio loops by itself through our streams with no gap, but a loop can't
be longer than the audio, so a mismatch is padded at encode or absorbed
by the set point; the video's length in frames is known from the first
pass, in time for the first seam; `video_rewind` drops the pictures
decoded ahead; and nothing stopped the decoder reusing a picture the RDP was
still drawing (it worked because the RDP is faster; now prevented,
libdragon change C). Two consequences to
design for, not yet decided: a popped picture goes back to the decoder
only once the RDP has finished drawing it, and since rewinding frees
every picture, a stopped Vine can't rewind while its frozen picture is
still on screen. An audio-less clip would need another clock (the vblank
count); none of ours has no audio.

**Built (step 4, 2026-10-17 night; NOTES "step 4: the heard clock").**
- *The audio* is started once (at the Vine's start) and loops by itself
  (`wav64_set_loop`; the loop is the audio's length from its header).
- *Heard*, from two readings the loop takes together and hands the Vine
  separately: `speaker_mixed()`, where the mixer has written the audio up
  to (seconds within the loop, raw: it goes back when the mixer wraps),
  and libdragon's `audio_get_output_latency()`, how long until a sample
  written now comes out of the DAC (the AI's queued buffers and the rest
  of the current one, read with interrupts off). What's heard is the first
  minus the second; the sync does that subtraction, nobody else. It can
  come out negative: before the first sample (only silence is coming out),
  or just after the mixer wraps (the previous pass's end is still coming
  out).
- *When a frame drawn now appears:* libdragon's
  `display_get_output_latency()`, the time to the next vblank that can
  show a frame, plus one vblank for each frame queued ahead of it (still
  being drawn, or shown and waiting). It's read before the framebuffer is
  obtained. No allowance for drawing: a frame comes due at the vblank
  before the one it's for and has the whole field to be drawn (an
  allowance made frames come due just before a vblank and appear a
  field early: measured, NOTES). The fps limiter is gone.
- *The rule*, kept by the Vine's sync (`src/core/vine_sync.c`, plain C with
  its own tests: `make sync-test-host`, `make sync-test`): the newest
  frame whose time has come by the moment it appears: the target is
  mixed − audio latency + video latency + dial (dial 0), the audio heard
  when a frame obtained now appears. The Vine tells it where the audio and
  the video have reached (`vine_sync_audio_reached` with the mixed
  position, `vine_sync_video_reached`) and asks whether the next frame is
  due (`vine_sync_frame_due`, with the two latencies). A frame's time is
  index / fps. The video's pass bit flips when a frame begins a pass,
  which the Vine says (`vine_advance`: a pass starts at frame 0, one line);
  the audio's flips when the mixed position goes down (still inferred: the
  mixer knows when it loops, and saying so is to design; NOTES). A pass
  apart, the one earlier in the loop has wrapped.
- *Measured* (ares, hard clip): the frame appears 0 to +17 ms after its
  audio on NTSC (median +8, a vblank's worth of quantization: a frame
  goes up at the first vblank at or after its time), 0 to +20 on PAL;
  before, it led the audio by about 115 ms. Every frame on screen for 2
  vblanks except the seam's shortened last frame and the refresh drift
  (59.826 Hz: one held 1 every ~172 frames); PAL 2,2,1.

## The Vine: the story (2026-10-17, for review)

Talked through with Nelson, late afternoon. The shape, before any code:
names and operations to react to, not an implementation.

**Words** (decided 2026-10-18). **Audio** and **video**, everywhere. The
unit of video is a **frame** (libdragon's `video_frame_t`). "Picture" is
MPEG's word for a decoded image and stays inside the decoder (its
buffers, `picture_id`); above the decoder everything says frame. A
**draw** is the RDP's pass into one framebuffer (the renderer counts
draws, not frames).

**Slots and Vines: decks and tapes.** A **slot** is a tape deck: the
memory for one Vine (its decoder's 7 picture buffers and bitstream
buffer, its streams' caches), allocated once when the player screen is
entered and freed when it's left. Three slots: the playing Vine and one
neighbor each way (two decoders' worth more fits, measured; a third
doesn't). A **Vine** is the tape in a deck: which clip, whether it's
playing, where its clock is. A flip ejects a tape and loads another into
the same deck; the decks never come or go. Every slot is the same size
(enough to play), so a flip changes who plays, not memory; a neighbor is
ready at K frames and keeps decoding ahead up to 4 in spare time. (A
shared picture pool would free ~300 KB if memory gets tight; held in
reserve, and not chosen: "Decks own the memory", one pool per deck.) "Ready" is pre-roll in the tape sense: rolled up to speed
before it's needed. (In code the slot is called a **deck**, `vine_deck_t`:
a stream's cache is already made of slots, and "a slot's slots" reads
badly. Built in step 2; for now a deck owns the two streams' caches, and
the decoder still allocates its own pictures: open question 2.)

**A Vine** produces video and audio, and consumes time (Nelson). It
stores one fact, **playing**; everything else is asked.

    vine_open(slot, clip)    streams, decoder and audio onto the clip; not playing, at the start
    vine_close(v)            the slot is free again
    vine_work(v)             one bounded step: decode a little ahead, if there's room; did anything?
    vine_ready(v)            K frames waiting, and the audio's beginning cached
    vine_audio(v)            my audio, for the loop to play on the speaker (looping)
    vine_start(v)            I'm playing: start my clock fresh
    vine_stop(v)             I'm not: my clock halts; my current frame stays, still drawable
    vine_rewind(v)           (stopped) back to my start: frames I hold go back, my decoder
                             and both streams start over; loading again, then ready
    vine_current_frame(v)    the frame on screen (playing), or my frozen one (not)
    vine_advance(v, heard, lead)
                             when playing: make the newest frame whose time has
                             come current, by the timing handed in; did it change?

Not in a Vine: drawing, the speaker (the mixer channel), the card,
neighbors.

**The speaker** is the patch bay: which deck's audio reaches the
speakers, and how much of it has come out (the heard clock). The loop owns
it: it plays the playing Vine's audio on it, and at every turn it hands the
Vine two numbers, what's heard now (from the speaker) and when the next
frame will appear (from the renderer). So the Vine holds neither, and
can be tested with made-up timings.

**The rule `vine_advance` applies** (Nelson: are there really three
states?): at each moment a new frame could go on screen, show the newest
frame whose time has come, its time measured at the moment it will
appear, plus one offset dial (known at runtime; set until the clapperboard
clip says it's right). Holding (nothing newer is due: the current frame
repeats) and skipping (several came due: only the newest is shown, the
older are let go) are what the rule does, not states. Any frame rate on
any refresh comes out of it: 24 fps on 60 Hz gives 3,2,3,2; 30 on 50
gives 2,2,1; 25 on 50 gives 2. It replaces libdragon's `video_sync`
(moving averages, recovery, keyframe seeks), which assumes time and index
only go up; we never decode slower than real time, so letting go of
what's past is enough to catch up.

**One turn of the loop** (as first sketched):

    pump();                                        // mixer and loader
    while (some visible Vine has no head) {        // must (every visible Vine)
        pump(); vine_work(that Vine);
    }
    while (!framebuffer_free()) {                  // may: spare time, most useful first
        pump(); vine_work(most useful Vine);
    }
    draw(heads of the visible Vines); show();      // the renderer
    vine_advance(playing, speaker_heard(), renderer_appears_at());

As built (one Vine; there's no "must" any more: `vine_advance` takes what
it needs itself, never waits, and says whether a newer frame is now
current; when the decoder is behind it says no, the current frame is
held, and spare time decodes first). `player_play` (`src/core/player.c`,
rewritten 2026-10-18 evening to read top to bottom) does, turn after turn:

    speaker_mix();                                 // keep the audio buffers full
    due = vine_advance(playing, speaker_mixed(),   // read together, before
                       audio_get_output_latency(), // a framebuffer is obtained
                       display_get_output_latency());
    if (!due)
        decode_ahead_and_load(playing);            // release what the RDP drew, decode, load
    else
        ask on_frame what next: stop, or           // the caller's one question (player.h)
        draw vine_current_frame(playing) in a free framebuffer
                                                   // (spare work while none is free)

Serving work in priority order batches it by decoder, which is also the
cheap way to take turns (NOTES, "two decoders side by side": about 1%
grouped against 3% every slice).

(Told in full in "Flipping: the story" below: a flip moves which Vine is
*active*, and each Vine starts or stops by itself.)

**A flip:** stop the speaker and `vine_stop(current)`; when the new Vine is
ready (normally already), play `vine_audio(new)` on the speaker and
`vine_start(new)`, together. The carousel decides which clip goes in which
slot. The old Vine is rewound (`vine_rewind`) once nothing needs its
frozen frame, so it's ready again from its start.

**Starting over** is built (branch `restart`; NOTES 2026-10-18 late night
and 2026-10-19 evening): stop and rewind are two steps, so a frozen frame
can stay drawable between them. `vine_stop` halts the clock; `vine_rewind`
lets go of the Vine's own two frames, rewinds the decoder (`video_rewind`
keeps its header and buffers, and a frame on loan to the RDP stays valid),
and puts both streams' readers back at the clip's beginning
(`hi_stream_seek`, which never touches the card: the loader brings the
beginning next). Then the pre-roll makes it ready, as at the open. The
player starts a Vine over when its caller answers `PLAYER_RESTART`
(player.h); `tests/rewind.c` does it at a pass's end and in the middle of
the clip, and the smoke and full tiers run it. A rewind can come in the
middle of a picture; the decoder then puts its references back as they were
before that picture began, so it still never decodes into a referenced
picture and never drops one it decoded (an assert): with no free buffer, it
waits.

Opening a Vine blocks: about 17 ms on the simulated card (each stream's
open walks FatFs, ~5 ms; each header is one blocking read, ~2-4 ms).
Rewinding doesn't. A deck that takes a new clip mid-playback needs an
open that doesn't block ("Decks own the memory", open item 2).

In `player_play` the Vine on screen and on the speaker is one variable,
`playing`. A flip slots in as a step of the turn: on a flip, stop the
speaker and `vine_stop(playing)`, point `playing` at the new Vine, and
start it as the pre-roll does (`speaker_play`, `vine_start`). Spare work
then serves the neighbors too, and the draw draws two Vines while one
slides out (open question 4). Where the flip comes from is open question
5.

**A frame has two holders** (Nelson: "the Vine borrows it from the
decoder, and the RDP borrows it from the Vine"). The Vine holds it until
its time has passed; the renderer holds it from handing it to the RDP
until the RDP's done callback (the full sync at the end of the frame).
**Whoever lets go last sends it back to the decoder.** The Vine never
thinks about the RDP, the renderer never thinks about time, and a stopped
Vine's frozen frame still on screen during a slide-out can't be freed
by its rewind: the renderer still holds it. (Built 2026-10-17 evening,
step 1: libdragon change C; the decoder counts references, rewind keeps
referenced frames, and the player lends drawn frames to the RDP.)

**Still open, each inside one operation:**
1. *The seam*, in `vine_advance`: **built** (step 4) as talked through:
   two bits, which pass the audio is in (flips when the mixed position goes
   down) and which pass a frame is in (flips when a frame begins a pass:
   frame 0, said by `vine_advance`);
   never more than one pass apart. Needs the audio's loop length, never
   the video's. Found by its tests: audio *shorter* than the video (the
   hard clip, 21.9 ms) shortens the last frame to 1 vblank or lets it go;
   audio *longer* by more than a vblank (2014-05-11, 22.2 ms) holds the
   last frame 3, sometimes 4 vblanks, at every seam (the audio's tail
   plays under it). Remedy if wanted: trim the audio's loop to the video's
   length (wav64's loop end, once the video's length is known from the
   first pass) or at encode.
2. *`vine_open` onto a new clip without reallocating the decoder.*
   Answered by "Decks own the memory": the deck owns the picture pool and
   the decoder's working memory, a decoder is made on it and owns none of
   it, so closing frees nothing and a picture still on loan is just busy.
   Not "point a decoder at a new reader": that was turned down.
3. *K*, the depth that counts as ready: **2** (measured, step 3). With
   the fork's `poll-room` (branch `poll-room`, e6604ba; NOTES, "poll-room:
   decoding ahead makes its own room") decoding ahead makes room in the
   decoder's bitstream buffer itself, so being ready no longer needs a
   clip's first K+2 pictures to fit its 32 KB, and neighbors decoding
   ahead with nothing taken (flipping) don't hit that wall; a single
   picture too big for the buffer asserts. K = 3 and 4 then work (frame 0
   on screen for 2) but only add latency (+45, +80 ms), so K stays 2.
4. *Two frames in one draw* (a flip draws two Vines): libdragon's YUV
   blitter interleaves a frame's U and V planes into one internal buffer
   (yuv.c, `yuv_tex_blit_setup`) that the RDP reads later, so the second
   blit of a draw would overwrite what the first is still drawing from.
   The renderer needs a buffer per frame drawn in a draw, or a sync
   between the two blits. Found while building step 1; not a problem with
   one frame per draw.
   **Direction (Nelson, 2026-10-17 evening; not built):** the renderer
   draws the Vines, rather than being a canvas others draw on, so it owns
   the color buffers. And since the need is per frame drawn in the same
   draw, not per deck, it needs at most two (the two visible Vines during
   a flip; ~25 KB each for 224x224), with no deck-to-buffer association at
   all. That means libdragon's YUV blit taking its U/V buffer from the
   caller instead of its one static `internal_buffer` (a fork change).
5. *Where a flip comes from* (Nelson, 2026-10-18 night). The player asks
   its caller what to do next once per frame (`player.h`); a flip could
   be one more answer (`PLAYER_FLIP_NEXT`, ...). Open: does the player
   hold the list of all the Vines, or does whoever answers hold it and
   hand the player one Vine at a time? And what does the callback need to
   be told then (which Vine a frame is from)? To settle with the flipping
   story, before building it. For the crash cut the answer grows by *flip
   next* and *flip previous* ("Flipping: the story"); who holds the list is
   still open.

**Built so far, and next** (NOTES has each step):
1. *Frames with references* (step 1, 2026-10-17 evening): the decoder
   counts references; the renderer lends each drawn frame to the RDP
   until the RDP has drawn it. That is the renderer's half of "two
   holders", done.
2. *The player as one Vine* (step 2, 2026-10-17 evening), no behavior
   change: `src/core/vine.c` (decoder, audio, streams, clock), `src/core/renderer.c`
   (blitter, framebuffers, fps limiter, frames lent to the RDP),
   `src/core/speaker.c` (the mixer channel; `speaker_time` still the *mixed*
   position), the deck, and `src/core/player.c` as the loop (pump, must, may,
   draw, and today's "frame 0 restarts the audio"). Step 2's Vine is
   today's: `vine_advance(v, time)` takes the next frame and libdragon's
   `video_sync` lets go of late ones; the Vine holds one frame at a time.
3. *Pre-roll* (step 3, 2026-10-17 evening): `vine_ready` (K = 2 frames
   waiting, measured over 1-4; one unit of the audio cached past its
   reader), and the loop starts the Vine only once it's ready. Frame 0 on
   screen for exactly 2 vblanks. The Vine now opens and closes its own
   streams (readers wrap them), so it can ask its audio stream what's
   cached.
4. *The heard clock* (step 4, 2026-10-17 night): `speaker_heard`, the
   audio looping by itself, `renderer_lead` (the fps limiter gone),
   `vine_advance(v, heard, lead)` with the one rule (a pure function with
   its own tests) and the seam's two bits, the offset dial at 0; current
   and next, taken and released (libdragon change C: `video_take_frame`).
   "Frame 0 restarts the audio" and libdragon's `video_sync` are gone.
   Frame 0 waits for its audio: it appears at the first vblank after its
   first sample, ~110 ms later than step 3 (the AI's 10 buffers, 160 ms,
   are the audio's own latency).
5. *Flipping* (see "Flipping: the story" below): first the crash cut
   (three decks, the active Vine, `vine_stop`; needs open questions 2 and
   5), then the experiment (needs open question 4).

## Flipping: the story (2026-10-18 night, for review)

The shape before any code, in two steps. Plain words; every number here is
an estimate until it's measured.

**Two steps, in this order.**

1. **The crash cut.** A press, and the next Vine is simply there in place
   of the last. It carries all the real machinery: the decks' states,
   neighbors pre-rolling in spare time inside a loop that's already
   playing, stopping and rewinding the outgoing Vine, reusing the far deck,
   nothing starting before it's ready, and the time from press to picture.
   It needs none of the experiment's: nothing drawn every vblank, never two
   Vines on screen, no color-buffer question in the renderer (open question
   4), no audio crossfade. The loop's rhythm stays as it is; the player's
   one question gets two more answers, *flip next* and *flip previous*. At
   the end of this step, Alex can use it.
2. **The experiment.** Slides, fades, easing: several ways a flip could
   look, tried side by side to see which feels right. Designed story-first
   once step 1 has shown how the decks really behave (sketched at the end).

**The decks.** Three equal decks: the playing Vine in the middle and a
neighbor each way, the Vine before it and the Vine after it in the feed.
A Vine in a deck is always in one of these states:

- **loading:** its streams filling from its start, its decoder
  pre-rolling, in spare time. Nothing to show yet.
- **ready:** its first frames decoded (K = 2) and the start of its audio
  cached. Waiting.
- **playing:** on the speaker, its clock running, its frames following
  its audio.
- **stopping:** on the way back from playing: off the speaker, its decoder
  rewound, its streams back to their start. From there it's loading again,
  and soon ready.

**One Vine is active.** Whoever decides (the player's one question in the
crash cut; a director later) only says which Vine should be **active**. It
never starts or stops a Vine, and never marks one ready. Each Vine moves
toward that by itself, turn after turn:

- active and ready: it starts playing;
- active but still loading: it keeps loading, and starts the moment it's
  ready, with nobody coming back to ask;
- playing and no longer active: it stops, rewinds and settles back into
  ready, so flipping back is instant (and starts that Vine over, as decided
  before: item 7 under "Still open");
- not active and not playing: it loads until it's ready, then waits.

Like a thermostat: you set what you want, and the machinery works out
when. Exactly one Vine is active, so at most one plays; for a moment none
may, while the active one isn't ready yet. Readiness happens by itself,
because a Vine is in a deck. Hammering stops being a special case: five
fast presses move the active mark five times, and whichever Vine it ends
on plays as soon as it can.

**A press, in the crash cut** (estimates, to measure; the target is about
100-200 ms from the press to the new Vine seen and heard):

1. *The press is seen.* The player asks its question once for each new
   frame of the playing Vine, so a press waits for the next new frame: up
   to one frame, 33 ms at 30 fps (40 at 25). That's when the controller is
   read.
2. *The active mark moves* to the neighbor. The outgoing Vine stops: off
   the speaker, its picture no longer wanted. The incoming one is normally
   ready (it had all of the last Vine's playing to get there), so it starts
   on the same turn: its audio on the speaker, its clock from zero.
3. *Its first sample comes out* after the audio's own output latency, the
   audio already queued in the audio interface: up to about 160 ms
   (measured at step 4: frame 0 goes up about 110 ms after the start). By
   far the biggest term.
4. *Frame 0 goes up* at the first vblank after its first sample is heard:
   up to one more vblank (17 or 20 ms).

That's roughly 110 to 210 ms, and the audio interface's queue decides it.
It raises two open questions: the audio queued when the press comes is the
outgoing Vine's, so it plays out under whatever is on screen (unless the
queue can be cut short at a flip, which would also bring the new audio
sooner); and what the screen shows for those ~110 ms (the outgoing Vine's
last frame, held; the incoming Vine's frame 0, held until its audio comes;
or nothing).

**After a flip** the window moves one Vine along the feed. The Vine that
was playing is now the neighbor behind: it rewinds at once (in the crash
cut it's off screen at once) and is soon ready again. The deck on the far
side, holding the Vine two back, takes the Vine after the new neighbor
ahead: it closes the old clip and opens the new one in the same deck, with
no memory allocated or freed (the deck owns the memory: "Decks own the
memory"), and starts loading.

**Priorities** (the crash cut forces them; partly settled). Settled (item 7
under "Still open"): a stream knows only whether its Vine is playing;
playing streams come first, least runway first; a stream that isn't
playing keeps its beginning ready, at lower priority. "I/O: the story"
turns these into two classes of transfer (must by a deadline, should by a
rank) and gives the low-water mark its meaning. Open:

- "Least runway" means a deadline for the playing Vine's streams (its
  frames and audio come due) and only "eventually" for a neighbor's (it has
  no deadline until it's wanted). How the low-water mark follows from the
  card's worst-case refill time is still open too.
- Between the two neighbors: probably the one in the direction of travel
  first, since the next press is likely the same way.
- The same question for decoding: spare time decoding ahead for the
  playing Vine, against pre-rolling a neighbor to ready. Probably the
  playing Vine until it's comfortably ahead, then the neighbor in the
  direction of travel, then the other.

**Open questions for the crash cut:**

1. *The screen while the active Vine isn't ready* (hammering past what's
   pre-rolled): refuse the press (honest, but it feels unresponsive), show
   a placeholder card until a frame exists and let it come alive, or
   remember the press and flip the moment it's ready. The placeholder looks
   the most alive, if it looks deliberate rather than broken.
2. *Asking while nothing plays.* The player asks once per new frame of the
   playing Vine. While the active Vine is still loading nothing plays and
   no new frames come, so a press then would go unseen until one does. The
   question has to be asked at least once a turn, or a vblank, while
   nothing is playing.
3. *Input:* up and down, on the d-pad or the stick. A discrete feed that
   snaps: one press, one Vine; holding repeats at a capped rate. Not an
   emulated scroll view: there's no touchscreen, and a drag would leave
   "which Vine is playing" ambiguous.
4. *Who holds the list of Vines* (open question 5 under "The Vine: the
   story").
5. *The outgoing audio:* cut at the press, or a quick fade. A fade means
   two sounds at once for a moment, on two mixer channels; the clock is
   only ever the playing Vine's.

**Step 2, sketched (later): the projectionist and the director.** The
player is the projectionist: the decks, the playing Vine's clock, the
speaker, the renderer, color planes into pictures. It guarantees the rules:
at most one Vine playing, at most two on screen. A director is the policy:
it reads the controller, says which Vine is active, and says where each
visible Vine's current frame goes on screen (a rectangle, maybe partly off
screen). It owns the animation and the feel: rate limits, held buttons,
slide timing, the hammering policy, tricks to hide pre-roll. It never loads
anything, never marks anything ready, and never touches a framebuffer.
Comparing experiences means swapping directors over the same machinery (a
crash-cut director, a slide director, an eased one, picked by a button or a
build option), not keeping branches. To settle then:

- drawing every vblank while something moves (today the player draws only
  when a newer frame is due), so the player's question becomes "what's on
  screen this vblank?";
- two placements in one draw: open question 4, the renderer's color
  buffers;
- an outgoing Vine's frozen frame still drawn while it slides off, so it
  rewinds once it's off screen (the frame's references already allow it);
- an outgoing sound fading on its own mixer channel while the clock
  belongs only to the playing Vine.

## I/O: the story (2026-10-19, for review)

What reading the card becomes once several Vines load at once: the playing
one, its neighbors, opens and rewinds while something plays. Plain words;
the numbers are estimates until measured. It generalizes the loader
("Loader", above) rather than replacing it: "least runway first" survives
as the must key, the earliest "runs out at" first.

Settled in review, 2026-10-19 night (NOTES has the talk): **keys, not
deadlines** (nothing in the system works to finish anything by a given
time, so nothing is called a deadline); **reserved slots**; **whoever
blocks builds the wait** (no layer offers it); **FatFs's reads are
transfers like any other**; and the first build, in steps ("Step 1, and
what follows", at the end).

**The cast, in layers.**

```
  streams      decide what they need next and how urgently
     │         (a playing stream below its mark: must, keyed by when it runs out)
     ▼
  reads        one need each: "unit 41 of this file into this slot".
     │         Each step asks "do I already know X?" and turns the first
     │         "no" into one sector transfer. They consult the caches.
     ▼
  I/O layer    knows only transfers: sectors from the card into memory,
     │         with a key, lowest first. Nothing about files or streams.
     ▼
  devices      the SD controller (one command at a time, through the
               mailbox) and the PI DMA engine

  caches (data, not a layer): where files begin; where a file continues
  (the chain map); the stream's units (the existing cache, U/S/N)
```

- **A stream** decides what it needs next and how urgently, and creates a
  read for it. It has at most one read at a time.
- **A read** is the state machine for one need. Its steps are questions,
  each answered by a cache: where does this file begin? where does this
  part of it live on the card? is the data already here? A step whose
  answer is cached is skipped; the first one that isn't becomes **one
  transfer**, of the sector that answers it. A read has at most one
  transfer outstanding, and its state lives entirely inside it. A read
  carries a key, set by its stream, and its transfer carries the same key.
  A read promises nothing: it does its steps in order.
- **The I/O layer** runs transfers. It decides whose goes next, starts it,
  notices when it's done and says so. It never sees a read's state, a
  file, or a stream.
- **The caches** are data. Where every file begins is prefilled at boot;
  the chain map fills as reads need it; the unit cache is the stream's own,
  as today.

**Mapping is a phase of a read, not a boot step.** How much of the map is
known before anything plays is a knob, not a mechanism: none, where every
file begins, or everything. The mechanism is the same in every case (a read
skips the steps whose answers are cached), so the knob can be turned later
without touching it. The minimal prefill is where every file begins: that's
a name lookup, a scan through the directory, and it's the one part that
can't be made incremental cheaply.

What a mapping step costs: on FAT32, one sector of the allocation table
describes 128 clusters, about 4 MB of file at the usual 32 KB clusters, so
a ~700 KB Vine's whole chain is usually one table sector, sometimes two.
exFAT can mark a file as one contiguous piece, which needs no table reads at
all. So mapping is one ordinary sector read at a sector we can compute, not
a new kind of operation.

Measured (branch `rewind`, NOTES 2026-10-18 late night): opening a Vine
blocks about 16.6 ms on the fake card today: the video stream's open 5.7 ms,
`video_open_reader` 4.2 ms (one blocking 4 KB header read), the audio
stream's open 4.8 ms, wav64's open 1.9 ms. The two stream opens cost about
the same although the video file is about five times the audio's, so most
of that cost is fixed per open, not proportional to the file: it isn't the
chain walk. Where it goes is still to be measured (count the fake card's
reads for one open). FatFs's fast seek is off (`FF_USE_FASTSEEK 0` in
libdragon's `ffconf.h`); "Where the file's sectors are", under "Loader", is
FatFs's ordinary path.

**FatFs is the oracle.** On the host, FatFs compiles next to our own small
read-only FAT walker, and the two must agree on where every file is, over
many generated card images: fragmented files, long names, odd cluster
sizes, exFAT. The walker is a few hundred lines; the format is simple. At
runtime, FatFs's sector reads go through the I/O layer as transfers, must
with key 0, its disk-read function building the wait itself ("Blocking",
below); our walker replaces them once it agrees with the oracle.
Nelson's expectation is that FatFs isn't used at runtime in the end.

**A transfer and the order.** A request to the I/O layer is: these sectors,
into this memory, with a **key**: one unsigned 64-bit number. The I/O
layer's whole rule is **the lowest key goes next**; on a tie, whichever was
submitted first, taken from the pending list's order, not from a counter
(nothing that grows forever). That's all it knows about urgency. Keys are
compared in one instruction (libdragon builds with `-mabi=o64`, 64-bit
registers).

What a key means is the convention of whoever makes it: the layer that
knows streams and decks. Ours has two classes, the class in the top bit:

- **must** (top bit 0): the rest is a number, lower first. For a stream
  it's the moment its reader runs out ("runs out at": now plus the
  runway), on libdragon's 64-bit `get_ticks()`, which never wraps (the
  CPU's 32-bit counter wraps about every 91 s, and a wrapped time would
  sort wrong). **Must 0 is key 0, the most urgent there is:** whoever
  blocks uses it.
- **should** (top bit 1): the rest is a **rank**, lower first.

So every must sorts before every should, whatever their numbers. That
isn't "a should is a must with a far key" (shoulds mixed in among musts by
their value): the classes never mix. Keys are made only by two named
functions (a must from its number, a should from its rank), never by
arithmetic, so nothing carries into the class bit; the must one asserts
that its number fits in 63 bits (2⁶³ ticks is about 6,000 years). The same
key maker describes its keys for the logs ("must, runs out at 12.340 s",
"should, rank 3"), since to the I/O layer and in a raw log a key is just a
number. If another scheme is ever wanted, the key maker changes and the
I/O layer doesn't.

**Keys, not deadlines.** The I/O layer only sorts by a key; it never
compares one with the clock. Nothing above it works to finish by a time
either: a read does its steps in order, and a stream just knows when its
reader will run out. So nothing is called a deadline. A deadline would earn
the name if something planned against the clock, which is what running a
should between musts would take ("slack stealing", not chosen, below):
then a long operation would have to be split into steps, each due at its
own time, and the I/O layer would have to know the classes apart. Not
doing that is what lets a key be just a number.

Considered and not chosen: **asking instead of being told.** The I/O layer
could ask each waiting owner for its key at every admission, as today's
loader computes runway fresh: never stale, nothing to update. But the I/O
layer would call into everyone at every decision. With "runs out at", a
key stays true by itself while a stream plays steadily, so being told is
cheap: updates are rare refinements. (In step 1, where the number is still
runway in ms, updates are needed at each of the stream's moments; that's
only to keep step 1 identical to today.)

A request comes with a **handle**. While the request is pending, the handle
moves its key. Any time, it can cancel it. Once a transfer is admitted to
the card its key no longer decides anything.

**Cancelled means never told.** The contract is one sentence: **when cancel
returns, your memory is yours, and you'll never hear about that transfer
again.** It can be that simple because the requester's memory is written in
one stage only: the data goes card → the cart's SD buffer → PI DMA → RDRAM,
and only the DMA touches the requester's memory. So:

- *pending:* cancel returns at once;
- *on the card:* cancel returns at once; the card finishes into the cart
  buffer, the I/O layer discards that data, and the DMA never runs;
- *DMA running:* a PI DMA can't be stopped, so cancel waits for that one DMA
  to end, then returns.

That wait is the only blocking in cancel: rare (a cancel has to land inside
a DMA), and bounded by one DMA, a few milliseconds (to be measured). It's
counted from the start: how many cancels waited, and for how long. Only a
cancel from the main loop (a seek, a flip, a close) can meet it. A cancel
from inside a completion never does: completions run while the DMA engine
is idle ("One I/O call does everything that's ready", below), so there its
target is always pending or on the card.

Considered and not chosen:

- *A "cancelled" completion, later.* Cancel would never block, but every
  layer would have to know about cancellation: a read couldn't go away until
  its transfer's cancellation arrived, nor a stream until its read's. That's
  a pending intention spread through every layer, the same bookkeeping
  refused for "close waits for its frames" (decks owning the memory, below).
- *Letting a cancelled DMA finish writing while the I/O layer refuses to
  start any transfer over memory still being written.* Cancel would never
  block either, but memory would go on being written for a while after
  cancel returned, and the I/O layer would track overlapping destinations
  (Nelson: uncomfortable, both).
- *Relying on the pipeline's order* (a later transfer into the same memory
  lands after the cancelled one's DMA). Correct, but an invisible rule to
  remember.

If the wait ever matters, the contract can grow: a completion that says
"cancelled" can be added later without touching the requesters that don't
want it.

**Keys don't go stale.** An amount of runway would: it shrinks every frame
whether or not anything happens. "Runs out at" is a moment ("12:47:03.250");
it stays true as time passes, and changes only at moments the stream
already handles: its reader moves (a read), its run grows (a unit lands),
its reader jumps (a seek), or its role changes. At each, the stream gives
its read the new key, and the read gives it to its waiting transfer. The
lowest "runs out at" first is the loader's "least runway first" restated
on the clock. It's a little better than today's: today's loader compares
runways as of each stream's last read and ignores the time since, which
"runs out at" counts.

**Roles become classes.** The three tiers under "Still open", item 7, and
the flipping story's priorities map onto the two classes:

- a **playing stream below its low-water mark**: must, keyed by when it
  runs out;
- **neighbors' pre-roll**: should, ranked, the neighbor in the direction of
  travel first, then the other;
- a **playing stream above its mark, topping up**: should, ranked after the
  neighbors.

The rank values are named in one place by the layer that knows decks and
streams; to the I/O layer they're numbers. Must always goes before should:
no "slack stealing" (running background work while provably safe), since
the card has about 25 times the bandwidth one playing Vine uses. The
trade-off between must and should is made once, by where the low-water mark
sits, not at every decision.

**The low-water mark** is where a playing stream switches class. Picture a
tank of runway that playback drains at a steady rate:

```
  full window  ─────────────  as full as its slot memory allows
               ░░░░░░░░░░░░░  above the line: should (top up when the card is free)
  low-water    ─────────────
               ▓▓▓▓▓▓▓▓▓▓▓▓▓  below the line: must, keyed by when it runs out
  empty        ─────────────  starved: a frame or a sound comes late
```

Too high, and playing streams go must early and crowd out the neighbors'
pre-roll; too low, and a stream that goes must hasn't time left to be
refilled. Its lowest safe position is computed, not tuned: the one capped
operation that may already be on the card when the stream crosses its
mark, plus the worst-case chain to refill it (the lookups whose answers
aren't cached, then the data), plus a margin. With the fake card's model
("Transfer cost": 342 + 152.8·n µs) that's a few milliseconds, well under
one unit of video. Real cards occasionally stall far longer than average,
so the margin is the real term: **open** until a histogram of worst cases
from the console (after Montreal).

**Reads of several steps.** A read that needs a mapping step and then the
data gives every step the read's own key. Each time it submits its next
step, that step enters with the same key, so the most urgent read's next
step is always served first. No step has a time of its own and nothing
splits one: what keeps playback fed is where the low-water mark sits,
sized for the worst-case read, not the worst-case transfer. That worst
case is small and fixed: a cluster is at least one unit, so a unit's read
crosses at most one cluster boundary, and finding the next cluster is at
most one table sector. A unit is at most two transfers: one for the map,
one for the data.

**The entrance and the pipeline.** A transfer needs resources in turn. Only
the **entrance** is ordered by the key: getting a slot in the
cart's SD buffer. At most N transfers are admitted at once, N being the
number of buffer slots; after admission, each resource there's one of (the
card, the DMA engine) serves admitted transfers in the order they were
admitted.

- **Today N = 1:** the card reads into the buffer at address 0, and the DMA
  must empty it before the next read. One compound resource and one line:
  today's loader, unchanged in shape.
- **A gateware lever, later:** a buffer-offset argument for the SD read
  command and the buffer split in two make N = 2: the card fills one half
  while the DMA empties the other, and each stage stays busy with no
  decisions behind the entrance. (A bigger buffer could hold more slots;
  its size trades against the bitstream's load time and the CIC's.)
- **Priority inversion is bounded by construction:** nothing new starts
  until a slot frees, and at most N capped operations are ever in progress,
  so an urgent request waits at worst for the oldest one's current step,
  then goes through first.
- **Completions come out in admission order,** so a stream's data arrives
  in the order it was asked for.
- **A transfer can say which stages it needs:** an SD read needs the card
  and then the DMA; a cartridge ROM read or a write needs only the DMA. Other
  PI transfers fit behind the same entrance when they're wanted.

**Completions.** When a transfer is done, the I/O layer calls its
requester back. Completions are delivered **only inside the I/O call the
player makes**, on the main loop, never under an interrupt (if the I/O
layer ever learns of completions by interrupt, the interrupt only sets a
bit and delivery still waits for that call), so when they run is a known
point in the loop. A completion is bounded. It **may**: change its own
bookkeeping (flags, a cache entry, a tank's counters, a list insert);
submit or cancel transfers (a cancel there never waits: the DMA engine is
idle while completions run, below); tell its owner, which follows the same
rules.
It **may not**: decode, draw, mix, poll the video, wait for anything (a
blocking read included), touch the RSP or RDP, or loop over an amount of
data that isn't fixed. A completion never hears about a cancelled transfer:
cancelling ends it silently (above). Who tells
whom is short and fixed: transfer → read → stream, and it stops there (a
stream still never wakes its consumer: the decoder's next cheap poll finds
the data, as under "Still open", item 7). A completion can submit the
read's next transfer at once, which keeps the card busy.

**Blocking: whoever needs it builds it.** Neither the I/O layer nor a read
has a call that waits. Whoever can't go on without the data builds the
wait at the edge, from two pieces: make its transfer a must with key 0,
then keep making the I/O layer's one call until its own condition holds.
For `hi_stream_read` that's "my bytes are in the run" (its loop today);
for FatFs's disk read, "my sector is in my buffer", a flag on its own stack
that its transfer's completion sets. The one promise this needs from the
I/O layer: a must with key 0 is admitted next, after what's on the card and
any must 0 that came before it. At worst it waits for what's already in
flight, which the per-operation cap keeps short ("Blocking requests jump the
queue", under "Loader", is this). The only wait inside the I/O layer itself
is cancel's, for a DMA under way (above): part of cancel's promise, not a
way to block.

While a blocker waits, the I/O layer goes on delivering the completions of other
transfers, since each call delivers what finished: like interrupts serviced
during a wait. That's what keeps the other streams flowing during a slow
open. Two rules make it safe:

- *Nobody blocks from inside a completion.* Waiting means
  calling the I/O layer, and inside a completion the I/O layer is already on
  the stack, partway through delivering: its lists half-walked, the current
  completion unfinished. Allowing it would make the I/O layer reentrant
  (Nelson's point). Forbidding it keeps the I/O layer a plain, one-level
  machine.
- *Don't block while your own state is half-updated.* Your own callbacks may
  run during the wait, so be consistent before you start waiting.

In practice blocking reads happen at opens, outside any stream's
bookkeeping, so both are easy to keep.

**One I/O call does everything that's ready.** Each pass delivers what
finished, then starts what can start on each free resource, and the call
goes round again until a pass changes nothing. It's bounded: each pass
either delivers a completion or starts something on a free resource, and
there are at most N slots.

The order inside a pass matters for one property. A transfer completes
exactly when its DMA finishes, and it's delivered before the next DMA is
started, so **while any completion runs, the DMA engine is idle**. That
holds with N = 2 too: while A's completion runs, B may be on the card, but
its DMA hasn't been started. It's what lets a completion cancel without
ever waiting (cancel, above). If delivery ever moved so that a completion
could run while a DMA is in flight, a cancel from a completion would wait
for that DMA: a small but real price (Nelson), which the assert below makes
visible rather than silent.

**Two asserts, so the rules fail loudly, not quietly:**

- *Reentrancy.* The I/O layer keeps a "delivering" flag, and asserts if its
  main call is entered while it's set (a blocker's wait is that call, so
  it's caught too).
- *Cancel during delivery.* Cancel asserts that, when it's called during
  delivery, the DMA engine is idle.

**The player** calls the I/O layer once a turn, for bounded work: everything
that's ready, as above. Each call is small, because the work itself happens
in the hardware. Decoding, mixing and drawing stay in the
player's loop, where they're read. There's no CPU scheduler (item 5 under
"Still open" stays the player's order of lines); if one is ever needed, it's
a component of its own that the I/O layer's completions could wake, not
part of this one.

**Not built yet, deliberately:** more than one buffer slot (N > 1), other PI
transfer kinds, slack stealing, a CPU scheduler, our own FAT walker. The
interface is shaped so each can come later without changing anyone above
the I/O layer; building them now would be designing for problems we don't
have.

**Reserved slots.** A slot of a stream's cache is in one of three states:

- **valid:** in the run, readable;
- **reserved:** promised to a transfer. Not readable, and no longer the old
  data either;
- **free.**

A stream reserves a transfer's slots when it submits it: the transfer
says where its sectors go from the start, so the I/O layer needs one
callback (done) and no other. If reserving pushes old units out of the
run's front, they're gone then, and the stream never offers them to a
reader again; a reader that wants them is outside the run, which is a
seek, and a seek cancels. So a transfer copies unless it's cancelled:
there's no question to ask between the card read and the copy, no shorter
copy, and no "dropped" case. (Today's loader makes room when the copy
starts instead; since a reader only moves back in a seek, even wav64's
VADPCM re-reads starting at or after the last read's start, the two choose
the same.)

**A transfer's life** (`src/io/io.h`): new (filled in by its owner),
waiting, admitted, then done or cancelled. It's submitted once; done and
cancelled are final, and transferring again means filling in a new one
(Nelson). The same memory can be reused at once: an admitted transfer's
card read and copy live in the I/O layer's own slot, so cancel lets go of
the owner immediately.

**Step 1, and what follows.** Built in commits, each verified on its own,
behavior first ("Refactors don't change behavior", rule list):

1. **Structure only** (built 2026-10-19 late night, a87bc40). `src/io/`: the transfer and its two parts, the
   entrance, the one call, completions, cancel (today's loader's
   "Transfers" and "The loader"). `src/stream/`: reads, one step each (the
   data; the map is still made at open), each stream with at most one. The
   must and should keys are today's runway in ms, given to the read at the
   three moments ("Keys don't go stale"), which is exactly what today's
   loader computes fresh, ties included: the same choices. A blocking read
   is a must with key 0 and today's loop. Cancel keeps today's abandon (a
   copy under way finishes into reserved slots no run includes and is
   forgotten; safe while there's one transfer at a time).
2. **Cancel waits** for a DMA under way, as its contract says ("Cancelled
   means never told"). As soon as step 1 verifies (Nelson). Built right
   after (branch `cancel-waits`): close becomes a cancel, and the waits are
   counted (`io_stats`, printed by the playback and two-decoders tests).
3. **Keys become "runs out at"** on `get_ticks()`: nearly one line, a
   policy change, measured on its own. Built (branch `runs-out-at`); still
   a should: musts below a low-water mark come with the decks, when a
   neighbor's pre-roll is a different kind of should to go before (Claude,
   Nelson asking whether to build it now on estimates: no observable
   effect until then).
4. **FatFs's reads become transfers** (must, key 0): opens stop waiting for
   the card to be idle first, since FatFs's transfers simply go next. Built
   (branch `fatfs-transfers`, 2026-10-20): the same card reads, in the same
   order (the stream test's trace, an exact fact, unchanged). FatFs's disk
   status answers from what's known, ready once initialized, since asking
   the card can't happen while a read is in flight (Nelson: the card is
   sealed in the cart; a missing one shows up as a failed read).
   `io_move_admitted`, which built the open's wait, is gone. FatFs's disk is
   `card_disk` (`src/io/`), mounted as `card:/`.
5. **One call does everything that's ready.** Step 1's `io_poll` does one
   thing per call, as today's loader: moves the admitted transfer along one
   part, or admits the next. Going round until nothing changes starts the
   next transfer a turn sooner: a timing change, measured on its own.
   **Tried 2026-10-20 (branch `io-rounds`, e2ed6da), not merged:** verify
   FAIL. The pre-roll got 11 ms later on every hard-clip run (106.6 to
   117.8 ms), 2014 NTSC two more frames held 3 (7 against 5), and the
   stream test's card read 972 more times for the same bytes copied. The
   idle turn was doing work: a read that waits can still be re-keyed,
   replaced or cancelled for free, and the stream leans on that (one-unit
   prefetches, chosen 10-16 while the loader was synchronous, which a
   blocking read replaces while they wait); and blocking opens stayed in
   one piece (with rounds, the video stream's prefetches run back to back
   through the audio stream's FatFs reads). So step 5 waits for the pieces
   that make it coherent: the Vine's life ("A Vine's life"), the walker,
   async opens; then it comes with the prefetch size, judged together on
   the player (Nelson: what matters is the system, not the stream test's
   counts). **Built with async opens** (branch `async-opens`, 2500ff8): no
   regression on the player, the prefetch size left as it is ("Async
   opens: the story").

`src/sd/` stays the SD device alone.

**Open:**

1. *Real card timings*, and with them the low-water mark's margin: a
   histogram of worst cases on the console.
2. *Where the ~5 ms of a stream's open goes*: count the fake card's reads
   for one open.
3. *The walker*: our read-only FAT code, verified against FatFs on the host.
4. *The decoder's `VIDEO_NEED_DATA`* also means "no free picture" today
   (MPEG-1 doesn't decode when no picture is free, and `video_take_frame`
   reports it as needing data). Two reasons share one name; it gets a
   status of its own with the decks owning their memory ("Decks own the
   memory").

## A Vine's life (2026-10-20, for review)

**Why now** (Nelson). A Vine goes from cold to playing in steps: its
streams open, they bring the start of each file, its codecs open on what's
there, it decodes its first frames (pre-roll), and then it can play. Today
most of that is one call, `vine_open`, which blocks about 16.6 ms on the
fake card (the streams' opens through FatFs 10.5 ms, the codecs' header
reads 6.1), and the rest is the player's pre-roll loop. A Vine opening while
another plays (the crash cut) can't block like that. Naming the steps as
the Vine's states lets the slow ones leave the open one at a time, without
the shape changing again.

**The states, only the ones that exist today:**

- **warming:** `vine_open` has opened the two streams (still blocking,
  through FatFs, until the walker) and returned. Each stream's ordinary
  prefetch brings the start of its file.
- **open:** the codecs are open. It gets here from warming once both
  streams have their warm minimum cached: then `video_open_reader` and
  `wav64_load_reader` run, and their header reads find the bytes there, so
  they don't wait. The Vine decodes ahead: pre-roll is this state's work,
  not the player's.
- **playing:** its clock runs, from its first sample.

**A Vine manages itself** (Nelson: Vines, the active one most of all, manage
themselves as far as possible). Whoever decides says only which Vine is
**active** (`vine_set_active`; "Flipping: the story", "One Vine is
active"), and can ask a Vine to start over (`vine_restart`). The Vine does
everything else by itself, in `vine_work`, its one step per turn, which
never waits:

| state | its step |
|---|---|
| warming | if both streams are warm, open the codecs: open |
| open | decode a step ahead; if it's active and ready (`vine_ready`: frames decoded, the start of the audio cached), start its clock: playing |
| playing | decode a step ahead; if it's no longer active, stop and rewind: open, at its start |

`vine_restart` stops a playing Vine and rewinds it, at once: it's open
again, at its start, and starts again by itself once it's ready, since
it's still active. (The frame on screen stays up: nothing newer is drawn
meanwhile.) Being active is a mark, not an event: the Vine moves toward it
each turn, and nothing has to be remembered.

**The loop connects; it doesn't decide.** A Vine never touches the speaker
or the renderer (`vine.h`). Each turn, right after the Vine's step, the
loop makes them follow the Vine's state: a rule checked every turn, not a
moment someone has to catch.

- The speaker plays the audio of the Vine that's playing, from its first
  sample, and stops when none is.
- The renderer and the A/V log open once the active Vine is open (its
  info: size, frame rate, the audio's rate).
- A new frame is drawn when the playing Vine has one.

So the player has no pre-roll and no start of its own: its loop has one
shape (mix; the Vine's step and the I/O; follow; draw), the same at the
open, at a restart and, later, at a flip. With one Vine, it's made active
once, after `vine_open`. The logs keep their marks: "ready" is the turn the
Vine starts playing. (Nelson, for later: whether starting and stopping the
audio can itself be downstream of something noticing which Vine is
active.)

**How warm: a knob per stream, tuned** (Nelson: "we tune it until it
works"; making the codecs' opens asynchronous is a much larger change,
still possible later). `VINE_VIDEO_WARM_BYTES` and `VINE_AUDIO_WARM_BYTES`:
how much must be cached from the start before the codec opens. The gauge is
already in every run's log: each stream's `blocking=` count, 1 today for
both (the header read inside the open), 0 once the knob is right. Too small,
and the open still works, with a blocking read. Start: 4096 each (one unit,
each stream's first read).

**The info comes with open.** `vine_info` (size, frame rate) and
`vine_audio` exist once the Vine is open, not right after `vine_open`.

**What changes, measured:** the codecs open a few turns later, after the
streams' first reads land, instead of blocking for them; the renderer opens
once the Vine is open. The pre-roll ("ready ... ms after open") and frame 0
may move either way: the verify says. Expected in the logs: `blocking=0`
for both streams.

**Built, the first part** (branch `vine-states`, 879d241: the states and
the warm knob, the player still pre-rolling and starting): `blocking=0`
for both streams in every run; the pre-roll about 4 ms sooner (hard clip
106.6 to 102.3 ms) and frame 0 a vblank sooner (hard NTSC 260.9 to 244.2
ms, PAL 253.9 to 233.8). Verify's two FAILs follow from the earlier start,
at every layout: rewind NTSC's A/V median +10.5 ms (baseline +4.5, still
within a vblank), hard PAL 3 frames trading between 1 and 2 vblanks (2
allowed). To approve as baselines once the rest is built.

**Built, all of it** (branch `vine-states`, 2026-10-20): the Vine manages
itself (its active mark, `vine_restart`); the loop's turn is the same in
every state, connecting only through `update_speaker`; the renderer opens
once, for every Vine's format (`media.h`), asserting on a frame that isn't;
spare time runs the I/O's step before the Vine's. The reds were the loop
seam at a new start phase (NOTES); new baselines (Nelson), and verify full
PASS against them.

**Open: the loop's shape** (Nelson, 2026-10-20, after building it: "we're
getting closer"). Where `update_speaker` sits: it feels like output, next
to `speaker_mix`, not like work (Claude: both at the top of the turn, and in
the wait for a framebuffer). And the shape for drawing every vblank, for
animation: the draw paced by the display (a free framebuffer), not by a
frame coming due; then the draw's CPU time is time with no I/O and no
decoding, the first thing to measure.

**Not now:** the streams' opens stay blocking (the walker makes them
transfers); a neighbor Vine, decks and the crash cut come after.

## The walker: the story (2026-10-20; built)

**Why.** A stream's open was FatFs's: `map_file` (`hi_stream.c`) opened the
file and followed its cluster chain with one `f_lseek` per cluster, all of
it blocking. The two streams' opens were about 10.5 ms of a Vine's open
(NOTES 10-18), most of it a fixed cost per open, not the chain. FatFs is
synchronous by nature, so as long as it's in the open, the open blocks.
Nelson's expectation, from the I/O story: FatFs isn't used at runtime in
the end. The walker is our own small, read-only FAT32 code that does what
`map_file` needs, and nothing else.

**What it does:** finds a file by its path on the card and says where it
is: its size, and its pieces on the card as extents (runs of contiguous
sectors, the stream's word). It reads nothing else: no file data, no
writes, no free-space map.

**FAT32 only** (Nelson). We format the card ourselves; anything else is an
assert, with what it found. Sectors of 512 bytes; any cluster size FAT32
allows. The volume may start at sector 0 (a "superfloppy", as our images
are, `make-sd-image.sh`) or in the first partition of an MBR (as cards ship
formatted). Long names (VFAT), since ours are long
(`2016-05-01.ixWOBgjwE76.m1v`), matched without regard to case, as FatFs
does; folders, by walking each one in the path.

**The walker never reads; it asks.** Its logic is a small state machine
over sectors: started with a path, each step either asks for one sector
(by number) or is done. Whoever drives it brings the sector and steps it
again. So the same walker code runs:

- on the host, against an image file, next to FatFs (the oracle, below);
- on the console, driven blocking at first: each sector a transfer with
  key 0 and its wait, like FatFs's disk today (`card_disk.c`), a drop-in
  for `map_file`;
- later, driven by transfers that come back (async opens), with no change
  to the walker itself: that's why it asks.

What it asks for, in order: the first sector (an MBR or the boot sector);
the boot sector, if it was an MBR; then, for each folder in the path and
for the file, the folder's sectors until the name turns up, following the
folder's own chain through the FAT; then the file's chain, one FAT sector
at a time (one FAT sector maps 128 clusters: at 32 KB clusters, 4 MB of
file, so a Vine's chain is one or two). The mount (the first two steps)
happens once.

**FatFs is the oracle.** On the host, FatFs (libdragon's, built for the
host with a disk that reads the image file) and the walker map every file
of every generated image, and must agree on every extent, and on every
file that isn't there. The images are made with `mkfs.fat` and `mtools`,
as ours are, varied where the walker could go wrong: cluster sizes (512
bytes to 64 KB; at 512 bytes a chain crosses FAT sectors); fragmented
files (copy, delete, point FSInfo's free hint back at the start, copy
bigger, so chains jump), up to exactly 32 pieces and one more; names long
and short, upper and lower case, many files (a folder longer than a
cluster), folders inside folders, long names gone stale (orphaned by a
rename that didn't know them, or with a part from another); superfloppy
and MBR. And the cards it must refuse, each with what it must say: blank,
exFAT, FAT16 alone and in an MBR, GPT, 4096-byte sectors. The test fails
if the images stop covering 32 pieces, more, or a refused card. The host
test is in tier 0 (`make player-verify`, `make player-fat32-test-host`), next to the
I/O layer's.

**On the console, the switch.** `map_file` asks the walker instead of
FatFs, blocking as today, through `card_disk_find` (`card_disk.c` owns the
walker's volume, mounted by the first find). The stream keeps the walker's
extents (`fat32_extent_t`). The card comes up at boot (`card_disk_mount`,
asserted by `boot`: Nelson), not on the first read, so a Vine's open
doesn't pay for it. Measured: the opens' time and the fake card's
reads per open, against FatFs's. The stream test keeps reading its
reference bytes through FatFs (`fopen`), so at runtime too every byte a
stream brings through the walker's runs is checked against FatFs's.

**Where it lives:** `src/fat/` (its own folder: it knows FAT32, which
neither the I/O layer nor the streams should). Name to settle (Nelson):
`fat32.c`, with `fat32_find_t` the walk, `fat32_find_start(path)`,
`fat32_find_step(sector)`, and what it found.

**Measured** (NOTES 10-20, evening): the time is the reads (about 0.6 ms
each on the fake card), and the walker reads what FatFs did, less FSInfo
at the mount: the hard clip's video 8 reads against 9, its audio 8 and 8.
So blocking, it's about as fast. What it buys is the shape: the open can
be driven by transfers that come back.

**Open: a Vine's second find** walks the root folder from its start again
(7 of its 8 reads; FatFs did the same). Talked through (Nelson, 15:42):

- One find for both of a Vine's files: odd (Nelson), a call that opens two
  files; it puts what a Vine is into the filesystem.
- A small cache of filesystem sectors under the walker (`card_disk`
  answers from memory): the walker unchanged, and never stale, since the
  card is sealed and nothing writes it. But an oldest-out cache smaller
  than the folder misses on every read of a second scan from the start
  (the first scan's tail is evicted before the second reaches it): it
  helps our 11 clips, not a full card.
- Claude's suggestion: neither yet. With async opens the repeated reads
  stop stalling and only cost card time (about 4 ms a Vine), so measure
  it there. And knowing what's on the card (a listing at boot, or an index
  we write when we make the card), which decks need anyway, can keep each
  file's folder entry (its first cluster and size): then an open reads
  only its FAT sector, whatever the folder's size.
- Nelson: to come back to later. The real card has 267 Vines, three files
  each (11 entries a Vine with their long names): a root folder of about
  2,940 entries, 184 sectors. A find reads half of it on average, so about
  60 ms a file at 0.6 ms a read, about 120 ms a Vine, 240 ms for the last
  one (FatFs's the same). Our test card's 11 clips hide this. Two levers:
  keeping the folder's entries (above), and asking for many sectors at
  once. A read costs about 0.34 ms however small, plus about 0.15 ms a
  sector with its copy ("Transfer cost"), so the whole folder is about 90
  ms in single sectors, about 36 ms in one-unit reads (8 sectors, into a
  slot), about 30 ms in full ones.

**Not now:** async opens (the walker is ready for them); dropping FatFs
from the build (nothing reads through it at runtime now; the stream
test's reference reads and the mount are what's left); exFAT, FAT16,
writing.

## Async opens: the story (2026-10-20; built)

**Why.** Since the walker, the only blocking left in a Vine's open is in its
streams' finds. `vine_open` calls `hi_stream_open` twice, and each runs
the walker to the end, a transfer and its wait per sector: about 5 ms each
on our test card, and an estimated 60 ms each on the real card, whose root
folder holds 267 Vines ("The walker", open). Everything after the finds
already runs without waiting: the streams' first reads, and the codecs'
opens on warm streams (`blocking=0`). So the finds are the last of it. A
Vine that opens while another plays (a neighbor, the crash cut) can't stop
the loop for them. And step 5 of the I/O story (`io_poll` going round) was
parked until opens stopped blocking. It comes here too.

**Something sits between streams and transfers** (Nelson, talking it
through). The I/O story drew it: "reads", between the streams and the I/O
layer, each one need whose steps ask "do I already know where this is?",
the first "no" becoming a transfer. "Reads" was its name before we knew its
shape (Nelson). When step 1 was built, reads went inside the stream,
because with the map made at open a read was always exactly one transfer.
An async find is a read of several steps, so it's where the layer stops
fitting inside the stream. Making the find async inside the stream would
have the stream drive the walker. That ties it to FAT32, which the walker's
story says no stream should know (Nelson: keep streams about streams).

**Its shape is file I/O, asynchronous, with keys.** The card's files for
the streams, beside its sectors for FatFs (Nelson: `card_disk` is evolving,
a fine home; in a file of its own, `card_file.c`, for its host test:
"Settled", below). It offers two operations:

- **find:** a path in; one callback later, the file: its size and extents.
- **read:** a file, an offset, a length and memory in; one callback when
  the bytes are there.

Each lives the way a transfer does (`io.h`). The owner fills it in and
submits it with a key; while it waits, the owner can change its key; the
owner can cancel it at any time ("when cancel returns, your memory is
yours, and you'll never hear about it again"); it's told once, when it's
done, inside `io_poll`. Underneath, an operation is a little state machine
over transfers, keeping one transfer at a time. A find steps the walker on
each sector (the walker's volume is `card_disk`'s). A read today is one
transfer: its sectors, worked out from the file's extents.

**Its key is the operation's.** Every transfer an operation makes carries
the operation's key, and changing the key changes that of the transfer
waiting now and of every transfer after it (the I/O story, "Reads of
several steps"). A stream with nothing cached runs out now, so a find's
key is the moment it was submitted: two finds go in the order they were
asked for (a Vine's video, then its audio), and a playing stream's top-up waits behind an open's
sectors unless it's nearly out (the loader's "least runway first"). That's
right with one Vine. With decks, a neighbor's pre-roll gets a rank of its
own (the I/O story's roles), and this is looked at again there.

**What the stream keeps, and gives up.** It keeps what's about streams:
its cache (the slots, the run), its reader, when it runs out (its keys),
which units to bring next, and one operation at a time: a find, then reads.
It gives up the extents' arithmetic (`extent_of`, `sector_of`,
`sectors_of`), FAT32 and the card's volume, and making transfers itself.
It still knows where a piece of the file ends on the card, for now
(`card_disk` answers how far the file runs on in one piece from an
offset), so that a read is one transfer, as today. A read across pieces
(two transfers, one operation) would let that go; that's for later.

**Where a find's sectors land: the stream's own first slot.** A find is
given the memory it may use until it's done. While a stream is finding,
its run is empty and nothing is reserved, so it lends slot 0, which is
aligned for a copy. Once the file is found, the run starts at slot 0, as
it does today, and the first read overwrites the sector. The walk's own
state (about 600 bytes, mostly the long name being spelled) is in the
find, which is in the stream, as a stream's transfer is in it now; the
walker builds its answer straight into the stream's file. About 600 bytes
more per stream, 3.5 KB for the 6.

**What only the find knows waits for the find.** `hi_stream_size`,
`hi_stream_read` and `hi_stream_seek` need the file. On a finding stream
they build the wait the way a blocking read does: the find's key becomes
0, then they call `io_poll` until it's done. Each such wait is counted in
`blocking=`. The calls that don't wait: `hi_stream_found` (new),
`hi_stream_cached_ahead` (0 while finding), `hi_stream_name`,
`hi_stream_stats`. The player never meets the wait: the Vine asks
`hi_stream_found` before anything else (`stream_warm`), and its codecs open
only on warm streams. The test ROMs that open a stream and read it straight
away (the stream test, two decoders) still work: they wait, and their
`blocking=` counts grow by one per stream opened, so they need new
baselines. (The other way would be an assert, with each test building its
own wait. But a read already waits for its bytes, and this is the same
thing.)

**Close while finding** cancels the find, as it cancels a read: once close
returns, nothing more lands in slot 0.

**The walker's volume mounts at boot, with the card** (`card_disk_mount`:
one or two blocking reads, before anything plays). Then every find starts
at the root folder, and two finds at once don't both mount. The walker
gets a walk of the mount alone (`fat32_mount_start`: the same steps, ending
when the volume is mounted). `card_disk_find`, the blocking find, goes: a
find that has to block is the operation, at key 0, and its wait.

**The Vine** changes in one line: `stream_warm` asks `hi_stream_found`
first. `vine_open` stops blocking; nothing else changes.

**Then step 5, and the prefetch size if it's needed.** Step 5 regressed for
two reasons (the I/O story, step 5). Async finds take away the second: with
rounds, the video's prefetches ran back to back through the audio stream's
blocking FatFs reads, and each of those reads waited behind one (about 11
ms of pre-roll). The first reason is the prefetch size. A prefetch is one
unit, chosen while the loader was synchronous; while it waited, a blocking
read could replace it with a bigger read. With rounds it's on the card at
once, so the blocking read waits for it and then pays for its own. Bigger
prefetches would make that rarer, but the transfer cost table ("Transfer
cost") says big reads buy little throughput (2.6 MB/s at one unit, 3.2 at
eight), and they're the longest an urgent read may have to wait behind (a
full read takes about 10 ms with its copy). So step 5 is measured first
with the prefetch as it is; `PREFETCH_UNITS` (1 today) is tuned only if the
player's numbers ask for it, like the warm knob (try 2 and 4).

**Built in commits, behavior first, each checked on its own** (the quick
check), and **judged together** on the player, with verify full and the
numbers below (Nelson: the system, not the stream test's counts):

1. **The walker's volume mounts at boot** (`fat32_mount_start`): the same
   reads, one moved to boot. Host test: the mount alone, on every image.
2. **The layer, changing nothing.** `card_disk`'s find and read; the
   stream reads through them, and its open still waits for its find (the
   find at key 0, and `io_poll` until it's done: today's blocking find).
   The same transfers in the same order: every stream's trace and the card's
   the same as before.
3. **The find stops being waited for.** `hi_stream_open` returns finding;
   `hi_stream_found`; the waits above. The Vine's `stream_warm`.
4. **Step 5** (`io-rounds`, e2ed6da, onto this).
5. **The prefetch size,** if step 5's numbers ask for it.

**Measured, against main.** Already in every run's log: ready, frame 0,
holds and skips, `blocking=` (0 in the player, as now), the card's reads
and sectors. New, with a temporary probe: `vine_open`'s own time, and the
longest turn of the loop between the open and ready. Today that turn is
the open's own call, about 10 ms of finds on our card; afterwards it should
be well under a millisecond. With one Vine, the rest moves little, by
design: the finds take the same card time; what changes is that nothing
waits for them. Ready may move a little either way, since the finds' reads
now come between the loop's turns.

**Expected new baselines:** the stream test's and two decoders'
`blocking=` counts (above), and the timing facts at a new start phase,
with Nelson's OK, as always.

**Built** (branch `async-opens`, NOTES 10-20 evening, later): steps 1 to
4; step 5 not needed, the player's numbers didn't ask for it. `vine_open`
9.7 ms to 0.39 ms; the longest turn from the open to playing 9.7 ms (the
open's own) to 5.4 ms, a decode step that was there before. Ready the same.
The hard clip NTSC starts at a new phase (its audio heard about 10 ms
sooner). Step 5 brought no regression on the player this time; the stream
test reads the card more (its seeks discard prefetches on the card).

**Not now:** a read across pieces of the file; a Vine's second find
reading the folder again ("The walker", open); reading folders in bigger
pieces; neighbors, decks, the crash cut; musts below a low-water mark.

**Settled (Nelson, 16:43; Claude's calls where he had no strong view):**

1. **Names, and a file of its own.** The layer is `src/io/card_file.c`:
   `card_file_t`, a found file (its size and extents); `card_find_t` and
   `card_read_t`, the two operations. `card_disk.c` stays FatFs's disk and
   the card's bring-up at boot (the card, and both volumes: FatFs's and the
   walker's).
2. **Size, read and seek on a finding stream wait** (above): a read already
   waits for its bytes, and it's the same thing. `hi_stream.h` says which
   calls may wait (size, read, seek) and which never do (found, try_read,
   cached_ahead).
3. **A host test for the layer**, like the I/O layer's: `card_file.c` with
   `io.c`, the walker, and a fake card serving the walker's images. Each
   operation's life: a find going asynchronous, cancelled mid-find,
   re-keyed mid-find, a key-0 find going ahead of another; reads against
   FatFs's bytes.
4. **Step 5 on this branch,** its own commit on top of the finds, checked
   on its own: if it still regresses, main can take the finds without it
   (a fast-forward to the commit before).

## Choosing the start, then the loop's shape: the story (2026-10-20; built)

Two changes, in this order: the Vine's start becomes a moment chosen
against the vblanks, instead of whenever it happens to be ready; then the
loop takes the shape Nelson drew, the world first, then the outputs, then
work for later. The first makes the second safe to do, and possible to
show it changed nothing.

### Why

**Today the start's phase is luck.** While a Vine plays there are two
clocks: the heard audio, which is the Vine's clock, and the vblanks, the
only moments the picture can change (every 16.7 ms on NTSC, 20 on PAL).
The sync's rule shows, at each vblank, the newest frame whose time has
come in the heard audio, so a frame appears at the first vblank after its
audio is heard: the audio leads by 0 to one vblank. Where the audio's
timeline starts against the vblank grid, the start's phase, is wherever
the Vine became ready: `vine_work` starts its clock, and `update_speaker`
puts its audio on the speaker in the same turn, at the next sample the
mixer writes. Async opens moved it by luck (NOTES 10-20, evening, later):
the hard clip NTSC's audio heard about 10 ms sooner, frame 0 then 16.3 ms
behind it against 6.4.

**What the phase decides.** Not only the first frame:

- every frame's A/V offset in the first pass. A 30 fps clip on NTSC isn't
  quite 2 vblanks a frame (33.33 ms against 33.43), so the offset drifts
  about 0.1 ms a frame, and where it crosses a vblank a frame is held 1
  instead of 2. Started near 0, the hard clip's pass (94 frames, about 9
  ms of drift) should hold none; started near 16 ms, one comes within a
  few frames (likely the 3 held 1 since async opens). Estimates, from the
  frame rate: the measurement says;
- every pass after it, since each seam moves the phase by the difference
  between the audio's loop and the video's (22.2 ms on 2014, 21.9 on the
  hard clip): the f93 skips and the f169 long holds;
- every flip, later: each starts a Vine;
- verify: every change in when the start happens moves these facts.

### The start becomes a moment

**The sync chooses it.** When the Vine starts, its sync answers one more
question from what the loop already reads each turn (the audio latency:
how long until a sample written now is heard; the video latency: how long
until a frame obtained now appears; and the refresh rate): the vblank V
where frame 0 appears, the first one its first sample can reach (V is the
next appearance plus whole vblanks, the first at or after now plus the
audio latency); and the moment its first sample is heard, a little before
V (a lead of about 1 ms, so rounding never puts frame 0 a vblank later).
It's arithmetic, so it's in `vine_sync.c` with the rest, tested on the
host with made-up timings (`sync-test`).

**Worked out where it's used, fresh** (as built; the first draft had the
Vine keep the start as a moment for the speaker to meet later). When
`update_speaker` puts a playing Vine's audio on the speaker, it reads the
two latencies and the refresh rate together, right then, and asks the
Vine how long the mixer should wait before the first sample
(`vine_audio_wait`, which is the sync's `vine_sync_start_wait`). Nothing
waits between the reading and the starting, so nothing goes stale, and the
Vine keeps no new state.

**The speaker meets it, to the sample.** `speaker_play(audio, wait)` asks
the mixer to start the channel that many samples after where it writes
now: `mixer_add_event`, which runs a callback at an exact output sample
(the mixer splits its mixing there, at most one sample late, about 0.03
ms). Until then `speaker_mixed` says nothing is mixed. `speaker.c` stays
the only code that touches the mixer.

**The clock before the first sample** needs nothing: the clock is the
heard audio, and until the channel starts nothing plays, so no frame is
due. From the first sample on, frame 0 comes due at V, and every frame
after by the same rule as today.

**What it costs:** under a vblank of start time, if anything (frame 0
can't appear before V anyway). The renderer isn't involved: only the
display's latency, which the loop already reads.

**A restart** is a start like the first (the Vine's clock starts again
from its first sample), so it gets a chosen moment too.

### Then the loop's shape (Nelson)

Once the start is a moment, where the speaker's calls sit in a turn no
longer affects timing, and the loop can take the shape that reads:

```
each turn:
    // the world
    read mixed, audio latency, video latency
    due = vine_advance(v, ...)               the Vine's clock: is a newer frame due?
    if (due) next = on_frame(...)            the caller's say (later: flips)
    if (next == RESTART) { vine_restart(v); due = false; }

    // the outputs, from the world
    if (due) draw it                         video (waiting for a framebuffer runs spare time)
    update_speaker(v)                        audio: what plays (a start on its sample, or a stop)
    speaker_mix()                            ...and the audio device kept fed

    // work for later: once a turn
    if (!ran_spare_time) spare_time(v)       the I/O's step, the Vine's step
```

- **The world first:** the Vine's clock, and the caller's answer, since a
  restart changes the world (today it's inside drawing). Then the outputs
  follow the world in the same turn, and a restart draws nothing, as now.
- **The outputs, both every turn:** video when a newer frame is due, then
  audio (what plays, and mixing it: mixing is to the audio device what
  drawing is to a framebuffer). The video first, as built: the draw stays
  right after the facts it was judged by, the window it had before. Today's `continue` skips the speaker
  with the drawing. Drawing every vblank, later, is `if (due)` becoming
  always.
- **Spare time once a turn** (Nelson's flag): in the wait for a
  framebuffer, or at the bottom. `ran_spare_time` is the turn's own, not
  carried across turns (named so it says what happened: Nelson). (Unconditional spare time at the bottom would add a Vine
  step after every turn that waited.)
- `update_speaker` has one place, and so has `speaker_mix`; the restart's
  extra call goes.

### Built in commits, measured

1. **The start, chosen** (`vine_sync.c`, the Vine, `speaker.c`), the loop
   as it is. Host: the sync test gets the start's arithmetic (NTSC, PAL,
   latencies at every phase). Measured: frame 0's A/V offset at every
   pass-0 start (`av: pass 0 starts`), expected about 1 ms in every run;
   when frame 0 appears after the open; pass 0's holds; and the same
   timing facts on two runs of the same ROM.
2. **The loop's shape.** Measured: the timing facts the same as step 1's
   (the claim is that it changes nothing); the heard clock's self-check
   (the audio never runs dry: 0 steps off); the frame budget.

Then new baselines, with Nelson's OK: the start's offsets, holds and A/V
medians move, deliberately.

**Settled (Nelson, 18:28):** the lead is 1 ms, the easiest to maintain
(aiming exactly would leave frame 0's vblank to rounding). And "frame 0
with its audio" is best everywhere: a frame never appears before its
audio, so this start gives the smallest lead there can be (NTSC 30 fps:
the longest stretch before a hold of 1; PAL 30 fps: the 2,2,1 pattern's
offsets about 0, 6.7, 13.3 ms; 24 and 25 fps likewise).

**Built** (branch `start-phase`, NOTES 10-20 evening, latest): every pass
0 starts with frame 0 +1.1 to +1.2 ms after its audio, in every run and
layout; frame 0 drawn when it was; then the loop's shape, its verdicts
the same as the start's alone.

**Not now:** the seam itself (trimming the audio's loop to the video's
length, so every pass starts at the first one's phase); drawing every
vblank.

## The seam: each clip's audio exactly as long as its video (2026-10-20 night; built)

**Why.** Since the start is chosen, pass 0 begins with frame 0 1 ms after
its audio, every run. Every pass after it begins wherever its seam puts
it: the audio loops by itself, and each clip's audio file is a little
longer or shorter than its frames (NOTES 10-20 night: -28 to +22 ms), so
each wrap moves the phase. That's the f93 skips, the f169 long holds, and
2013 PAL's frame 0 up to 31 ms after its audio.

**The rule, from the files** (Nelson asked how to decide; measured): a
Vine's loop is its frames, so the audio's loop is exactly the video's
length, frames / fps. The sources' edit lists say each audio starts at 0
and how long it plays (though not that every source's first 45 ms are the
encoder's: NOTES 10-20, the leading silence; its own look); ffmpeg cuts only whole AAC frames off the end, so
our files run 3 to 22 ms past that. So: what runs past the video's end is
cut; what's missing before it (the authored audio ends up to about 28 ms
before the picture) is silence.

**Where: videoconv64, in the fork** (Nelson: fine to change the tool and
the fork). A flag, off by default, upstream-shaped: `--audio-match-video`,
"cut or pad the audio with silence to the video's exact length, so a
looping video's audio loops with its frames". With it, the audio is
extracted after the video is encoded (as `--seek` already makes it), to
exactly the encoded video's length: its frames (counted in the output) over
its rate, in samples at the extraction rate (ffmpeg's `apad`, then
`atrim`). `audioconv64` keeps the length (it did, to the sample). Our
`encode-media.sh` passes the flag.

**Then the media again.** The environment matches the manifest here
(Ubuntu 24.04, ffmpeg 6.1.1-3ubuntu5, x86_64): first re-encoded as it is,
to show the outputs reproduce (every hash the manifest's); then with the
flag, which should change only the `.wav64` files.

**Measured:** each `.wav64`'s length against frames x 32,000 / fps (the
pipeline checks it, for every clip); in ares, the last frame of each pass
held like every other (2 vblanks, 30 fps on NTSC), and the seams' holds
and skips (f93, f169) gone. (Not every pass starting at +1.1 ms, as first
written: a loop is never a whole number of vblanks, since the audio plays
at 31,995 Hz on the console and NTSC refreshes at 59.826 Hz, so the drift
through a pass goes on through the wrap, about 1.1 ms a pass on 2014. What
goes is the jump at each seam.) New baselines, with Nelson's OK: every
clip's audio changes.

**Built** (branch `seam`; the fork's `audio-match-video`, 00b78ad and
ce53a16; NOTES 10-20 night, later): the flag takes the video's frames over
the rate its MPEG-1 sequence header names (for a variable-rate source the
analysis's average isn't the rate the stream plays at); all 11 clips
within a sample; only the `.wav64` files changed; 2014's frames held 3 gone
(5 to 0), every pass's last frame held 2.

**Not now:** clips with a variable frame rate (2013-06-21, and, Nelson
says, a bunch more): ours is 165 frames at 25 fps, 6.6 s against the
source's 6.507 s, so its picture's timing is off before its audio's is.
Its own look.

## Decks own the memory (2026-10-18 night; brought up to date 2026-10-20 night; built)

What a deck holds, once a flip can put a different Vine in it while the RDP
may still be drawing the last one's frame. This answers open question 2
under "The Vine: the story".

**What's built.** The deck exists: `vine_deck_t` (`vine.h`), allocated once
by its owner (the player, today) and kept across clips. It holds the two
streams' caches (24 video slots and 10 audio slots of 4 KB, 136 KB), and a
Vine's streams borrow them. A Vine opens in two steps ("A Vine's life",
"Async opens"): `vine_open` starts the two finds and returns (0.39 ms);
the Vine warms until the start of each file is cached, and only then
does `vine_work` open the codecs, so the header is read from the cache.
What the deck doesn't hold yet is the decoder's memory.

**The problem.** The decoder makes its own pictures: one block of 3 + 4
(the one it's decoding and the two it predicts from, plus the four it may
decode ahead), 7 of 73.5
KB, 514.5 KB, made when it reads the header and freed by `video_close`.
And a frame's reference goes back through its decoder: a frame names the
video it came from (`video_frame_t::video`), and `video_frame_unref` asks
that video's codec to drop it. So `video_close` needs every reference
dropped first ("Every reference must be dropped before #video_close",
`video.h`; it asserts), and a deck can't close its Vine while the RDP still
holds one of its frames. Even without the assert, a picture the RDP gave
back after its decoder had gone would have nowhere to go. Two ways around
that are turned down:

- **Close waits for its frames to come back.** The wait is short (one RDP
  sync), but that isn't the cost. The cost is a pending intention:
  something has to remember "open a Vine here once the closing finishes",
  which is new state, and every later design has to work around it. A
  constraint that creates bookkeeping is refused.
- **Don't close; point the decoder at the new clip.** A decoder
  reinitialized halfway, keeping some of what it built from the old
  header, is more invasive than it sounds, and confusing. `video_open` is
  where the header is read and the one-time setup happens; it stays that.

**The design: the deck owns the memory.** It's allocated once, when the
deck is made, and it's two different things:

- **the picture pool:** the pictures frames are decoded into, lent out,
  reference-counted and returned;
- **the decoder's working memory:** the compressed-data (bitstream) buffer
  (32 KB) and the rest of what decoding needs.

A decoder is made **on** that memory and owns none of it. Closing it frees
nothing. **The references live with the pictures:** the pool counts them,
and a frame names its pool and its picture, not its decoder, so dropping a
reference reaches the pool whether or not the decoder is still open. The
decoder's own references (the pictures it predicts from, the ones queued
ahead) are references like any other, and closing drops them. A picture
the RDP still holds from the old clip is simply **busy** in the pool: the
new decoder decodes into the free ones, and the busy one becomes free when
its last reference drops. Close and open happen at once, with nothing
deferred and nothing to remember.

It's the rule the project already follows elsewhere: the caller owns the
memory and the module borrows it (a stream's slots are its caller's,
"Stream" above; the deck already lends them). And it makes the deck
literal: the deck is the memory and the Vine is the tape; swapping tapes
never touches the deck.

**Rewind is a different thing, and already safe.** Rewinding is the same
tape back to its start; reopening is a different tape in the same deck. A
frame can be kept across `video_rewind` (`video.h`), and the decoder keeps
its header and its buffers, so a rewind needs none of this and never
blocks.

**Sizes.** The memory is sized once, for the format we encode: width,
height, number of pictures. A clip whose header doesn't fit asserts at open,
as the fork already does when a picture doesn't fit its buffer. On a 4 MB
machine that limit exists anyway; this names it rather than adding it. For
MPEG-1, width and height are what size a picture (the color layout is fixed
by the format). A deck, measured ("Memory budget"): 547 KB of decoder (the
pictures and the bitstream buffer) and 136 KB of streams, 683 KB.

**The small allocations.** Opening the codecs also allocates small things
each time: the decoder's own structures (one of them, `mpeg1_decoder_t`,
2 KB aligned to 8 KB) and the audio's (`wav64_load_reader`: its state, the
VADPCM tables and buffers). Whether these come from the deck too, or stay
allocated at each open, is open: the fragmentation check below says
whether they matter.

**The video layer stays codec-agnostic.** `video_open_reader` already takes
the codec explicitly (`&mpeg1_codec`); only `video_open` picks one by the
file's extension. So the codec makes the memory ("MPEG-1 picture memory for
this width and height, this many pictures"), the generic open parameters
carry it to the chosen codec without looking inside, and the video layer
stays as generic as it is. It's a fork change, upstream-shaped: any program
that switches between videos would want it.

**Fragmentation.** Decks allocated early, once, as large blocks, and never
freed while flipping, are the strongest guard against a fragmented heap.
Rule 5's check (enter, leave, enter: the same free memory and the same
largest free block) proves it, with one new check: close a clip while the
RDP still holds one of its frames, open another at once, and everything
comes back clean.

**One pool per deck, not one for all.** A pool shared by every deck would
use memory more flexibly (the ~300 KB held in reserve under "The Vine: the
story"), but it reopens starvation: a neighbor's pre-roll could take
pictures the playing Vine needs, and preventing that takes a limit per
decoder, which is equal decks again under another name. A pool per deck
keeps the guarantee: each deck can always decode, whatever the others do.

**When no picture is free.** Today MPEG-1 simply doesn't decode
(`plm_video_poll`: "no free output buffers"): `video_poll` reports nothing
to do, and `video_take_frame` returns `VIDEO_NEED_DATA`, which otherwise
means the reader has no bytes yet. Two reasons share one name. With the
decks owning their memory, pictures are lent out more often, so it gets a
status of its own ("need a free picture").

**Opening while another Vine plays.** No longer a blocker. When this was
written, opening a Vine blocked about 16.6 ms (branch `rewind`, NOTES
2026-10-18 late night); since "Async opens", `vine_open` takes 0.39 ms and
the finds run as transfers, and the header comes from the cache (above).
Not measured: what opening the codecs costs in `vine_work`, the header
and, today, the 514.5 KB picture block; with the deck the block is
already there.

**The renderer's color buffers stay the renderer's** (Nelson, 2026-10-20
night: "the renderer owns that. Maybe we'll see."). They aren't per deck:
they're per frame drawn in one draw, so at most two, the two visible Vines
during a flip (~25 KB each at 224x224; open question 4 under "The Vine:
the story"). Not deck memory.

**The fork's API** (talked through with Nelson, 2026-10-20 night: "I like
the shape of this"; the name his: "video picture pool"):

    // The pictures videos decode into: made once, lent to one video after
    // another. Each picture counts its references, and a frame names its
    // pool rather than its video, so a frame stays valid after its video
    // closes, until its last reference drops.
    typedef struct video_picture_pool_s video_picture_pool_t;

    // A pool for videos up to width x height that decode up to
    // buffered_pics ahead, laid out the way codec needs them.
    video_picture_pool_t *video_picture_pool_alloc(video_codec_t *codec,
        int width, int height, int buffered_pics);
    void video_picture_pool_free(video_picture_pool_t *pool);  // asserts none is referenced

    video_parms_t:  video_picture_pool_t *picture_pool;  // optional: decode into it; the header must fit (asserts)
    video_frame_t:  video_picture_pool_t *pool;          // was: video_t *video
                    int picture_id;
    VIDEO_NEED_PICTURE                                    // beside VIDEO_NEED_DATA: no free picture

- **The references move into the pool.** `video_frame_ref` and
  `video_frame_unref` become a count in the generic video layer, and the
  codec's two callbacks for them go. A frame given back after its decoder
  closed lands on the pool, still there.
- **The codec decides only the layout** (MPEG-1: three planes a picture,
  rounded to macroblocks, 16-aligned, uncached). A pool made for one codec
  asserts if another opens on it.
- **One decode path.** A video given no pool makes its own when it reads
  the header and frees it at close, so `video_open` is unchanged, and close
  still asserts every frame came back, since there the pool goes with the
  video. A lent pool is the only difference: upstream-shaped.
- **The caller says buffered_pics, not a count of pictures**: the codec adds
  its own three (7 = 3 + 4 today), so MPEG-1's insides stay out of ours.
  With a pool given, the video takes buffered_pics from it, so one place
  says it.
- **The bitstream buffer stays out of it**: plain memory the decoder uses
  while it's open, with no references and no life after close. When it
  joins the deck, it's a plain pointer in the parameters, like a stream's
  slots (Nelson: more can always go into the deck later).
- **Two things read a frame's video today:** our renderer's colorspace
  check, and the fork's `fmv.c`, which takes it to mean "I hold a frame".
  `fmv.c` keeps a flag of its own. The colorspace check moves to where the
  clip's header is known: a Vine asserts, when its codecs open, that its
  clip is what every Vine's video is (`media.h`: 224x224, BT.601 TV), once a
  clip rather than once a frame. The renderer keeps its size check (the
  frame's own planes say it).

**The steps**, each proven:

1. The fork alone, behavior unchanged: the decoder decodes into a pool of
   its own and frames name it; the colorspace check moves to the Vine. The
   frame hash identical, verify passes.
2. The deck lends its pool (`vine_deck_alloc`, for `media.h`'s size and
   `VINE_BUFFERED_FRAMES`); `open_codecs` passes it.
3. The new check: close a Vine while the RDP holds one of its frames, open
   another at once, and the heap comes back the same.

**Built** (branch `decks`; the fork's `picture-pool`; NOTES 10-20 late
night): step 1 (37dad41, d831cb0), step 2 (72f064d), step 3 (the reopen
test, f290fdc), and `VIDEO_NEED_PICTURE` with them (Nelson: now; the fork's
b0c5fee), checked by two decoders' (c). The reopen test found the one hole:
the mixer's channel buffer, made during the first clip and kept, leaves 36
KB under it when that clip closes; the next clip's allocations fill it,
and every later close leaves the heap the same.

**Later:** the small allocations (above) and the bitstream buffer, into the
deck.

## The crash cut: the story (2026-10-20 night, for review)

Talked through with Nelson. Step 1 of "Flipping: the story", again: that
story was written before a Vine managed itself ("A Vine's life"), before
opens were async ("Async opens") and before the decks owned their memory
("Decks own the memory"), and where they differ, this one stands. Most of
what made a flip hard has gone with those; what's left is mostly where
things live.

**What it is.** A press, and the next Vine is there in place of the last:
its picture and its sound together, from its start. At the end of it,
Alex can use it.

**Decided** (Nelson, "(1) is correct to me ... (3) is also correct ... (5)
seems fine to me too"):

1. **The player holds the feed; the caller says when.** `player_play` is
   given the feed, a plain list of clips in order, and where to start, and
   holds three decks for positions i - 1, i and i + 1 in it. The caller's
   answer gains two words, `PLAYER_FLIP_NEXT` and `PLAYER_FLIP_PREVIOUS`,
   and the event says where in the feed the playing Vine is, so the ends
   are the caller's to decide (the player asserts there's a Vine to flip
   to). Handed one Vine at a time, the player couldn't fill its far deck:
   after a flip that deck takes the clip two along, so the player needs
   the list anyway. A list is data: the player gains no state machine, and
   the caller keeps the policy. For now the feed is the clips on the card;
   later, all 267, from a list on the card. (Nelson: the product might
   shuffle it, with some entropy; whoever makes the list shuffles it. The
   console has no clock to seed from: the time of the first press, say.)
2. **The player asks once a turn.** Before, it asked only before each new
   frame of the playing Vine, so nothing was asked while nothing played
   (the old story's open question 2). Now the world part of every turn
   asks, saying whether a new frame of the playing Vine is going up
   (`PLAYER_NEW_FRAME`, with its index and `PLAYER_PASS_BEGAN` as before);
   a caller that only cares about frames ignores the rest. libdragon reads
   the controllers once a vblank, under interrupt, and `joypad_poll`
   reports a press once, at the first poll after it, however often it's
   called (each poll makes the last state the previous one; a press is the
   difference). So a caller that polls whenever it's asked sees each press
   once, and a turn is short, so no tap slips between two polls. (First
   built as "at least once a vblank", with a vblank count: Nelson, "if we
   can avoid counting vblanks we should". The count was there only because
   I'd thought polling every turn would see a press many times; it
   doesn't. When the experiment draws every vblank, its beat comes from the
   framebuffers: with two, one is free once a vblank.)
3. **A flip is the thermostat and one reopen.** The active mark moves to
   the neighbor (`vine_set_active`): the Vine that was playing stops and
   goes back to its start by itself, and the neighbor, normally ready,
   starts on its own. The far deck closes its clip and opens the one two
   along at once ("Decks own the memory": the reopen test), and its open
   is 0.39 ms ("Async opens"). Nothing in the loop changes shape.
4. **While the new Vine isn't up, the last picture stays.** The renderer
   simply isn't asked to draw: the framebuffer on screen stays up, and
   it's pixels, not a frame, so nothing is held even when its deck takes
   another clip. No placeholder in the crash cut. (Nelson: if that turns
   out weird, bite the bullet and let the renderer draw more Vines; it
   will anyway for the experiment, with its color buffers.)
5. **The outgoing audio plays out.** The audio queue holds about 150 ms of
   the outgoing Vine when the press comes. The incoming Vine's frame 0
   goes up only once its audio is heard, so the old picture and the old
   sound end together, and the new ones start together. A flip takes about
   as long as the audio's own latency, and stays in sync. Shorter (a
   shorter queue, or cutting it) is a measured question of its own, later.

**A press, now** (estimates, to measure): seen within a turn, after the
controller's next read (at most a vblank: 16.7 ms, 20 on PAL); the incoming Vine starts that turn; its first sample heard
about 150 ms later; frame 0 at the vblank after. About 150 to 190 ms.

**Spare time, three Vines.** One I/O step, then the active Vine's step,
then each neighbor's: ahead first, then behind (the old story wanted the
direction of travel first; fixed order first, measured). A Vine's step is
bounded (a slice), so the playing Vine's lead is what to watch.

**The card, three Vines.** Today a read ranks by when its stream runs out
(`runs_out_at`); a neighbor just opened has least cached and would go
first, ahead of the playing Vine. Settled before (item 7 under "Still
open"): a stream knows only whether its Vine is playing; playing streams
first, least runway first; a stream that isn't playing keeps its
beginning ready, at a lower priority. So a stream is told whether its
Vine plays (by its Vine, at start and stop), and a not-playing stream's
reads rank after every playing stream's: one bit in the key, under the
class bit.

**Memory.** Three decks, made once when the player starts: about 650 KB
each (514.5 KB of pictures, 136 KB of streams), and about 35 KB more each
for what a clip allocates at open; by arithmetic, about 515 KB free.
Measured in step 2.

**The logs.** The frame log, the A/V log and the frame hash follow one
clip today. A flip is to them what a restart is (`frame_log_restart`,
`av_log_restart`), with a new clip (`av_log_clip` when its audio starts):
settled in step 3.

**The steps**, each proven:

1. *Asked once a turn*, behavior unchanged: the event's
   `PLAYER_NEW_FRAME`; today's callers act only on it. The frame hash the
   same, verify passing.
2. *The feed and three decks*, no flips yet: `player_play` takes the feed;
   the neighbors warm and pre-roll in spare time while the middle plays;
   a stream told whether its Vine plays. This changes what the playing
   Vine shares, so its facts may move: the point is to see that it stays
   smooth with neighbors loading. Memory measured.
3. *The flips*: the two answers, the decks' roles moving, the far deck's
   reopen; the logs; the product's main reads the controller.
4. *The flip test* (a ROM): scripted flips both ways, a burst of presses
   (hammering), the ends of the feed; per flip, press to sound and press
   to picture, measured; the heap the same across flips; each Vine's first
   pass held as alone.

**Input and the feed** (Nelson, 2026-10-20 night):

1. *The d-pad*, for now (ares's keyboard): down is next, like scrolling
   down a feed, and up is previous. The stick later ("it would be very
   cool if the stick worked").
2. *One press, one flip.* A held button repeating, at a capped rate,
   later.
3. *The feed, for now:* the clips on the card in name order (their names
   start with their dates), starting at the first.
4. *It wraps around* (Nelson, 2026-10-20, late: "I'd like it to wrap"): in
   a feed of three or more, after the last Vine comes the first, and
   before the first, the last; the decks hold them like any neighbors. A
   feed has three Vines or more (it asserts).
5. *The decks are a conveyor* (Nelson: "much simpler"): three named
   pointers, `behind`, `playing` and `ahead`, into the three decks, holding
   the Vines at current - 1, current and current + 1. A flip turns the
   conveyor by one, and the deck that comes round to the far side closes
   its clip and opens the Vine now one beyond. (Built first as a position
   in each deck, a lookup by position and a search for a spare deck.)

## The front door: the story (2026-10-21 evening, for review)

(The 3D scenes behind the title, and what draws them, are TITLE.md's.)

Talked through with Nelson; nothing built yet. What Alex sees before the
Vines, and how he gets to them.

**What it is**, in one sentence (Nelson: "I think that's it"): *it looks
like a lost N64 game; he presses start, and it's his Vines.* The
misdirection is the experience: nobody expects video from an N64.

**Decided:**

1. **The name is Home Invader**, the gift's title, not only the
   hardware's. Alex knows it: years ago he and Nelson registered a YouTube
   channel by that name and put up one weird video they cut together one
   afternoon. At the reveal it gains a second meaning: home videos,
   invading.
2. **It looks like a game, a believable one from its era** (Nelson: "It
   should look like a game, and I want to take the time to make it look
   semi-professional"), with nice labels made for the cartridge. N64-era,
   not 8- or 16-bit: low-poly shapes, soft textures, fog, a chrome logo.
3. **The alien is the decoy**: a mascot Alex will take for the game's.
   Our own invention, not the arcade invaders' (Nelson: "I wouldn't want
   it to look too similar anyways").
4. **His Vines stay out of sight until the reveal**: not on the title
   screen, not behind it.
5. **The reveal comes quickly.** No long setup (a fake loading screen, a
   fake menu): the longer the game setup runs, the more the reveal has to
   live up to it, and he'll boot it many more times than once. ~~Built
   first as a hard cut: START, the title music stops, and his first Vine
   is on screen, his voice. Then watched in ares.~~ Changed 2026-10-23:
   no hard audio cuts between screens; a fade, with a sound carried
   across (below, "The shape").

**Open:**

- A short beat with the alien between START and the Vines, two or three
  seconds (the lander beams down; the TV in the room flickers on), if
  watching the plain fade says it needs one.
- ~~The title music, and how it ends (stops at the cut, or fades).~~
  Fades (below).
- How lively the title screen is: a still scene with a blinking PRESS
  START, or more. It changes what he sees before START, not the reveal,
  so it can wait.
- The opening mark before the title. "Home Invaders presents Home
  Invader" is out (Nelson: too repetitive, confusing). Nelson liked the
  sketch's "© 2026 nelgau", though the sketch "kind of feels like it
  belongs to the wrong era".
- START seeds the shuffle (the press's time; no EEPROM counter).
- The label and the title screen as one identity: the label a still, the
  title screen that still with motion. Box-art busyness suits a label;
  at 320×240 most of it is lost.
- The 404 page Nelson once made for one of Alex's sites, hidden somewhere
  on the cart: another time.

Sketches (three creatures, two wordmarks, a 320×240 title screen) are on
a Claude design canvas, "Home Invader sketches": first looks, nothing
chosen.

### The shape (2026-10-23, talked through; for review)

Nelson: "there probably should not be any hard audio cuts between these
screens ... they can't be fully isolated. Something needs to carry over."
And: "that kind of simple experience that's common to a lot of games."

**The screens, in order:**

1. *The logo*, at power-on only: a small mark in the middle of a black
   screen, with a sound; a couple of seconds.
2. *The title*: a still image, PRESS START blinking, music looping under
   it.
3. *START*: a sound; the music and the picture fade out together, about
   a second.
4. *The Vines*: the feed, as now (VINES, "The crash cut"). B leaves
   them (Nelson, after trying the skeleton: some button other than START;
   B is the N64's usual back): the Vine's sound and picture fade out, and
   the title fades back in with its music.

The easter egg (the 404 page) is reached from the title too: L and R held
together ("The easter egg", below; built 10-24).

**Who owns the order: `main`.** (Nelson: "It feels like something else
should be responsible for calling both, in sequence.") Not the title
calling the player: then the title would own the whole cartridge, and
with the easter egg it would be choosing between two things. Each screen
is a function that runs until it's done and returns, as `player_play`
already does; the title returns what was chosen, and `main` decides what
follows:

```c
int main(void)
{
    boot();
    boot_display();
    logo_play();
    for (;;) {
        title_choice_t choice = title_play();
        switch (choice) {
        case TITLE_START:
            player_play(hi_media_feed, hi_media_feed_count, 0, flip_or_leave, NULL);
            break;
        }
    }
}
```

The easter egg is one more case (`TITLE_EGG`: `egg_play`), built 10-24.

**Between screens, one rule: a screen returns on black, and the only
thing that carries over is a sound's tail.** Each screen fades itself in
when it starts and out before it returns. A sound it played (the START
chime) keeps ringing on a mixer channel of its own, not the speaker's
(`SPEAKER_MIXER_CH`), while the next screen starts: every screen's loop
keeps the mixer fed (the player's `speaker_mix` mixes every channel), so a
tail plays out under whichever screen is running. No screen knows what
comes before or after it; the carry-over Nelson asked for is the sound
that outlives the screen that played it.

**Into the Vines.** The title frees what it holds (its image, its music)
before it returns, so the decks open into the memory they have now
(about 487 KB free). The first Vine is ready about 105 ms after its open
(measured, 2026-10-21): a short beat of black, with the chime's tail
across it.

**Leaving the Vines.** The callback answers `PLAYER_STOP` at a B
press; the player fades out before it returns (step 2). Open: whether the
feed starts again from its first Vine or where Alex left it (the shuffle
START seeds may decide it).

**Placeholders, for now.** The logo and the title as plain text in
libdragon's built-in font (`rdpq_text`); the sounds generated by a script
in the repo (a blip, a chime, a soft looping chord): obviously temporary,
and nobody else's.

**The steps**, each shown and tried before the next:

1. *The skeleton*: `main`'s sequence, a text logo and a text title, no
   fades, no sound. START goes into the Vines and B comes back out.
2. *The fades*: in and out on each screen, the player's fade out on
   leaving included.
3. *The sounds*: the blip, the chime and the music loop, the chime's tail
   carried over.
4. *The test ROM*, scripted like the flip test: logo, title, START, Vines,
   START, title, START, Vines. The screens come in order; the first
   Vine's frame 0 follows the fade; the heap is the same every time the
   title comes back (rule 5: enter, leave, enter).

The audio queue (the flip's latency) is a step of its own, after.

Step 1 built 2026-10-23 (`front-door`). Nelson, trying it: "It works so
well!", and B leaves the Vines rather than START.

### Step 2: the fades (2026-10-23, talked through; Nelson: "Yes, this is good")

**How long:**
- *The logo:* fades in over 0.5 s, holds 1 s, fades out over 0.5 s (two
  seconds, as before).
- *The title:* fades in over 0.5 s; at START it fades out over 1 s, then
  returns.
- *Into the Vines:* the picture fades in over 0.3 s from frame 0. The
  sound starts at full: a Vine is six seconds long and its first words
  matter; starting from silence after black isn't a cut (and the chime's
  tail will bridge it, step 3).
- *B:* the picture and the sound fade out together over 0.5 s, then the
  title.
- *Flips:* no fades. A flip stays the crash cut.

**One shared piece, `core/fade`.** A fade is a start and a length, and
gives the picture's alpha, from 0 (black) to 1 (all of it) (Nelson named
it alpha). Covering is black drawn over the finished frame to give it that
alpha: the RDP's blender, a flat black rectangle over the framebuffer. Everything fades the same
way: the logo and the title draw their text and cover; the renderer
covers a Vine's frame after its blit (`renderer_draw` is given its
alpha). At alpha 1, nothing is drawn over: a frame that isn't fading is
drawn exactly as before.

**How the player fades.**
- *Out:* a new answer, `PLAYER_LEAVE`: fade out, then stop. The player
  keeps playing while the picture darkens and the sound ramps down (the
  fork's `mixer_ch_set_vol_ramp`: one call, the mixer runs the ramp), and
  doesn't ask meanwhile: nothing the caller could answer changes a
  leaving. It returns when the fade is done. `PLAYER_STOP` stays
  immediate (the tests).
- *In:* `player_play` is told how long the first Vine's picture fades in
  for, from its frame 0. The Vines screen says 300 ms; the tests say 0,
  so their frames are drawn exactly as before and their baselines hold.
- The two are kept apart, so a leaving that comes before the fade-in has
  finished darkens from wherever the picture had got to: its alpha is the
  fade-in's times the fade-out's.
- The speaker plays every Vine from full volume (a ramp left at 0 by a
  leaving doesn't carry into the next time in).

**On black.** The logo and the title draw one last black frame before
they return. The player's last frame is the fade's last drawn frame, at
most a frame's time from black (a Vine's frames are drawn at its own
rate); the title then fades in from black.

Step 2 built 2026-10-23. Nelson, trying it: "This works"; and "shown"
became alpha. Then, with the sounds in (step 3): the title's fade out and
the Vines' fades felt slightly long, "a kind of 'heavy' quality": the
title's fade out is now 0.6 s (its music with it), the Vines' fade in
0.2 s, and B's fade out 0.3 s.

### Step 3: the sounds (2026-10-23, talked through; Nelson: "It sounds great")

**Placeholders, ours.** A script (`scripts/placeholder-sounds.py`) makes
three WAVs, committed with it in `assets/sounds/`: a *blip* (a short
pip, for the logo), a *chime* (two bell-like notes with a tail of about
1.5 s, for START) and a *title loop* (a soft four-second chord, seamless
when it loops). The build converts them to `.wav64` in the ROM's own
filesystem: they're the cart's, not on the SD card.

**Channels.** The Vines keep mixer channel 0 (`SPEAKER_MIXER_CH`). The
effects play on 1 and the title's music on 2, both owned by
`screens/sound.c`.

**When:**
- the blip as the logo starts fading in;
- the music fades in with the title's picture and fades out with it over
  the START second (the mixer's volume ramp, over the fade's own length);
- the chime at START: its tail rings across the black and into the first
  Vine, the carry-over;
- B: no sound for now, only the fade.

**Memory, and the PI.** The effects are loaded once into memory, whole
and decoded (`WAV64_STREAMING_NONE`), at 16 kHz to keep them small (about
50 KB of the 487 KB free): the chime plays on while the Vines read the
card, and the card's reads are the PI's, so nothing else should read from
the ROM then. The music streams from the ROM, only while the title is up,
when nothing else is reading; it's opened when the title comes up and
closed when it returns, so the Vines get its memory back.

**Open (Nelson, 2026-10-23):** `player_play` is taking a lot of
arguments, and its loop is getting complicated and bound up with
rendering; "it would be so nice if this logic (and additional rendering
stuff) could live outside of it. I don't want to over complicate things
though. Let's talk about it later." Likewise the screens' fade loops,
each spelled out by hand: a helper would earn its place once a fade
carries the sound too (this step). Talked through the same evening: the
next section.

Step 4 built 2026-10-23: the front door test (`tests/front_door.c`),
the screens asking `screens/input.h` what was pressed. Merged to main
(d325b27) with steps 1 to 3.

## The easter egg (built 2026-10-24)

The 404 page Nelson made for Alex's site in 2018, on the cart: four
copies of one GIF over a dark gradient, a song playing; once the song
passes 4 s, three of the copies ease out from the middle and orbit it.
Hold L and R on the title to reach it; B leaves, back to the title, the
picture and the song fading out together. `src/screens/egg.c`.

**It lives on the card, in `card:/egg/`**, made from `media/full/egg/`
(egg.gif and egg.mp3) by `scripts/egg-media.py`: the GIF's 50 frames at a
third of their size, and the song, looping. Only the dev and full cards
have it, and neither is in git: the song mustn't be (Nelson: "Committing
an entire mp3 of a song is too far for me"). The title asks the card
whether the egg is there; on the test card it isn't, and L+R does
nothing.

**The page, and what changed** (Nelson's picks, 10-24, after trying
them): the page's math for the orbit, its sizes a third; the gradient a
little darker (#262626 for #333333); the circle stretched into a wide
oval, read as a ring tilted away, so the copies are drawn farthest first
and sized by how near they are (10% either way); the middle copy, which
stood still on the page, bumping on each beat of the song and swaying a
little, once a bar. All of it comes in with the orbit, so the first 4 s are the page's.
The copies sit on whole pixels, their pixels sharp (smooth motion was
tried: too smooth, the GIF's detail lost). The loop is the GIF's first 49
frames: its 50th repeats the 49th, which showed as a stall.

**The beat is the song's own clock:** the mixer's position, less the audio
not yet heard, plus the wait until the frame is up (as a Vine's frames
are timed), against the song's tempo measured from egg.mp3 (125.76 bpm,
its first beat at 0.1 s). So it can't drift from the song; the band's own
push and pull around the grid measured within about 30 ms (NOTES,
2026-10-24). If the bump is ever seen slipping, the next step is a beat
map on the card.

## The screen directs, the player plays: the story (2026-10-23 evening, for review)

Talked through with Nelson, reading `player.c` after the front door was
merged. He: "this is where a lot of my focus concentrates ... a place
that accumulates stuff that maybe belongs elsewhere." The player works,
and nothing has to change. But to get the front door working the loop
gained things that aren't about playing Vines (two fades, a leaving
state, `fade_in_ms`), and more is coming that would land there too: a
hint drawn over the Vines ("the d-pad flips"), the title's real art, an
alien beat. Nelson: "I'm trying to simplify the core here so that as we
start to extend it ... we don't have to really change the core ... things
that are concerns of the client, like overlays, get pushed into the
client ... we can keep reducing it to its essence. Because I never want
to lose track of how it works ... this loop."

**The principle.** The screen directs the show; the player plays Vines.
The player offers dials, and the screen turns them; the player decides
nothing about the show. (Nelson's word for where this leads is a
director; "I don't think we're there yet.") The test of a line in the
right place: what we add next stays in one place. A hint over the Vines
shouldn't touch the loop; a fade shouldn't add state to the player.

**Two dials, and why they differ.** Sound is continuous and the picture
is discrete, so they get different handles:

- *The picture: a callback.* The player is given an overlay function, and
  the renderer calls it after each blit, before the frame is shown, where
  `fade_cover` is called today. The screen draws what it likes on top:
  its fade's black at its own alpha, a hint, nothing.
- *The sound: an instruction.* `player_fade_sound_out(ms)`, called from
  inside the screen's callback. A volume set turn by turn would step, and
  be heard as zipper noise (Nelson: "I don't think that a piecewise one
  that's applied frame by frame is going to sound good"); the mixer's own
  ramp walks it sample by sample (`mixer_ch_set_vol_ramp`), so the screen
  says it once and the mixer carries it out. Only the Vine's own sound
  fades: a sound the screen plays at B, or the title's chime, doesn't.
  (Fading the mixer's master volume was considered and dropped: it
  "seems like going too far", reaching every channel.)

**Leaving, then, is the screen's.** At B the Vines screen starts its own
picture fade, calls `player_fade_sound_out(300)`, keeps answering
`PLAYER_KEEP_PLAYING`, and answers `PLAYER_STOP` once its fade is done.
Its fade in starts at the first `PLAYER_NEW_FRAME` the player reports
(already reported just before that frame is drawn): nothing new needed.
The player loses `PLAYER_LEAVE`, its leaving state, its two fades and
`fade_in_ms`; it gains one function and one callback.

**Decided (Nelson: "All of this sounds great"):**

1. *Redrawing every vblank: not in this change.* The overlay works
   either way: drawn when a new frame goes up, it updates at the clip's
   rate (30 or 25 fps), smooth enough for a fade. Whether the renderer
   should own the screen (keep the frame on screen and redraw it every
   vblank, so `due` only means "a new frame goes up" and flips and
   restarts stop setting it false; Nelson: "I don't want to depend on not
   drawing a frame for every vblank") is for later, once measured: a 30
   fps Vine blitted twice as often, the blit using the RSP the decoder
   needs. The renderer would hold its own reference to the frame on screen
   across a flip (the reopen test showed a held picture stays intact as
   its deck moves on).
2. *B during the pre-roll.* `player_fade_sound_out` before the first
   Vine's sound has started would ramp a channel not yet playing, and the
   sound would then start at full while the picture fades. So the speaker
   remembers it was faded: a sound started afterwards starts silent. Each
   `player_play` starts unfaded.
3. *The fade in's start:* the first `PLAYER_NEW_FRAME`, as above.
4. *The arguments as a struct:* `player_play(&parms)`, with the feed (its
   clips and count), where to start (the tests use it), the callback
   that says what's next, the overlay, and their context. The tests give
   no overlay.

**The order of the steps:**

1. *`playing` becomes `current`*, its own step, proven unchanged (the
   frame hash): the deck in the playing slot isn't always a Vine in the
   `VINE_PLAYING` state (after a flip it's ready, and starts in its own
   step), and the two names tripped us both up reading `update_speaker`.
   With it, the logging comes out of `update_speaker` (it marks the
   moment the audio starts for the frame log, the A/V log and the memory:
   one helper of the logs' own), and the memory label says what it is
   ("clip playing", not "clip open": taken when the audio starts).
2. *The parms struct*, unchanged otherwise.
3. *The dials:* the overlay callback and `player_fade_sound_out`; the
   Vines screen takes over its fades and its leaving; the player's fades,
   leaving and `PLAYER_LEAVE` go. The front door test shows the leaving
   still takes B's 0.3 s.

Built 2026-10-23 (`screen-directs`), in the three steps. The front door
test passes unchanged: the Vines still return 302 ms after B. The player
lost `PLAYER_LEAVE`, its leaving state, its two fades and `fade_in_ms`;
`renderer_draw` takes an overlay instead of an alpha; the speaker
remembers a fade (`speaker_full_volume` at each `player_play`). Then two
more of Nelson's, reading the loop: `renderer_try_draw` (the renderer
gets its own framebuffer, or draws nothing and says so), and the
question asked at the end of the turn, so its answer never makes the
turn's frame stale (NOTES, 2026-10-23, "The question at the bottom": a
turn ending in a restart, a flip or a stop now draws its frame first).

**Decided:** where `update_speaker` belongs. It's the player's (a Vine
starts by itself, in its own step, at a moment the player doesn't choose,
so the speaker follows the Vine's state every turn; a Vine never knows a
mixer channel, the speaker never knows a Vine). Nelson: being its own
function "suggests that it will be reused. And that's not true." Once the
loop was smaller, it moved into the loop as the sound's section, set
apart from the picture's by a blank line, the two outputs alike: the
picture drawn if a frame is due, the speaker made to follow the Vine.

## The audio queue (2026-10-23 evening, talked through)

The audio queue is how far ahead of what's heard the mixer writes. It's
the wait for a Vine's first sound, and so for its first frame (the
picture waits for the sound), and most of a flip's: about 150 ms from the
press to the new Vine's frame 0. Nelson: shorter, if the loop allows it.

**What we had.** `boot.c` passed `audio_init` a 4, named as a count of
buffers. In this libdragon the argument is a latency on an old scale (ms
× 25 / 1000), and 4 is 160 ms, the default: 10 buffers of 512 samples.
What a request becomes is lumpy: libdragon rounds it up to whole 20 ms
buffers, then the mixer slices that into its own 512-sample ones (16 ms
at 31,995 Hz, the rate on NTSC and PAL consoles alike). The queues to be
had are 48, 80, 96, 112, 128 and 160 ms; asking for 64 gets 80, and
asking for 40 or less silently gets 160.

**The floor.** The queue must outlast the loop's longest stretch without
mixing, or the speaker runs dry: a click. Measured in ares (a probe,
NOTES, 2026-10-23, "The audio queue"): the queue never fell below 8 of
its 10 buffers, and the loop's longest between two looks at the speaker
was 22.9 ms (the hard clip, PAL). A Vine's open doesn't hold the loop
up: its file is found and read a piece at a time, in spare time.

**Decided.** 80 ms: half the queue. The most it ever drained between
two mixes was 2 buffers (32 ms), so 80 is 2.5 times that. A flip and a
Vine's start should each get about 80 ms quicker. `boot.c` asks for it in milliseconds (`AUDIO_INIT_LATENCY_MS`) and checks
at boot that it got exactly that, so the rounding can't change it
unseen. The A/V log keeps the probe's measure for good: the queue's
lowest point, and the longest between two mixes.

**Open, for the console (after Nov 18):** ares's timing is approximate,
so the real floor is measured there, with the cart's own playback ROM.
If it has room, 48 ms is the next step down; anything between steps
(64, say) needs a change to libdragon's audio, worth it only then.

## What we do to Alex's Vines: the story (2026-10-23 night, for review)

Nelson heard a click where 2017-01-16.53EOTgtWJj0 loops. Measured
(NOTES, 2026-10-23, "The loop's click"): the clip is quiet and smooth,
its sound stops mid-sound, and every clip starts with the AAC encoder's
45 ms of zeros, so each loop drops straight from the sound into silence
and comes back out of it. Rendered both ways, five loops each, he
listened: with a 5 ms fade where the sound stops and where it starts
again, it "sounds so much better". The pause stays: it's the clip's own
timing against its picture.

Where the fade is made was the real question. The first idea was a flag
on our fork's `videoconv64`, beside `--audio-match-video`. Nelson: "it
will be very unclear what does what. It's easy to lose sight of where
this transformation occurs or that it does at all." And the seam's flag
already is just that: a change to Alex's sound, hidden in a general
tool.

**The principle.** Every decision about Alex's Vines is ours, made in our
repo, in steps with names. libdragon's tools convert to the console's
formats and decide nothing: `audioconv64` turns a WAV into a `.wav64`
(VADPCM, the format the mixer plays). The picture's encoding stays in
`videoconv64` for now (below, "Later").

**What we do to them,** from Alex's `.mp4` to the card, in order. This
list is kept current: a step that isn't on it doesn't happen.

| | Step | Where |
|---|---|---|
| picture | scaled to 224 wide, MPEG-1 (quality 70, quick), a seek point every 5 s, a slice per macroblock row | `videoconv64 --no-audio`, settings in `scripts/encode-media.sh` |
| sound | decoded, resampled to 48 kHz, stereo (the sources: AAC, 44.1 kHz stereo) | ffmpeg, in `scripts/vine-sound.py` |
| | the seam: cut or padded with silence to the picture's exact length (VINES, "The seam") | `scripts/vine-sound.py` |
| | the level: one gain per clip toward −21 LUFS, at most +12 dB, peaks under −1 dBFS (below, "The level") | `scripts/vine-sound.py` |
| | the fades: 5 ms in where the sound begins, 5 ms out where it ends | `scripts/vine-sound.py` |
| | converted to `.wav64`: resampled to 32 kHz, mixed to mono, VADPCM, a seek point at each of the picture's I-frames | `audioconv64`, called by `scripts/vine-sound.py` |
| | kept as it is: the encoder's zeros before the sound | (a sync decision of its own, below) |

**The sound's step**, `scripts/vine-sound.py`, one clip at a time, each
stage a function named for what it does, and a line printed for every
clip: its length, where its sound begins and ends, how its end meets
its start.

- *Where the sound begins:* the first sample that isn't silence,
  measured in each clip. 45 ms on all 11 here, but we have 267 Vines,
  and only these 11 have been looked at; the step measures, it doesn't
  assume.
- *Perfect loops:* a fade would spoil a clip whose end runs straight
  into its start. All 266 of Alex's Vines were measured, and the nine
  whose ends meet their starts most smoothly rendered as loops for
  Nelson: "none of these sound like intentional loops". So every clip is
  faded, and the step keeps no list of exceptions (NOTES, 2026-10-23,
  "All 266, measured and heard").
- *The fades' length:* 5 ms. Nelson heard 0, 1, 2, 5 and 10 ms on three
  clips (quiet and smooth; stopping loud; ending loud and starting
  quiet): "It has to be either 5ms or 10ms ... Both are good. Shorter
  isn't better". 5, the shorter of the two: a fade also takes a little
  of the sound itself.

**Built in two commits,** so the first proves the move:

1. *The move.* `videoconv64 --no-audio` for the picture, and the sound
   made by our step with no fades: every `.wav64` the same bytes as
   now. That means doing exactly what `videoconv64` does today (its
   ffmpeg command, the loop, the seek table it hands `audioconv64`).
   If a byte differs, why, before going on. *Built 2026-10-23: every
   output the same bytes, the first time* (NOTES, "The sound's own
   step").
2. *The fades.* Only the `.wav64` files change: the lengths the same (the
   pipeline's check), the pictures the same (the frame hash), and the
   A/V facts with them; then Nelson listens in ares. *Built 2026-10-23:
   verify full green but for the stream test, which reads the card
   image's own bytes (re-recorded); Nelson: "can't hear the seam at
   all".*

The fork's `--audio-match-video` is then unused; it can stay, or go
from the fork later.

**Later, now possible** (Nelson):

- *Levels:* "some kind of audio level normalization in the future. Not
  sure about that". Heard, and decided: "The leveled one is much better"
  (below, "The level").
- *The picture, ours too:* the encoder's settings chosen by us, perhaps
  ffmpeg called directly, using the slack the player has (the hard
  clip decodes in about 18 ms of a 33 ms frame; the card has about 25
  times the bandwidth one Vine needs): better pictures at the same
  smoothness. `videoconv64` would keep only what is format (the seek
  table), if that.
- *The encoder's zeros:* trimming them moves every clip's sound 48 ms
  earlier against its picture (NOTES, 2026-10-20, "the leading
  silence"): best judged on a Vine where a sound can be seen.

### The level (2026-10-23 night, for review)

All 266 measured by ffmpeg's EBU R128 meter (`ebur128`: loudness as it's
heard, in LUFS, not just the size of the wave): median −21.3 LUFS, the
middle 80% from −41 to −12, the quietest −62, the loudest −8.9. Between
two neighbours in the feed, a jump of 30 dB or more is ordinary: the
phones' recording, not Alex's choice. Ten Vines across the range, 4 s
each with a flip's gap, quiet and loud alternating, rendered as they are
and each moved toward their median loudness (at most +12 dB, peaks no
higher than −1 dBFS). Nelson: "The leveled one is much better. I think
it's an improvement. There's so much variation in the original clips."

**The stage,** in `scripts/vine-sound.py`, after the seam, before the
fades (gain and fades don't care which comes first):

- *The measure:* the clip's integrated loudness, ffmpeg's `ebur128` on
  the sound as decoded.
- *The target:* a fixed number in the script, −21 LUFS: the 266's
  median, rounded. Each clip's sound depends only on itself; a typical
  Vine barely moves (the median gain is +0.3 dB).
- *Gain only:* one number per clip, applied to every sample. No
  compressor, no limiter: each Vine's own dynamics stay as recorded.
- *Two caps:* at most +12 dB up, so a near-silent recording doesn't
  become hiss; and no higher than −1 dBFS at its peak (the true peak,
  between samples too), so nothing clips, with room for the resampling
  and VADPCM after.
- *The line per clip:* its loudness, the gain it got, and the cap that
  held it, if one did.

**What the caps hold, across the 266:** 55 clips are more than 12 dB
under the target (quieter than −33 LUFS), so they stay quieter than the
rest, by up to 29 dB; 35 have peaks that won't let them reach it. A
question for Nelson's ear, with those clips in hand: is +12 the right
limit, or do the quiet ones want more (and does the hiss that comes up
with them matter)? Heard (three quiet ones, at +12 and at the full
lift): "I think we need the 12 dB cap. We could explore a different
value ... we'll only know it when the full experience is assembled and
I'm flipping through them. For now, 12 dB works."

**The proof,** as with the fades: only the `.wav64` files change (the
lengths the same, the pictures the same), then the full checks, and
Nelson listens to a flip walk on the cart in ares.

## Mastering: the story (2026-10-28 evening, talked through; for review)

**Why.** Alex's console is PAL, and the cart must play on NTSC too: an
encode per region, 25 fps and 30 fps, every frame 2 vblanks (above, "The
frame budget, per region"). Getting there is a choice per clip: drop,
blend, interpolate, or something a clip needs of its own (NOTES,
2026-10-24, the region study and "the clips, from the picture's side").
The factoring of 10-25 (Nelson: "I like this factoring"): those choices
are made in a step of their own, **mastering**, apart from the cart's
encode. It's "What we do to Alex's Vines" again: every decision ours, in
our repo, in a step with a name. When it's built it joins that table, as
the first step of the picture and of the sound.

What mastering is, in Nelson's words (10-28): **conforming our source
media to our target formats.** Every decision about a clip's picture and
sound is made here; what comes after only converts to the console's
formats.

**What a master is.** For each Vine, two: `pal` at 25 fps and `ntsc` at
30. Its picture and its sound.

- *Made from the originals,* by the treatment file, and nothing else, so
  every master can be made again.
- *224x224:* the size the cart shows, so alternatives are compared as
  Alex will see them (Nelson: "the proof is kind of in the pudding").
- *ProRes 422 HQ:* as good as lossless here (the MPEG-1 after it can't
  show the difference), and it opens on the Mac, where QuickTime steps
  through it a frame at a time.
- *The rate exactly 25/1 or 30/1, never 30000/1001.* MPEG-1 has exact 25
  and 30. The sync times each frame by the audio's clock (frame n at n /
  fps: "The Vine: the story"), so a clip lasts its frames over its rate
  on either console; the consoles' 49.920 and 59.826 Hz only decide which
  vblank a frame lands on. So the seam, cut or padded to frames / fps
  (above, "The seam"), is exact if the rate is.
- *The sound is mastered too* (talked through 10-28; Nelson: "why isn't
  sound part of the mastering step? It feels very likely it should be").
  It wasn't only because the sound's step (`scripts/vine-sound.py`, 10-23)
  came first, and had to fit itself to the encoded picture. What it
  decides, the seam, the level, the fades ("What we do to Alex's Vines"),
  are decisions about Alex's Vines, so they move here, and are made per
  region (the two lengths differ by up to half a frame). The master's
  sound is kept at 48 kHz, stereo; the card's 32 kHz mono VADPCM is
  conversion (`audioconv64`), as MPEG-1 is (`videoconv64`). *The move
  proves itself:* where the picture doesn't change (the steady 30s'
  `ntsc: pass`), every `.wav64` comes out the same bytes as now.
- *Only the master is kept,* with its schedule beside it (below).
  Anything in between is temporary, unless it's kept to find a problem.

**Working resolution, apart from the master's.** Where the interpolating
happens is a parameter, by default the source's (480 or 720 square), and
the picture is scaled to 224 last. More detail for the motion to be found
in, and a small mistake at 720 is a fraction of a pixel at 224. Against
it: at full size the model sees the compression's blocks and noise, which
224 averages away. Not decided: a few hard clips, both ways, side by side.

**The schedule.** One model for every treatment:

1. *Decode the source's frames with their own times:* each frame's
   timestamp, in the stream's time base, an exact fraction; seconds from
   the first frame. No frame rate is assumed: 119 of the 266 have uneven
   spacing.
2. *For each tick of the output's clock* (k / 25 or k / 30), the rule for
   that moment says which source frames make it, and how: the nearest
   frame (drop), two frames mixed by where the tick falls between them
   (blend), or two frames and the fraction between them handed to a
   method that makes the frame in between (interpolate).
3. *Write the frames, encode the master.*

Everything awkward is a case of it: an uneven rate is just real times; a
clip whose frames come in pairs keeps only its real frames, at their
times, before the ticks are counted; a segment is a different rule for a
span of time; PAL and NTSC are two clocks over the same frames.

**The schedule, written down.** Beside each master, one row per output
frame: its tick, the method, the source frames it came from, the
fraction between them. Small, and exactly what happened.

**And a review copy, always** (Nelson: "a burn-in or something like
that"). Made from the clean master and its schedule every time the master
is made: the master's own frames, not a second render, so the two can't
fall out of step, and there's no option to remember (Nelson: "I wouldn't
want to have to always remember to add that option or remove it"). A
file of its own beside the master; the card never sees it.

- *Under the picture, not on it:* the copy is a little taller than 224,
  with a strip of its own below, so nothing covers what's being looked
  at.
- *A fixed layout, only the digits change* (Nelson: not "boiling" in the
  corner): monospaced fields in fixed places, like timecode on a monitor:
  the output frame, the earlier source frame, the later one, the fraction
  between them. A real frame keeps the same shape, its other slots dashes;
  a small mark in a fixed place says made or real at a glance.

```
061  072 ▸ 073  .40     made 40% of the way from 72 to 73
062  073 ▸ ───  ───     source frame 73, as it is
```

So a bad frame says at once whether it was made or real, and where.

**The treatment file.** `treatments.yaml`, in `mastering/` beside
`timing.yaml` (at the top of the repo until 10-29, when there were two
files and both were mastering's; the originals and the masters stay
outside the repo, like the sources now). One entry per clip:

```yaml
"2016-05-01.ixWOBgjwE76":
  pal: rife-4.25
  ntsc: pass
  by: guess
```

and a clip that needs segments, the same keys with a list (the frames
here made up):

```yaml
"2014-04-26.MvOEbmHMZ6i":
  pal:
    - {frames: 0-71, method: rife-4.25}
    - {frames: 72-93, method: drop}
    - {frames: 94-, method: rife-4.25}
  ntsc: pass
  by: nelson
  note: the background strobes in the middle
```

- *Every clip has an entry; there's no default.* A default that changed
  would quietly change every clip leaning on it. The first entries are the
  measures' guesses, `by: guess`; a clip Nelson has looked at is `by:
  nelson`, so what's still unchecked is always visible.
- *Methods are named with their version.* `rife-4.25` is one model with
  one set of settings; a change is a new name, so a decision keeps meaning
  what it meant when it was made (Nelson: extended "without disturbing
  some of the stuff that our prior decisions might rely on").
- *A method's parameters go beside it,* in the same mapping.
- *Segments are source frame numbers,* from 0 in decode order (Nelson:
  "very helpful"): what the review shows, and the same for steady and
  uneven clips. A tick between two frames of different segments goes by
  the earlier frame's.
- *A trim, where a clip needs one* (11-03): `trim: 0-163` keeps source
  frames 0 to 163, `trim: 2-` from frame 2 to the end; both regions, the
  picture and the sound. An editorial fix, few and small (Nelson: the
  elevator Vine whose last frame shows it pass through the floor; "I'm
  helping him achieve the goal of the Vine"). Its numbers are the
  source's, as segments' are, so nothing else in the entry changes; the
  loop's seam and fades are made where the trimmed clip now ends. A clip
  without one is made exactly as before (same bytes, both regions, the
  comparison copy too).
- *Start per clip;* segments only where a clip needs them.
- *Clip names quoted:* YAML likes to turn things that look like dates into
  dates.

**Methods.** Two kinds, behind one interface each, so a new method is a
new adapter and nothing else changes (Nelson: "easily extended without a
major rewrite"):

- *Pair methods:* two frames and a fraction in, the frame between out.
  Drop and blend, and the neural interpolators, which all take an
  arbitrary moment between two frames.
- *Whole-clip methods:* a tool that only retimes a whole clip (ffmpeg's
  `minterpolate`, or anything in another program); the schedule takes its
  frames at its ticks.

The survey (2026-10-28, open source only, Nelson's preference):

- *Round one:* drop, blend, `minterpolate` as baselines; **RIFE 4.25**
  (Practical-RIFE, PyTorch, MIT; its author's default; the study used
  4.6); **EMA-VFI** (its arbitrary-time model, PyTorch, Apache 2.0).
- *If staccato motion still looks wrong:* **BiM-VFI** (CVPR 2025), made
  for motion that speeds up, slows down and turns. Its CUDA kernels need
  plain PyTorch versions; its license is research and education, fine
  for a gift. GIMM-VFI is the same case.
- *In reserve:* Apple's frame-rate conversion (VideoToolbox, macOS
  15.4+), Mac-only, through a small Swift tool, if it's ever the only
  thing that fixes a clip.
- *Not:* the generative models (they make up plausible detail: for Alex's
  own pictures, the failure we're trying to avoid); classic optical flow
  (overtaken).

**Where they run: portable by default, not at any cost** (Nelson: "It
might be premature to want portability"). Plain PyTorch, one setting for
the device (`mps` on the Mac, `cuda` on a rented GPU, `cpu`), costs
nothing to keep; porting kernels, MLX, Apple's API: only when a clip
needs them. If the timing says a GPU elsewhere, the device setting
becomes a place (Nelson: "a server to SSH into"): the frames sent there,
the method run, the frames brought back; a script of its own sets the
server up. Not before the timing asks for it. A method that runs on one platform says so. And
bit-for-bit across machines isn't on offer anyway (a network's numbers
differ a little between GPU and CPU), so the standard is: **every master
says exactly what made it, and every master is kept.**

**A project of its own: `mastering/`** (talked through 10-28). The
skeleton, `scripts/master.py`, outgrew a script once sound and the review
page joined it. A folder at the top of the repo with its own
`pyproject.toml` and `uv.lock`, one command with subcommands (`build`,
`review`), a module for each part (the treatment file, the schedule, the
methods, the picture, the sound, the review copy), and tests for the parts
that are only arithmetic, like the schedule. `treatments.yaml` stays at
the top: it's decisions, not code.

Written to be read (Nelson: "clear. Not verbose, not abstraction heavy,
just clear"; "I value when things are there for a reason"): as the
player's C is, so it can be reviewed with confidence. It joins the hicart
repo one day, as one of several small Python projects there (the
gateware's Amaranth is another). Where the top-level folders go
(`masters/`, `mastering/`, the rest), and the build that ties them
together, wait for that move, and a cleanup pass over everything.

**Building them: `master build`.** Make almost fits, but the decisions live
in one file, and a change to one clip's entry would remake all 266.
Instead:

- *A fingerprint per master:* a hash of its source file, its treatment
  entry, the versions of the methods it used and its settings, kept in
  its schedule. The platform and the tools' versions are written down
  beside it, not hashed (talked through 10-28; Nelson: the output "should
  be pretty consistent no matter where it's run"): another machine isn't
  another decision, and a reviewed master isn't thrown away for it. If
  platforms turn out to differ a lot, the platform joins the hash.
- `master build` makes the masters whose fingerprints changed;
  `master build <clip>` makes one; a region option.
- *In parallel,* but a GPU method one clip at a time.
- *A line per master,* as the sound's step prints: its method, its frames
  in and out, how many were made rather than shown.

**Reviewing.**

- *On the Mac: the artifacts.* Warps, ghosts, tears are in single frames,
  and stepping through them frame by frame at 224 shows them on any
  screen (Nelson's plan).
- *On a CRT: the cadence.* The Mac's 120 Hz isn't a multiple of 25, so
  it can't show 25 fps motion honestly. A CRT draws at the signal's own
  rate: a PAL N64 into a multi-standard Sony PVM shows exactly what
  Alex's TV will, with the cart itself as the review tool. In SF (Nelson:
  "finishing this and doing it properly is more important than anything
  else").
- *The review page* (talked through 10-28). A small server on the Mac
  (`review`), and the page in Safari, which plays ProRes; a phone on the
  same network can open it too, to review while walking (Nelson paces as
  he thinks). Its buttons ask the server, which writes `treatments.yaml`
  (keeping its notes and comments as they are: ruamel.yaml, not PyYAML)
  and makes the clip again.

  *Built 10-29, overnight, while Nelson slept* (`master review`,
  `mastering/mastering/serve.py` and `page.html`). What it does:

  - *The list* in the order to look: clips with a borderline cut first,
    then the flagged (flashes, cuts fast, hard to follow, stop motion,
    runs at two rates, a 24 or 20 fps grid: Nelson saw 24 to 30 is the
    weaker conversion), then the clips with cuts, then the rest; what
    he's accepted last. Each with the clip study's description of it.
  - *The clip,* big: the comparison copy, the four at once; a key (1 to
    4) shows one tile, by cropping the same video, so a flip never moves
    the frame; `o` the original, at the same moment, by its own
    timestamps. Frame steps, half speed, PAL and NTSC (`r`). Under the
    picture, the tick and the source frames it's made of, big, for the
    tile shown, and a timeline: each tick shown as it is (grey) or made
    (blue RIFE, amber blend), each cut a red line; a click seeks.
  - *Deciding:* `Accept` writes `by: nelson` for the entry, both regions
    (it means "looked at, and right", so a tile picked isn't accepted by
    itself). `Use this tile` makes that method the region's rule (asking
    first if it replaces segments) and makes the clip again; when it's
    made, the page shows it. The crossing (`nearest`, `blend`), when the
    clip has cuts. A note. *And the entry itself* (10-29, Nelson: one
    text editor fewer, and no two programs saving the same file): the
    clip's lines of `treatments.yaml`, comments and all, in a box on the
    page, to edit and save (segments, anything); it's checked (that clip's
    entry, its rules covering the source's frames, the file still loading)
    before only those lines are written, and the clip is made again.
  - *The cuts,* each with its measures: `Go` (the frame before it,
    paused: one step crosses it), `It is a cut` for a borderline one (its
    mark in `cuts.yaml` becomes "looked at"), `Not a cut` (taken out),
    and `x`, a toggle: a cut after the frame shown, or not (in a master,
    the cut between this tick's source frame and the next tick's, since 30
    to 25 never shows some source frames). Only
    that clip's lines are written again; the clip is made again.
  - *Breaks* (10-29, Nelson: across a long hole RIFE "is going to look
    weird"). A break is a cut, or a long hole: `timing.HOLE` (3) or more
    frames the phone dropped. No frame is made across a break, for every
    method, and the clip crosses its breaks as it crosses its cuts
    (`cuts: nearest`, a hold, or `blend`). Measured over all 266: 1,343
    holes of one missing frame, 212 of two, 83 of three, 46 of four, and
    about 50 longer, up to 39; so about 180 holes in some 60 clips are
    breaks, and the one-frame holes RIFE handles are still filled. One
    number for the whole set (Nelson: an override for a clip or a stretch
    when one proves it needs it), and the page shows every break: amber
    lines on the timelines beside the cuts' red, the hole's bar full
    height in the gaps strip, "a break, held" in the readout, and a list
    under the cuts. In the fingerprint and the schedule's head
    (PIPELINE 4), so every master is made again once.
  - *A method for one shot* (10-29): on a tile, `…for this shot` (`U`)
    gives that tile's method to the shot shown (its frames from the cuts),
    the rest of the rule as it was, written as segments in the file's
    style; a rule all one method again is written as just its name.
  - *The cuts pass* (10-29, Nelson: the cuts first, golden, committed,
    then the treatments against them). A `Cuts` mode beside `Treatments`:
    every clip in date order, those still to check first, each opening in
    the original; `x` toggles a cut, `enter` marks the clip's cuts right
    (`# checked` on its line in `cuts.yaml`) and goes on to the next; the
    count of clips checked at the top. No clip is made again during the
    pass (`master build` once at the end). Committed every 30 clips or so.
  - *A cut changed under a reviewed treatment* (accepted, or in segments)
    asks first, then sends the treatment back to a guess (Nelson: "to keep
    us honest"): `by: guess`, segments down to the method that covered the
    most frames, and a note saying why. The methods stay as a first guess.
  - *Making again:* one clip at a time, in the background; the page says
    what's being made, and an error if one stops. A master made before
    its entry or its cuts changed is marked, with a button to make it
    again.
  - *The phone:* `master review --lan` prints a second address. The list
    folds away above the picture. A browser that can't play ProRes (an
    iPhone, maybe) is sent H.264, or VP9, made the first time it's asked
    for and kept in `build/review/` (since 11-02, `mastering/build/review/<card>/browser/`).
  - *The key:* the address has a short key, kept in `build/review-key` (since 11-02, `mastering/build/review-key`),
    so another computer on the same Wi-Fi can't change the files; the
    page keeps it in a cookie. Without `--lan`, only the Mac can open it.

  Checked in this workspace's Chromium (which has no ProRes, so on VP9
  copies), on the test card: the views and flips, the steps, the regions,
  a tile used and made again and shown, accept, a note, a cut looked at,
  added and taken out, the crossing; each write only its lines, by `git
  diff`. Not yet in Safari, or on the phone. While a clip is being made,
  a change takes about half a second to come back (ruamel.yaml reads the
  whole file).

**The comparison copy** (talked through 10-28). Nelson can't hold a
picture in his mind's eye, so a comparison from memory (watch one, then
the other) doesn't work for him: the candidates have to be on screen at
once, in step, so the eyes compare, not the memory. One video per clip
and region, beside the review copy (`<region>-compare/`), a 2x2 grid:
the clip's entry, as the treatment file has it, segments and all; and
drop, blend and RIFE 4.25, each over the whole clip. Each tile has its
strip, and its name in it. One sound under all four, the master's.

- *In step by construction:* one video, so the tiles can't drift, and
  frame 61 is frame 61 in all four, in QuickTime and on the page.
- *Each tile made as a master would be,* so the one chosen, made again
  as the master, is the frames that were seen.
- *Big:* full screen, or one tile at a time (the page crops the same
  video to one tile and flips between them on the same frame: a
  comparison that needs no memory either).
- *Not for `pass`:* a source already at the region's rate gives the same
  frames whatever the method, so there's nothing to compare.

**EMA-VFI** (10-29, evening, while Nelson was out; he fetched the
weights from its Google Drive onto the Mac mini first). Zhang et al.,
CVPR 2023, Apache 2.0, plain PyTorch: `mastering/ema_vfi.py`, the
network from its repo at 75b6f6a8, made one file, timm's three helpers
written in, `.cuda()` replaced by the tensors' device; run as its own
`demo_Nx.py` runs it (BGR, padded to 32, both ways round and averaged for
the large model, a pair's features worked out once). Two methods,
`ema-vfi` (ours_t) and `ema-vfi-small` (ours_small_t), the
arbitrary-moment models. The weights are put in
`build/models/ema-vfi/` (since 11-02, `mastering/build/models/ema-vfi/`) by hand (no script can fetch from Google Drive),
their hashes checked.

- *Checked against the original code:* the same weights, the same two
  frames, three moments: the same frames, to the last bit, both models.
- *Measured* (a frame the clip has, made from the frames either side and
  scored against it: 78 frames from 8 steady clips, at 224, PSNR):
  RIFE 4.25 35.0 dB (median 37.3), EMA-VFI 37.2 (39.8), EMA-VFI small
  36.9 (39.7), blend 34.8 (35.4). On this workspace's CPU, 108, 1,490
  and 260 ms a frame. A number, not a look: the comparison decides.
- *Tiles of their own* (decided 11-01, Nelson): the comparison copy is
  six tiles, three across, two down: the entry, nearest, blend / RIFE,
  EMA-VFI, EMA-VFI small. The page's buttons: Original (`o`), Entry
  (`e`), then Compare (`0`) and the methods (`1`–`5`); a clip opens on
  its entry. The full rebuild is slower for it (the large model runs both
  ways round), and needs the weights in place (PIPELINE 5).
- *Found on the way:* `master build` ran the networks on the CPU unless
  a rule named RIFE, though every comparison copy has a RIFE tile: now on
  the GPU for any rule but `pass`.

**EMA-VFI: the test** (11-01, evening; NOTES has the clips and every
verdict). Nelson's first look after the six-tile build: EMA often softer,
where there's texture that should be easy. Twelve PAL clips, two of each
kind of motion, and a third variant, the large model run one way (not
averaged), in case the averaging was the softness. RIFE won 3, EMA small
1 (subtle), 7 ties, one clip for nearest or blend; the large model never
beat the small; one way was as soft. EMA's motion spreads out where it's
unsure (a repeating pattern, motion blur in the source) and reads as
blur among sharp frames; RIFE commits and keeps the texture. EMA's one
win was what's in front of what: the background kept whole at a moving
object's edge, where RIFE tears.

- *Decided* (Nelson): the large model goes (its weights, its method, the
  one-way experiment); the comparison copy is four tiles again, two by
  two (entry, nearest, blend, RIFE; keys `1`–`3`); `ema-vfi-small` stays
  a method, set in an entry by hand for a clip where RIFE tears.
  PIPELINE 6. The full rebuild loses its slowest part.

**A pass a region** (11-01, Nelson: PAL first, it's what Alex's console
plays; NTSC another night). Accepting is a region's: `by: nelson` is
every region, `by: {pal: nelson, ntsc: guess}` one of them, and only the
page writes the second. The list has PAL and NTSC buttons (and `r`): the
region chosen is the pass, the list ordered by where each clip sits in
it, its ticks that region's, the other region's count beside; each row
shows a tick by each region accepted. Accept (`a`) accepts the region
being looked at. Accepting changes no master, so nothing is made again.

**Ratings, and the order** (11-02, 1 a.m.; built overnight on the branch
`ratings`). Some of Alex's Vines feel very much *him*; Alex won't flip
through 266, so those come up more often, and every clip still comes up.

- *Ratings:* `mastering/ratings.yaml`, 1 to 5, how much a clip is like
  Alex (Nelson); a clip not rated counts as 3. Not a mastering decision,
  so not in treatments.yaml. The page's Ratings mode plays the clean
  master; keys 1–5 rate it and go on to the next not rated.
- *Weights:* also in ratings.yaml: how many times a lap a clip of each
  rating comes up. Linear to start (1, 2, 3, 4, 5); an input to the
  order, changed on the Flip page.
- *The order* (`mastering/order.py`, the spec; `order.js` the same, for
  the page; `software/src/core/order.c` the same again, the cart's, 11-03): a clock with a tick a
  flip; each clip a pin per showing, evenly round, the set turned by a
  random phase, each pin nudged by a random jitter; the pins read round
  the clock. A circle: after the last flip, the first. All 32-bit
  integers and a hand-written xorshift32, so Python, JavaScript and C
  give the same order for the same ratings, weights and seed (tests run
  the JavaScript and the C against the Python: mastering/tests/test_order.py).
- *Its rules* (Nelson): every clip comes up every lap; a 5 starts every
  order; one seed is one order, so flipping back never surprises (it
  shows what was shown); a clip doesn't come round again soon, the seam
  between the last flip and the first included. Measured, 266 clips rated
  evenly at random, linear weights: a lap of about 800; a 5 every 121
  flips on average, never closer than 66 (200 seeds). Doubling weights
  (1 to 16): a lap of about 1,800, a 5 every 70, never closer than 41.
- *On the N64* (estimated, not measured): about 800 pins placed and one
  sort, about half a million cycles, some 5 ms at 93.75 MHz. Made when
  Alex presses Start, seeded from the moment he does (the console's count
  since boot as the Vines begin: `vines_play`), and played as the
  player's feed, a lap long; it wraps, as the lap does.
- *To the card* (11-03): `master build` writes the card's ratings beside
  its masters (`mastering/build/masters/<card>/ratings.txt`: the weights,
  then each rated clip's name and rating); the cards step makes the feed
  from them (`cards/scripts/card-feed.py`, "The list" below). A change to
  the ratings: `make masters`, then `make card-full-feed` (the feed and
  the images; nothing encoded again).
- *Flip:* the page's fourth mode, the cart's order played as Alex will
  flip through it: back and forward (← →), a new order (`n`, a new seed),
  the weights to change and save, a strip of the order around here (a bar
  a flip, as tall as its rating), 1–5 to rate the clip showing (counted
  from the next new order). The seed and the place are kept, so a reload
  comes back to the same flip.

**The workflow** (talked through 10-28): many decisions, each made
lightly.

1. *Seed:* the clip study's measures write a first guess for every clip,
   `by: guess`.
2. *Build them all:* minutes on the Mac.
3. *Triage:* the page puts the unsure first (the flags: still clips that
   move in part, staccato, flashes, uneven rates); the steady, smooth
   ones are near-certain.
4. *One look a clip, at the comparison copy:* the entry beside the
   other methods, looping, with its sound. The entry's right: accept,
   and it's `by: nelson`. Another tile's better: pick it, and that's the
   entry. A problem in part of it: the strip's frame numbers are the
   segment.
5. *The original,* on request: is a stutter Alex's, or ours?
6. *Cadence:* a sample of each method on the PVM, in SF.

Comparing is how Nelson decides, so it's the main view, not the
fallback.

What keeps it light: nothing is final (a master is made again in
seconds, so accepting means good for now); fewer decisions than clips
(the 145 steady 30s pass on NTSC); and a rule for second thoughts: if
ten seconds of looping shows no difference, it doesn't matter. And
company: Nelson, "I'll just need company for this", and he'll have it.

**The order of work.**

1. This story.
2. *A walking skeleton:* `master.py`, the schedule, drop and blend only:
   one clip from source to ProRes master, with its schedule and its
   review copy. *Built 10-28* (`scripts/master.py`, with `pass` too, and
   segments): three of the test card's Vines, both regions, six masters
   in about 8 s. Nelson, watching the review copies: "it's so good. I
   love this so much".
3. *Timing:* RIFE 4.25 on a test set of 8 to 10 hard clips (the spider,
   a strobe, the handheld pan, an uneven 2013 clip, a still one that
   moves), at 224 and at the source's size, on the Mac's GPU and its CPU.
   It says where the full runs happen (overnight, or a rented GPU), and
   gives the working resolution its first answer. Iteration goes by the
   test set, not the 266. *Measured 10-28, on three test clips:* the
   Mac's GPU (MPS), 11 ms a made frame at 480, 7 ms at 224; this
   workspace's 2 CPU cores, 210 and 63 ms. All 266 for PAL at the
   source's size: minutes on the Mac, a night on a small CPU. No rented
   GPU, and the working size isn't a question of speed.
4. *`mastering/`:* the skeleton moved into its own project, and the sound
   moved in with it (the `.wav64` bytes proving the move). *Built 10-28:*
   a module for each part, `uv run master build` (README there), tests
   for the schedule's arithmetic (`uv run pytest`). The sound's stages
   moved from `scripts/vine-sound.py` word for word; on the ten steady-30
   test clips, each NTSC master's sound, converted as `vine-sound.py`
   converts, is the test card's `.wav64`, byte for byte, the first time.
   Until step 6 the card's sound still comes from `vine-sound.py`: the
   stages are in two places for now, and step 6 leaves it only the
   conversion.
5. *Then:* the treatment file seeded from the catalogue's guesses; the
   review page; EMA-VFI. *Seeded 10-28* (`master seed`, appending, so
   the file's notes stay): all 266; PAL 68 drop and 198 interpolated
   (the study's 42 drop and 26 still, 198 interpolate), NTSC 145 pass and
   121 rife-4.25 (until the grid, "Open"). *The review page built 10-29*
   ("Reviewing").
6. *The cart's encode reads the masters,* picture and sound, and the card
   gets its folders per region (below, "The feed").

**Open.**

- *A clip's length* (decided 10-28): the last frame's time plus as long
  again as the gap before it, and the ticks rounded to the nearest whole
  frame. 25 fps can't always meet a 30 fps clip's length (n / 30 = m / 25
  only when n is a multiple of 6), so a master can be up to half a frame
  long or short: 20 ms at 25. The seam fits the sound to it, as it fits
  the sources' own -28 to +22 ms now. Nelson: a consequence of the
  pipeline, "let's definitely keep it in mind": if loops sound cut short
  or padded, this is the lever.
- *Where the masters live* (talked through 10-28: Nelson, "I'm okay with
  masters alongside media and cards"). A third folder at the top, shaped
  like `cards/`: not in `media/` (the build never writes there), not in
  `build/` (that's for what can be thrown away; masters are slow to make
  and the record of every decision). A folder each for the clean masters
  and their review copies (Nelson: not a `review/` inside a folder of
  clips), named alike (Nelson: `-clean` and `-review`, so the two read
  the same way), the same clip names in both:

  ```
  masters/
    full/          ignored, like cards/full
      pal-clean/   the clean masters, nothing else: what the encode reads
      pal-review/  each review copy, with its schedule (and fingerprint)
      ntsc-clean/
      ntsc-review/
  ```

  Nothing in them can reach the card: the card's list is made from the
  sources (`encode-media.sh` lists `media/…/vines/*.mp4`), and the
  encode will look up each master by that name. *Later:* how the card's
  build switches from sources to masters (step 5); whether the 11 test
  Vines get masters, and whether they're committed (ProRes is big); and
  all of it again when hi-player joins hicart (the whole-project review).
- *Moved, 11-02* (NOTES, "The restructure"): every `build/` is derived and
  safe to delete, the masters included (Nelson: a fresh checkout, the
  source media put in `media/`, should build from start to finish). The
  masters are in `mastering/build/masters/<card>/<region>/`, alone: what
  the cards step reads; the review copies, schedules and comparison
  copies in `mastering/build/review/<card>/`. The clip studies moved into
  `mastering/studies/`.
- *Doubled frames:* found by the measure, or said in the treatment.
- *NTSC for clips under 30 fps:* repeat frames (the plan of the frame
  budget) or interpolate up: a treatment like any other.
- *The test set:* which clips.
- *Clips on a 30 fps grid with frames missing* (Nelson, 10-28, reading
  2013-06-21's NTSC schedule: "a lot of fractions that are the same in a
  row"). That clip is a 30 fps recording whose phone dropped frames: its
  gaps are 33.3 ms, and now and then 66.7, 100, 133 (a 133 ms one is the
  hold he saw near output frame 175). Its frames sit on a 30 fps grid,
  but shifted from the master's clock by part of a frame (the shift moving
  a little at a hiccup), so every tick falls at the same fraction (.80,
  .95) and every frame is made, though a real one is 7 ms away. Only the
  spacing of motion matters, not a constant shift (a frame is on screen
  33 ms on NTSC; the sync's tolerance is wider). So: conform the source's
  times first: where its frames sit on a 30 fps grid, put them on it,
  in step with the master's clock; then NTSC shows every real frame and
  makes frames only where the phone dropped some, and PAL starts from a
  clean 30. Measured: 28 of the 119 uneven clips are on one 30 fps grid
  from their first frame to their last (every frame within 4 ms); others
  shift theirs at a hiccup, as this one does.

  *Talked through (10-28, past midnight).* The slips: in its own units
  (1/600 s; a 30 fps frame is 20), 2013-06-21's gaps are 20 (152 of
  them), 40, 60, 80 (frames dropped: holes, the grid kept), and four of
  41, 61, 101: a unit longer than whole frames, each moving every later
  frame 1.67 ms later. The camera's clock a hair slow, caught up a unit at
  a time. Nelson: it's clock jitter; snapping to the grid is right, and
  it's what Vine showed: "there's no way that Vine was somehow ...
  synthesizing a new frame 80% of the way between two frames". His one
  question: is the grid known, or guessed? *Read from each clip:* the
  commonest gap is the period, and every gap must be a whole number of
  periods, within 2 ms. Measured on the uneven clips: 109 explained, 80
  on 30 fps, **24 on 24 fps, 5 on 20 fps** (assuming 30 would have been
  wrong for 29); the drift by a clip's end at most 6.7 ms, short of the
  half frame that would skip a slot. 11 explained by no one grid, their
  worst miss half a frame (a rate changing mid-clip?): they keep going by
  each frame's own time until looked at. So: the grid found, each frame
  put in its slot, the schedule working from real frames in true slots
  and the holes where frames were dropped. And what fills a hole is a
  treatment's choice: held, as Vine did and as Nelson has watched for
  weeks, or made.

  *Then (Nelson, 10-29, 12:30-ish): not in the treatment file.* "Treatment
  is not a description of the file": the grid is a claim about the source,
  when its frames were captured, so it has a file of its own,
  **`timing.yaml`**, beside `treatments.yaml`: decisions in one, the
  sources' account in the other, each revisable without the other. And
  his guess about the 11 that no one grid explains, that Vine's editor
  joined streams of different grids: **all 11 are runs of 30 and 24 fps
  taking turns**, 2 to 7 of them (5 clips of 2 runs, 3 of 3, one each of
  4, 5, 7), no frame left unexplained. Vine was tap-to-record; each tap a
  piece, its rate the phone's for the light.

  Within a run its own frames' phase stands: a 30 fps run that sits a
  fraction off the master's clock is shown as it is by `drop`, which is
  the nearest real frame at each tick: the slide Nelson wanted, every
  real frame shown once, done by a decision in the treatment file rather
  than by a dishonest grid in the timing file.

  *`drop` is `nearest`* (10-29; Nelson: "drop isn't a great name ... is
  it nearest?"): skipping a frame in six is only what the nearest frame
  does from 30 to 25; it also repeats going up, holds over a hole, and
  slides a run that's off the clock. Renamed, the 68 seeded entries with
  it; what it does unchanged.

  *Built 10-29 (while Nelson was in the shower):* `mastering/timing.py`
  and `master timing`, which measured all 266 and wrote `timing.yaml`:
  120 entries (one grid: 80 at 30, 24 at 24, 5 at 20; several: the 11),
  146 steady, no entry. A run's frames are put in their slots by
  counting each gap's whole slots, so a slow camera clock's slips can't
  move a frame into the wrong slot; the most any frame moved, 6.7 ms.
  Every build checks the claim (a gap that isn't a whole number of slots
  stops it), puts the frames in their slots before the schedule, records
  the timing in the schedule's head, and the timing entry is in the
  fingerprint. On 2013-06-21, NTSC with `rife-4.25`: all 168 real frames
  shown, 27 made, only in the holes (it made 195 of 195 before).
- *The cuts* (Nelson, 10-29, after the first build of all 266 on his
  Mac: "there ends up being motion interpolation where there should be a
  cut"; on 2014-06-25.Mtj3awQHMqD, Alex's face jumps sides at a cut, and
  RIFE draws it sliding). Measured: 82 clips have cuts, and 385 frames
  were made across one (160 PAL, 225 NTSC; more in NTSC because in Vine a
  new tap is often a cut and a hole at once). Decided: a cut is a claim
  about the source, so it has a file of its own (Nelson: "it feels good
  that our grids are frozen now"), **`cuts.yaml`**, beside `timing.yaml`;
  **no method makes a frame across a cut**, a rule of the schedule, so it
  holds for every method to come; and how one is crossed is the
  treatment's choice, `cuts: nearest` (the default: Alex's hard cut as he
  cut it) or `cuts: blend` (Nelson: where nearest would hold a frame and
  look worse, a quick blend may look better). The comparison copy obeys
  the clip's cuts in every tile.

  *Built 10-29, past 2 (while Nelson showered):* `mastering/cuts.py` and
  `master cuts`, with the clip study's detector (two frames at 224 whose
  28x28 layouts correlate under 0.5, the picture changing more than 10 of
  255): 639 cuts in 82 clips, the same cuts as the study found in all 266
  clips; 82 marked borderline (within a tenth of a threshold), to be
  looked at. A flashing clip shows as many "cuts" (2016-12-31.59e5v7jP9Tq,
  39): crossing them by nearest is what the study wanted for flashes
  anyway. Frames made across a cut now: 0 (385 before); the 385 ticks are
  crossed by nearest, and the schedule's rows say so. Checked on
  2014-06-25.Mtj3awQHMqD: at the cut, all four tiles show frame 75 itself.
  The cuts are in the fingerprint, and in each schedule's head.

  Judging cuts, and treatments, needs the clip as Alex posted it
  (Nelson: otherwise "I'm just not going to know what has happened"): the
  review page shows **the original, playing as he made it**, one flip
  away from the master and the comparison, as a view of its own, not an
  extra.
- *The card's sound at 44.1 kHz instead of 32* (Nelson, 10-28): the
  sources are 44.1 kHz stereo; 32 drops what's above 16 kHz, for about
  38% less sound on the card and less work for the mixer. A listening
  test on the cart, some other night. Conversion, not mastering.

## The feed: a list on the card (2026-10-23 night, for review)

The feed is compiled in today: `src/core/media.c` names the 11 clips on
the card. For the gift it's all of Alex's Vines, and the card is built
from a source outside the repo (NOTES, where we are, item 2), so the
cart has to learn its feed from the card. The plan since the 21st: a
list file on the card, written by the pipeline. Nelson: "isn't that the
same as just listing the directory?" Close, but not the same:

- *Strays:* a Mac writing to a FAT32 card leaves a `._name` beside every
  file it copies, and `.DS_Store`, `.Spotlight-V100`, `.Trashes`. A
  listing must know to skip them; a list names only what the pipeline
  made.
- *Order:* the feed's order is a decision (by date, as now; perhaps
  shuffled at START, later). FAT32 keeps a directory's entries in the
  order they were written: the cart would sort 266 names at boot. A list
  is in order already.
- *Cost:* on the real card, a listing of several hundred entries (three
  slots each, for the long names) is a few hundred sectors read at boot;
  a list is a few. (Measured on the console after Nov 18.)
- *A statement:* the list says what the pipeline put on the card. The
  build checks every name in it has its files; the cart trusts it.

The list can drift from the files only if someone copies one without the
other; the pipeline writes both, together.

**The list.** `card:/vines/feed.txt` (11-03: with the ratings, "Ratings,
and the order"): the weights on the first line, then a clip's name and
rating a line (its files' names without the extension), in name order
(their dates), and nothing else:

    weights 1 2 3 4 5
    2016-05-01.ixWOBgjwE76 3

Plain text, so a person can read it on the card. Strict (Nelson, 11-03:
one program writes it, one reads it, both ours; a list that's wrong is a
bug, and says so loudly): every line ends in `\n` alone, no blank line,
five weights each 1 or more, each rating 1 to 5; the cart asserts on
anything else, naming the line. Written by `cards/scripts/card-feed.py`,
from the card's encoded clips and its ratings, which checks the same and
more (every clip rated, every rating a clip on the card, every clip's
files in both regions), so nothing it writes fails on the cart.
(Before 11-03: a name a line, blank lines and `\r` let by.)

**Read once, at boot.** `media_feed_load()`, after the card is mounted:
the file read whole, its names kept in memory set aside once (266 names
of about 30 bytes: under 10 KB) for as long as the cart runs, each
already a path (`card:/<name>.m1v`), as the player takes them now. The
feed asserts at boot if the list is missing, or names fewer than three
(the conveyor needs three: VINES, "The crash cut"). The cart doesn't
check each name's files at boot: a find each, 266 of them, is seconds
on the real card; the pipeline checked them, and a Vine that can't open
its clip asserts as it does now.

**Who changes:** `media.c` loses its names and gains the loading;
`hi_media_feed` and `hi_media_feed_count` stay, filled at boot, so the
Vines screen and the tests don't change but for calling the load (the
tests boot the same way). The playback tests' `HI_CLIP` stays: a name
the feed must hold.

**A folder per region,** with the encodes per region (VINES, "The frame
budget, per region"), not before: `card:/ntsc/` and `card:/pal/`, the
same names in each, the folder chosen at boot by `get_tv_type()`. One
list at the root serves both. Until there are two encodes there's
nothing different to put in them, so this step keeps the card flat; the
region step adds the folders and the prefix.

**Two cards, one pipeline** (Nelson: "we need an image to run our
tests ... and also a way to build the full directory for the sd card").
The checks need a card that never changes but by our hand, its bytes
tied to the baselines; the gift needs all of Alex's Vines, which can't
be in the repo (too much, and the easter egg's song mustn't be: Nelson,
"Committing an entire mp3 of a song is too far for me"). So the pipeline
builds a card from a folder of sources into a folder of outputs, and is
used three ways:

**The layout** (Nelson: "I just really want to control the explosion of
folders"; then, "what if media is read only"): `media/X` is what goes
in, `cards/X` is what comes out, for the test card and for Alex's alike.

```
media/                 sources only: the build never writes here
  test/vines/          the 11 test Vines (committed)
  full/                ignored but for its own .gitignore:
    vines/             Alex's 266
    egg/               the 404 page's song and GIF
cards/                 the cards the pipeline makes from them
  test/                the test card: feed.txt and the 11 encoded (committed)
  test.img             its image, for ares and the checks (committed)
  test.manifest        how it was made: tools, flags, hashes (committed)
  dev/                 the dev card: the test card's 11, and egg/ (ignored)
  dev.img              its image, for ares (ignored)
  full/                Alex's card: feed.txt, ntsc/, pal/, egg/ (ignored)
  full-pal.img,        its images for ares, one a region: both regions are
  full-ntsc.img        over what a ROM can hold (11-03; NOTES) (ignored)
build/                 everything else built (ignored)
  media-tools/         videoconv64 and audioconv64, built from the fork
```

The test card stays committed (Nelson: "I like being able to commit our
derived stuff for testing"): the checks run from a clone, and a change
to the media shows in the diff. The manifest sits beside the image,
not in the card's folder: everything in a card's folder goes on the
card. `media/full/` and `cards/full/` each hold one tracked file, a
`.gitignore` that ignores everything else and says why. The regions are
the cards' (`ntsc/`, `pal/`), not the sources': one `.mp4` per Vine,
two encodes of it. (`build/build/`, where the ELFs land, is libdragon's
rule: a ROM at `build/X.z64` comes from `build/build/X.elf`. Renaming
it means our own rule in its place; later, if it bothers us.)

**Three cards, each built from named sources, each played by a command
with its name in it** (Nelson: "I won't remember how this stuff is built
or what the condition is for it to read one image vs the other"; then,
"There must be another way ... We need different ways to launch these").
Nothing switches on its own: a card always holds exactly its row.

| Card | Made from | Built by | Played by | In git |
|---|---|---|---|---|
| *test* | `media/test/vines` | `make card-test` | `make player-emulate`, and every check | yes |
| *dev* | `media/test/vines`, `media/full/egg` | `make card-dev` | `make player-emulate-dev` | no |
| *full* | `media/full/vines`, `media/full/egg` | `make card-full` | `make player-emulate-full`; `cards/full/` copied to the SD card | no |

- *No conditions.* A card whose sources aren't there isn't built: the
  build stops and says what to put where ("put egg.gif and egg.mp3 in
  media/full/egg/"). It never substitutes something else.
- *The test card* holds no egg, ever: the checks and their baselines
  never see it. On a card without `egg/`, the egg screen isn't reached.
- *The dev card* is the test card's 11 with the egg beside them: what's
  needed to try the egg, or anything else that can't be committed,
  without all 266 on the machine. The song streams from the card, as
  it will on Alex's.
- *The full card* is Alex's: every Vine and the egg. Its folder is what
  goes on the SD card.
- *One script,* `scripts/encode-media.sh`, makes every card: given its
  sources and its folder. Every card gets its `feed.txt`, written from
  the clips it encoded; the stages are the same for all three. It
  refuses to write anything from `media/full/` into `cards/test/`, and
  `cards/dev/` and `cards/full/` are ignored: the song can't end up in
  a commit by a slip.
- *One place to look:* this table, and the same table at the top of the
  Makefile's media section.

**The steps:** 1, *the tidy:* the folders moved into this layout, every
path that names them updated, and nothing else: the card image and
every ROM the same bytes (done). 2, *the list* on the test card (done).
3, *the cards by name:* the image script learns folders (the test
card's image the same bytes), and the three cards' targets; the dev
card first, for the egg. 4, *Alex's card,* when the 266 are on the
machine building it.

**The proof:** the card's files the same but for `feed.txt` added; the
frame hash the same; the full checks pass with the feed read from the
card (the flip test walks it; the front door plays it). Then a feed of
other lengths, by hand: a list of three, and one of two (which must
assert).


**Moved, 11-02** (NOTES, "The restructure"): the cards are their own step,
`cards/`. Its scripts are in `cards/scripts/` (`encode-media.sh`,
`vine-sound.py`, `egg-media.py`, `make-sd-image.sh`, and `fixture.sh`),
with `cards/Dockerfile.media` and its own `cards/Makefile` (the top
Makefile hands `card-*` to it). What a card build makes goes in
`cards/build/` (`<card>/`, `<card>.img`, `<card>.manifest`), never
committed. The test card is a fixture, `cards/fixtures/` (a source, like
`media/`): `make card-test` copies it into `cards/build/`; `make
card-test-encode` and `fixture.sh freeze` make it again from
`media/test/`, when that's wanted.
The software's own test images (the stream test's, the two-decoders
test's, the FAT32 walker's) are made from the test card's image by the
Makefile, before the toolchain runs, in a small tools container
(`Dockerfile.tools`: mkfs.fat and mtools, kept out of the toolchain's
image), into `build/`. Only `test.img` crosses from the cards to the
software (Nelson: each thing lives with what it has the most affinity for).

## Decided (2026-10-16)

- **The Vines live on the SD card only** (Nelson). `rom:/` holds the
  player's own assets; every build reads media from `card:/`. So streams
  need no ROM backend.

## Decided (2026-10-15 review)

- Primary rule: never assume a clip fits; size by runway.
- The single SD buffer is a device property, not a design assumption.
- Cache unit 4 KB; transfers 1..64 sectors; blocking reads cover the request
  plus a configurable minimum.
- `hi_stream_try_read` (non-blocking) / `hi_stream_read` (blocking).
- `hi_loader_poll` callable any number of times; one operation per call
  first.
- wav64: three read strategies (file, ROM, user); ROM is its own async
  strategy using the existing ticket contract.
- Video: a `video_reader_t` the decoder pulls from (blocking read at open
  only, for the header, so info is valid after open); FRAME / NEED_DATA /
  END from `video_next_frame_status()`, with `video_next_frame()` as a
  compatible wrapper. Retries scan only new bytes.
- `hi_` prefix for our side; libdragon style for the fork additions.
- `wav64_reader_t` is public in `wav64.h` (hi-player builds its own).
- Keep A and B upstream-able.

## Still open

1. **Starting numbers:** prefetch transfer size and blocking minimum. Proposal:
   start at 8 sectors each, then sweep with the fake card.
2. **The stream cache's implementation: decided, the watermark** (Nelson,
   2026-10-16 evening: simpler, and measured faster; NOTES "the cache is a
   watermark"). How the run is kept changed since (Nelson, 2026-10-17;
   NOTES "the cache, by where its run starts"): not `[lo, hi)` in sequence
   numbers that only grow, but where it starts, `first_unit`, `first_slot`
   and `length`, each in a known range; `src/stream/hi_stream.c` "The cache" is
   the description. What follows is how we got there. (Reviewing `streams` with
   Nelson, 2026-10-16.) The interface is right (Nelson): open, close, size,
   `try_read`, `read`, `hi_loader_poll`, stats. How the cache is kept
   isn't settled, and we'll come back to it, maybe the same day, once more
   of part 2 is in.
   - **Today, a set:** any unit in any slot. `find` scans the slots;
     `first_missing` and `runway_ms` call `find` for every unit of the
     window; `victim` picks the slot furthest behind. Good for any access
     pattern: seek away and back, and what was cached is still there.
   - **Measured** (stream-test ROM in ares, CPU timing approximate; an
     idle poll = every window cached, nothing to load, the steady state):

     | streams × units | idle poll | poll that loads |
     |---|---|---|
     | 1 × 16 | 16 µs | 1.70 ms |
     | 2 × 16 | 32 µs | 1.77 ms |
     | 4 × 16 | 65 µs | 1.86 ms |
     | 4 × 32 | 195 µs | 2.23 ms |

     The cost is streams × window × slots: doubling the units triples it.
     Most of a loading poll is the synchronous SD wait (the fake card's
     model of it); async is the lever for that one.
   - **Nelson:** confirming there's nothing to do should be free, or
     virtually free; and once `hi_loader_poll` keeps working until a
     deadline, finding the next job has to be cheap too. He's leaning
     that way.
   - **Option: a ring with a watermark.** The cache holds one run
     `[lo, hi)` going round the circle; a unit's slot is arithmetic; the
     first missing unit is `hi` and the runway is `hi − pos`; `lo`
     advances only when a load needs its slot (the same eviction as today
     for forward readers, no tuning). Loses: after seeking away and back,
     the old run is gone (reloads; still correct). Our consumers read
     forward and wrap.
   - **Option: keep the set, and keep its reductions incrementally**
     (Nelson: denormalizing is fine when a reduction is expensive to
     recompute and cheap to update, e.g. a count of units cached ahead,
     updated on load, read and eviction).
   - Decide with the frame budget (3) in hand. To compare on numbers, the
     timing code goes into the stream-test ROM as a `POLL` line.
   - **Frame budget measured** (NOTES 2026-10-16 evening): the hardest
     clips leave ~11 ms of 33.3 free per frame, so an idle poll is under 1%
     of it (under 2% at 4 × 32). Not a speed question: simplicity decides.
3. **The frame budget, per region** (Nelson, 2026-10-16). The cart must play
   smoothly on both: Alex's N64 is **PAL** (50 Hz). The plan, from a few
   weeks ago: **an encode per region**, chosen at boot by `get_tv_type()`:
   25 fps for PAL, 30 fps for NTSC, so every frame is 2 vblanks on either
   console. Retiming happens at encode time (30 → 25 drops frames or
   interpolates; 25 → 30 duplicates), not at playback. That makes the
   tightest budget **NTSC at 30 fps, 33.3 ms a frame**: engineer against
   it, with the hardest clips we have (2016-05-01.ixWOBgjwE76 and
   2016-02-03.iJvmp96PD3z: decode alone is ~19 ms a frame, see NOTES
   2026-10-16 late afternoon), measuring
   where a frame's time goes (decode, blit, audio, loader, waiting) before
   choosing (2) or neighbor pre-decode. With per-region encodes the target
   can be stricter than "no frame held 4+": every frame held exactly 2.
   - **ares at 50 Hz:** `ARES_REGION=PAL scripts/ares-test.sh ...` (our ROMs
     are region free; ares's boot preference picks the console). The log's
     `TV:` line says which.
   - **The consoles aren't exactly 50 / 60 Hz:** libdragon reports 49.920
     and 59.826 Hz. So a 25 fps clip on PAL runs 0.064 ms a frame long, and
     the sync drops a vblank every ~312 frames (~12.5 s): measured, 6 frames
     held 1 vblank over 10 loops, at events 313, 628, 943, 1259, 1574 (and
     the first frame). A 30 fps clip on NTSC would drop one about every
     ~172 frames (5.7 s). To have none: encode at the console's real rate (24.96
     and 29.913 fps, the audio resampled to match, a 0.16% / 0.29% change),
     or at playback, run the audio a hair slow (`mixer_ch_set_freq` scaled
     by refresh / (2 × fps)) so the audio clock is the display's. Open.
     With the heard clock (step 4) it's the rule's answer, as expected: on
     NTSC 30 fps, one picture held 1 every ~172 (6 in 10 passes).

4. **A clip's start** (found 2026-10-16, NOTES evening "the audio streams").
   The player shows frame 0 as soon as it's decoded, then decodes frame 1
   cold while frame 0 is on screen, so frame 0's hold is 1-4 vblanks
   depending on timing. Every flip starts a clip, so: pre-roll (decode a
   few pictures into the queue, and have the audio's first units loaded,
   before showing frame 0 and starting the audio), which is also where
   neighbor pre-decode would plug in.
   **Solved by step 3** (2026-10-17 evening, NOTES "step 3: pre-roll"):
   `vine_ready` (2 pictures waiting, one unit of the sound cached past its
   reader) and the loop starts the Vine only when it's ready. Frame 0 is
   on screen for exactly 2 vblanks, nothing is held 3, in every build;
   the sound's extra blocking read is gone. Open from it, then: decoding
   ahead with no frame taken couldn't make room in the decoder's 32 KB
   bitstream buffer (K = 3 didn't fit the hard clip). Fixed on branch
   `poll-room` (NOTES, "poll-room: decoding ahead makes its own room"),
   with the picture-hash instrument made a build option that doesn't wait
   on the RSP.

5. **One scheduler** (Nelson, 2026-10-16). Today the loop decides who runs
   next in seven places (NOTES evening, "the video streams too"). With
   several decoders and streams, that becomes one place that picks the next
   piece of work by urgency: audio runway, then the picture due soonest,
   then prefetch, then pre-decode. The frame budget is how we check it.

6. **Checking A/V sync** (Nelson, 2026-10-16: "eventually, it'll be
   important"). The definition of done says within ~40 ms; the offset at the
   loop seam is unmeasured. Three checks, each catching a different mistake:
   - **In the player:** at the vblank frame N goes on screen, the sample
     coming out of the audio interface is the mixer's position minus what's
     still queued in the AI buffers. Compare with frame N's time in the clip:
     an offset per frame, logged beside the frame log (the seam, stalls,
     later flips).
   - **In the source:** phone MP4s can start audio and video at different
     times (`ffprobe` start_time per stream, edit lists). The encode should
     line them up, or we'd play a recording that was off to begin with.
   - **End to end, a clapperboard:** a synthetic clip, a white flash and a
     click every second with a frame counter burned in, through the same
     pipeline. Record ares's output (or the console through the Cam Link,
     after Montreal) and measure flash-to-click with ffmpeg. The one that
     can't fool itself.

7. **The main loop, for many Vines** (talked through with Nelson,
   2026-10-16 evening, pacing after dinner). Goal (Nelson): as simple as
   possible, and not a jumble: "I know what will happen and when and why."

   **Two firm deadlines; everything else hangs off them.** The *vblank* (a
   decoded picture must be waiting before the vblank it's due at, minus the
   blit) and the *audio interface* (`mixer_try_play` must refill each AI
   buffer before the hardware reaches it; a miss is audible). Decoding,
   loading and the SD card are dependency chains off those two; flip
   latency and the controller are soft targets; the loop seam is a
   simultaneity rule.

   **The loop, as sketched** (Nelson's shape; one function, read top to
   bottom, each line a small bounded helper):
   1. Update the animation; decide which Vines are **visible** and which
      one is **playing** (Nelson: "active" means playing; the others are
      frozen). (Since "Flipping: the story", *active* names which Vine is
      wanted and *playing* what a Vine is doing.)
   2. **Must-work:** do what it takes for every visible Vine to have a
      picture at the head of its queue. Only those Vines, most urgent
      first.
   3. **May-work:** until a framebuffer is free (`display_try_get`; no
      blocking `display_get`, since async completions and the mixer need
      attention at any time), pump, then do the most useful thing in
      priority order: the playing Vine's decode-ahead, then neighbors'
      first pictures.
   4. Draw the heads of the visible Vines; show (`rdpq_detach_show` queues
      the switch for when the RDP is done; the VI takes it at the next
      vblank, so this doesn't block).
   5. For the playing Vine, pop the head once its time has passed (the sync
      controller decides). A Vine that isn't playing never pops: its head
      is its frozen frame, which is what a flip draws. Off screen, it can
      be dropped.

   **The pump:** `mixer_try_play` (returns at once when the AI wants
   nothing) and the loader's step. Both cheap when idle; every waiting spot
   calls it. **The scheduler is the order of the lines**: priorities are
   code, not data.

   **Video API (fork):** Nelson is suspicious of `video_next_frame`: it
   merges "see the picture due next" with "consume it", and with a looping
   decoder a consumed picture is gone. The loop wants **peek** (the head,
   maybe drawn several times while frozen), **pop** (release it when its
   time has passed), and something like "decode until there's a head"
   (must-work), next to `video_poll` (one bounded step, may-work).
   *Settled in step 4:* take and release (`video_take_frame`,
   `video_frame_unref`; libdragon change C), no peek; the Vine holds what
   it took (current and next), and must-work went away (`vine_advance`
   only takes what's decoded; spare time decodes).

   **The loader stays the only owner of SD reads and DMAs**; streams stay
   passive caches; no stream wakes its consumer (the decoder's next cheap
   poll finds the data). Async (start a read, return; DMA when ready;
   commit when done) is an extension of the loader's step, driven by the
   pump. A seek starts its stream's run over at once and abandons a
   transfer under way for the old run (its units are thrown away when it's
   done); a blocking read lets the transfer under way finish first. No cart IRQ on v1 (Nelson:
   for the v2 board); the PI's DMA interrupt exists, but cheap polling is
   enough at these scales.

   **A Vine is like a process** (Nelson): adding one opens its streams
   (video, audio) and decoder; dropping one closes them. It's the one
   abstraction that earns its place.

   **Open: runway for a Vine that isn't playing** (Nelson: it doesn't
   fit). Runway is time until starvation, and a stream nobody consumes
   never starves; worse, today's loader ranks a nearly empty neighbor as
   the most urgent stream of all. Proposal: the Vine gives each stream a
   **role**, and the loader serves roles in a fixed order: (1) playing
   streams below a low-water mark, least runway first (deadlines);
   (2) neighbors short of a **pre-roll target** (their first few pictures
   and first stretch of audio), nearest neighbor first; (3) playing
   streams topping up to a full window. A flip swaps roles. The low-water
   mark should come from the worst-case refill time, not tuning. (In "I/O:
   the story" (1) is the must class and (2) and (3) are should ranks; the
   low-water mark is where a playing stream switches from one to the
   other.)

   **Settled later the same evening (Nelson, after thinking it over in the
   shower):** the simplest thing that works. A stream knows one thing about
   its consumer: **`playing`** or not, set by its Vine (a boolean, not a
   "state": streams have internal states, waiting on the card or the DMA;
   if a third case ever appears, it becomes an enum then). **Not playing
   means "keep your beginning ready"**: when a Vine stops playing, its
   streams' read positions go to 0 and the loader fills from the start, at
   the lower priority (with the watermark, that's all it takes). This
   covers neighbors waiting their turn and Vines that just left alike (you
   can flip back). The decoder isn't polled while not playing, so its
   frozen head picture stays drawable for the slide-out; when the Vine
   plays again, the decoder rewinds and finds its start cached. (Refined in
   "Flipping: the story": a Vine rewinds when it stops, at once in the
   crash cut and once it's off screen with a slide, so it's ready again
   before it's wanted; the renderer's references keep a frozen frame
   drawable meanwhile.) **Flipping
   back starts a Vine over**, like the original app (Nelson: people flip
   to see the beginning again). A "leaving" state (wants nothing) was
   considered and not needed: the card has ~25x the bandwidth one playing
   Vine uses, and playing streams come first. The fixed order stays; how
   the low-water mark is set is still open.

## Parked ideas

- **Mastering in its own document** (Nelson, 2026-12-25): mastering runs
  on the Mac, in Python, with decisions of its own; nothing of it runs on
  the N64. Its stories could move to a MASTERING.md, with one more pass
  over mastering's citations. Not now.
- **Fill the pillarbox** (Nelson, 2026-10-17): the black either side of the
  224×224 picture filled with a heavily blurred, scaled-up copy of it, as
  video apps do. A cheap way, for later: the RDP draws the picture into a
  tiny surface (downsample by drawing small), then draws that surface
  stretched over the sides with bilinear filtering (upsample by drawing
  big): almost no CPU, a few KB. Costs RDP time and some RAM, both to
  measure.
- **Continuous-feed loop:** the reader wraps around to offset 0 instead of
  reporting the end, so the decoder never restarts. Kills the loop stall if
  pl_mpeg accepts a repeated sequence header mid-stream. Experiment, don't
  assume.
- **Loop stall:** fixed 2026-10-16 (see "Loop" and NOTES): no frame held 4+
  vblanks, no skips.
- **Split SD buffer:** an extra mailbox argument for the buffer offset turns
  one 64-sector buffer into two halves, so transfers and DMAs can pipeline
  (gateware/firmware; after Montreal).
- **Async stream strategy for audio:** DMA straight from the SD buffer into
  sample buffers using the same ticket contract. Not needed now; the
  interface already allows it.
- **Pre-decoding neighbors:** needs two decoders alive, which means managing
  the RSP quantization matrices (uploaded only at the sequence header).
- **Fragmentation under flipping:** open and close clips a few hundred times
  and watch `mem_probe`'s fragmented number. Holes from identical clips should
  be reused exactly; if fragmentation grows anyway, go allocate-once
  everywhere, or arenas (which would need libdragon's decoders to accept an
  allocator, an invasive change).
- **Decode-ahead with slack:** spend idle frames decoding into
  `buffered_pics` so spikes at f26/f71 have frames to cover them.
