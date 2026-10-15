# Streaming design

Draft, 2026-10-15. For Nelson to mark up before any of it is built.

## Goal

Flipping between Vines feels effortless. Concretely: flips show the new clip
within ~100–200 ms, ordinary clips hold no frame for 4+ vblanks, the loop
point is invisible, A/V stays within ~40 ms, hammering the button can't break
it, and it survives a long soak.

## Constraints (measured or read from code)

- **4 MB of RAM.** Assume no Expansion Pak.
- **One SD operation at a time.** The mailbox drops a command written while
  busy. A read of n sectors takes 342 + 52.8·n µs.
- **One 64-sector SD buffer, always filled from offset 0.** A read's data
  must be DMA'd out before the next read starts.
- **One PI DMA engine,** about 100 µs per 512 bytes from the cart. The CPU is
  free while it runs, but every PI user (SD buffer, ROM/DFS, audio from ROM)
  takes turns.
- **Clips are small.** This Vine is 578 KB of video (about 88 KB/s, largest
  picture 10.7 KB, largest two in a row 19 KB) plus 107 KB of mono 32 kHz
  VADPCM audio (about 18 KB/s). The design must not assume a clip fits in
  RAM.
- **Codecs read in different patterns.** wav64's codecs read forward with
  small local jumps (stereo VADPCM alternates between two nearby spots;
  Opus/ULC use seek tables on a seek). MPEG-1 reads strictly forward. All of
  them jump back to 0 at a loop.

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
                │  one read at a time, 64-sector buffer
                ▼
  ┌──────────────────────────────┐
  │ loader                       │  once per frame: pick the stream with the
  │  - owns the SD card          │  least runway, start/finish one chunk read.
  │  - per-stream traces, stats  │  Blocking reads jump the queue.
  └──────────────┬───────────────┘
                 │ 32 KB chunks, DMA'd straight into cache slots
       ┌─────────┴──────────┐
       ▼                    ▼
  ┌─────────┐          ┌─────────┐
  │ stream  │          │ stream  │   one per open file: a small chunk cache
  │ (.m1v)  │          │ (.wav64)│   (slots labeled by chunk index), a read
  └────┬────┘          └────┬────┘   position, and a loop flag
       │ hi_stream_read      │ hi_stream_read_all
       │ (never blocks)      │ (blocks: services the loader for this stream)
       ▼                    ▼
  video adapter        audio adapter
  push bytes into      wav64 read-at callback
  pl_mpeg (append      (mixer can't say "no data",
  mode); "not yet"     so audio may block; it's kept
  = hold the frame     seconds ahead so it rarely does)
       │                    │
       ▼                    ▼
   libdragon MPEG-1     libdragon wav64 + mixer
```

### Stream

A stream is one open file seen through a chunk cache: a few slots (say
8 × 32 KB), each labeled with the chunk of the file it holds. Reading at an
offset asks "is that chunk loaded?":

- **Hit:** copy the bytes out.
- **Miss, non-blocking** (`hi_stream_read`): return 0, "not yet".
- **Miss, blocking** (`hi_stream_read_all`): ask the loader for exactly that
  chunk now, servicing it in place until it lands. No reverse prefetch.

Eviction drops the chunk furthest behind the read position (slack behind is
automatic). Prefetch is forward from the read position. A **looping** stream
keeps prefetching from offset 0 after the end, so the rewind at the loop
point is a hit. A neighbor clip is just a stream that has its first chunks
loaded and hasn't started playing.

Slots are 8-byte aligned and chunks are whole sectors, so loads DMA straight
into the cache: no bounce buffer, no FatFs window in the data path.

### Loader

The only code that talks to the SD card. Once per frame (`hi_loader_poll`):
if a read finished, DMA it into its slot; then pick the next chunk for the
stream with the **least runway** (milliseconds of playback loaded ahead of its
read position) and start it.

- **Step 1 is synchronous:** a chunk read and its DMA happen inside the poll
  (about 10 ms for 32 KB). The loader only does that on frames with slack, and
  the fake card will tell us whether that's enough.
- **Later, if needed, async:** start the SD read, return, and collect it on
  the next poll; overlap the DMA too. Needs one owner of the PI, which the
  loader already is.
- **Blocking requests jump the queue.** They still wait for an in-flight read
  and its DMA (worst case about 20 ms with 32 KB chunks; smaller chunks shrink
  that).
- **Where the file's sectors are:** from FatFs, chunk by chunk (or fast seek's
  compact cluster table; a contiguous file is one entry).
- **Instrumentation:** a per-stream trace fingerprint (each stream's chunk
  loads are deterministic even though the interleaving between streams
  isn't), and a counter of blocking reads (a health metric; it should stay
  near zero).

### Audio adapter

wav64 gets its bytes through a read-at callback (see libdragon change A). Our
callback calls `hi_stream_read_all`. Audio is the only consumer allowed to
block, because the mixer has no way to say "no data". It's also tiny, so the
loader keeps it seconds ahead and blocking is a safety net, not the plan.

### Video adapter

pl_mpeg in append mode with a 32 KB buffer (three of this clip's largest
pictures; assert if a clip needs more instead of letting pl_mpeg `realloc`).
Each frame: copy whatever the stream has into pl_mpeg, then ask for a frame.
pl_mpeg already refuses to decode a picture until the next picture's start
code is in the buffer, so "not yet" is native. We hold the current frame and
try again next frame. The copy means no one ever holds a pointer into the
cache, so there are no locks.

## libdragon changes (step 1: behavior-preserving)

Both are additions; existing functions keep their exact code paths.

**A. wav64 read-at callback.** Every codec reads through
`lseek(current_fd, off)` + `read(current_fd, dst, n)`: about eight such pairs
across raw, VADPCM, Opus and ULC, plus a few header reads at open, plus a
ROM-address shortcut. Replace each pair with one helper and let the
caller supply the strategy:

```c
typedef struct {
    int  (*read_at)(void *ctx, uint32_t offset, void *dst, int len);
    void (*close)(void *ctx);
    void *ctx;
    uint32_t pi_base;   // optional: data is also at this PI address (0 = no)
} wav64_reader_t;

void wav64_open_reader(wav64_t *wav, const wav64_reader_t *reader);
```

`wav64_open(fn)` becomes "build the default file reader (lseek+read, with
`pi_base` from the DFS ioctl as today) and call `wav64_open_reader`". The ROM
shortcut becomes a declared capability of the default reader instead of a
special case inside the codecs.

**B. MPEG-1 push mode.** `mpeg1_open` hardwires FILE mode, and the codec
interface takes a filename. Add a way to open with no file and feed bytes:

```c
video_t *video_open_push(video_codec_t *codec, const video_parms_t *parms);
size_t   video_push(video_t *v, const void *bytes, size_t len);
void     video_push_end(video_t *v);              // no more bytes
```

Two details the current API hides:

- **"No frame" is ambiguous.** `video_next_frame` returns false for both "end
  of stream" and, in push mode, "not enough data yet". We need a third state:
  either `video_next_frame` keeps its meaning and a new `video_has_ended(v)`
  disambiguates, or a new call returns FRAME / NEED_DATA / END. (Open
  question below.)
- **Header at open.** `mpeg1_open` forces the sequence header to be decoded
  immediately. In push mode the caller pushes at least the first chunk before
  asking for `video_get_info`, or open becomes lazy.

**How we prove step 1 changed nothing:** the existing ROMs use only the old
entry points, so the hardware path must still give `skips=2, held 4+:9`. A
video-only fake-SD trace must be unchanged for B, and an audio-only one
(video from ROM) for A.

## Memory budget (4 MB)

| | size | source |
|---|---|---|
| code + data + bss | 576 KB | `size hicart.elf` |
| framebuffers, 2 × 320×240 × 32 bpp | 614 KB | display_init |
| MPEG-1 pictures, (3 + 4 buffered) × 75 KB | 527 KB | pl_mpeg sizing at 224×224 |
| pl_mpeg bitstream buffer | 128 KB → 32 KB | step 3 |
| everything else (heap, stacks, mixer, RSP queues) | ? | measure |
| **left for streams** | **about 2 MB** | estimate, measure first |

A stream with 8 × 32 KB slots is 256 KB. Current clip (video + audio) plus
the heads of two neighbors fits with room to spare. Two easy wins if needed:
16-bit framebuffers (saves 307 KB; the YUV blitter already dithers) and
`buffered_pics` 2 instead of 4 (saves 150 KB).

## Plan

Each step is its own branch, measured with the fake card, and proven or
justified with the frame log and traces.

0. **Measure memory.** Print `sys_get_heap_stats` after init, after open, and
   during playback. Replace the estimates above.
1. **libdragon A and B.** Additions only; same numbers as today.
2. **Exercise the hooks with the simplest source:** a whole file read into RAM
   (this clip fits). Proves the adapters before any cache exists. Expect the
   audio single-sector reads and the 128 KB refill stall to disappear.
3. **Streams + loader, synchronous.** A test mode that reads a clip through the
   cache and compares it byte for byte with FatFs. Then switch audio, then
   video, to streams.
4. **Neighbors and flipping.** Joypad flips between clips; measure flip
   latency.
5. **Then, only if the numbers say so:** async loader, continuous-feed loop.

## Open questions for Nelson

1. **Tri-state frames:** `video_has_ended()` next to the existing bool, or a
   new FRAME / NEED_DATA / END call?
2. **Naming:** `hi_` prefix for our side (stream, loader), and plain libdragon
   style for the fork additions?
3. **Chunk size:** start at 32 KB (64 sectors, one full SD buffer)? Smaller
   chunks shorten the worst-case block; bigger ones cut per-command overhead.
4. **Upstreaming:** keep A and B shaped so they could be offered to libdragon
   later?

## Parked ideas

- **Continuous-feed loop:** keep pushing the file's bytes from offset 0 after
  the end, so the decoder never restarts. Kills the loop stall if pl_mpeg and
  the wrapper accept a repeated sequence header. Experiment, don't assume.
- **Split SD buffer:** an extra mailbox argument for the buffer offset turns
  one 64-sector buffer into two 32-sector halves, so reads and DMAs can
  pipeline (gateware/firmware; after Montreal).
- **Pre-decoding neighbors:** needs two decoders alive, which means managing
  the RSP quantization matrices (uploaded only at the sequence header).
- **Decode-ahead with slack:** spend idle frames decoding into
  `buffered_pics` so spikes at f26/f71 have frames to cover them.
