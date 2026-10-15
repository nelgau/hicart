# Lab notebook

Running notes: what we tried, what we measured, what we decided.
Newest entries at the top.

## Parked: hardware work for after Montreal (back Nov 18)

No hardware changes until then (Nelson's call). Emulator-side work continues.
Each item says what it needs and why it's worth doing.

- **Respond before CMD12 completes** (MCU firmware only). `sd_read` in
  `firmware/mcu/src/sd.c` sends CMD18, then CMD12 with an R1B busy wait,
  and only then responds. The data is already in the SD buffer before
  CMD12. Respond as soon as the last block lands, then send CMD12 before
  handling the next command (report any CMD12 error on the next command).
  Measure first: time the two `sd_op_cmd` calls separately to see how much
  of the 342 µs fixed cost comes after the data.
- **Cold-read penalty.** The first command after idle is slower. Measure how
  much slower and after how long idle, to decide whether a keep-alive read
  is worth it.
- **Faster PI timings.** Still at the Mario 64 defaults (`0x80371240`). DMA
  is ~5 MB/s and the PI bus is now the bottleneck. Find the fastest settings
  the cart handles reliably.
- **SD buffer in PI domain 2.** That would let the buffer get its own
  timings without affecting ROM.
- **Sector-progress register** (gateware). Expose to the N64 how many
  sectors have landed in the buffer, so it can DMA sector 0 while 1..n are
  still arriving. The SD writer already tracks its address on the MCU side.
  The `sd_read_dma(handle, dst, first, n)` shape already allows for it.

Not parked, because it's N64-side software and testable in emulation: splitting
`cmd_send` into `cmd_start` / `cmd_busy` / `cmd_finish`. `cmd_start` must
assert that BUSY is clear, because the mailbox gateware silently drops a
command written while busy (`w_stb & ~host_busy`), and it latches ARG1/ARG2
when the doorbell reaches the MCU domain, so the args must not be touched
while busy.

## 2026-10-14 (evening): Slice count, and how little margin we have

**Problem.** Nelson ran `make media` on his laptop (Docker, amd64 emulation
on Apple Silicon). Same ffmpeg package, same libdragon commit, same source
hash, but a different `.m1v` (and therefore `.seek`).

**Cause.** `videoconv64` doesn't set `-threads`. ffmpeg's mpeg1video encoder
splits each picture into one slice per thread, and the default thread count
is cores + 1, capped at the number of macroblock rows (14 at 224 px).
Re-encoding here with `--ffmpeg-opts "-threads N"` for N = 1..17:

- N = 3 (this 2-core workspace's default) reproduces our committed `f583978d`.
- N ≥ 14 reproduces Nelson's `6b1606bd` exactly, so his Docker VM has ≥ 13
  cores.
- Every other byte of the pipeline matched across machines, including under
  emulation. The `.wav64` stays the same except that it embeds the video's
  seek points, so it shifts only when keyframe offsets do (seen at N = 1).

**Correction to the entry below.** That entry blamed ffmpeg 4.4.2 vs 6.1.1
for the original 2-vs-6 skips difference. With 6.1.1 at 14 slices, ares
gives `skips=2, 4+:9`, exactly Nelson's original numbers. His libdragon
container almost certainly also ran 14 slices. The ffmpeg version did
change the bitstream, but slice count alone explains the timing gap.

**Is slice count a lever?** No. 10 loops in ares, from ROM:

| threads | slices | skips | held 4+ | mid-clip stalls (4+ minus 9 loop points) |
|---|---|---|---|---|
| 1 | 1 | 11 | 34 | 25 |
| 2 | 2 | 2 | 9 | 0 |
| 3 | 3 | 6 | 14 | 5 |
| 5 | 5 | 4 | 19 | 10 |
| 7 | 7 | 2 | 9 | 0 |
| 10 | 10 | 2 | 9 | 0 |
| 12 | 12 | 2 | 9 | 0 |
| 13 | 13 | 2 | 9 | 0 |
| 14 | 14 | 2 | 9 | 0 |

Not monotonic. The high-motion frames (f26/f27/f71/f107) sit right at the
decode deadline, and tiny differences in where the encoder spends bits push
them over or not. Picking a "lucky" slice count would be overfitting to one
clip. The real fix is margin in the player (decode ahead into the output
queue when there's slack, so a spike has buffered frames to cover it), and
this table is a good regression test for that.

**Decision.** Pin `-threads 16` (one slice per macroblock row, the
conventional MPEG layout; 14 slices at 224 px). This reproduces Nelson's
local output byte for byte. The manifest now records `Ubuntu 24.04` rather
than the point release, so it doesn't diff between 24.04.4 and 24.04.5.

**Still floating.** `ubuntu:24.04` is a moving tag. If a future point
release ships a new ffmpeg build, the version line in the manifest changes
and the hashes may too. The manifest is the detector; pin by digest if that
ever bites.

## 2026-10-14: Media pipeline (branch `media-pipeline`)

**Problem.** Nelson's build and Claude's build of the same commit ran
differently in ares (Nelson: 2 skips / 9 frames held 4+; Claude: 6 skips /
14 held 4+). Swapping ROMs showed ares is deterministic across machines and
the difference was in the ROM. The toolchain matched (GCC 16.2.0 on both),
so the culprit was the encoded video: Nelson's libdragon container
(Ubuntu 22.04) has ffmpeg 4.4.2, Claude's workspace has ffmpeg 6.1.1.
Different encoders produced different MPEG-1 bitstreams (565K vs 568K),
with slightly different decode cost at the high-motion frames f26/f27/f71.

**Decision.** Encoding becomes a deliberate step, separate from the ROM build:

- `make media` builds a small image from `Dockerfile.media` (Ubuntu 24.04,
  ffmpeg 6.1.1, always `linux/amd64`) and runs `scripts/encode-media.sh`.
- The script builds `videoconv64`/`audioconv64` from the libdragon
  submodule, encodes `media/*.mp4` into `filesystem/`, and writes
  `media/MANIFEST.txt` (ffmpeg version, libdragon commit, flags, input and
  output hashes).
- Encoded files and the manifest are committed. The ROM build
  (`Makefile.libdragon`) no longer runs ffmpeg; it packs `filesystem/`.
- `make clean` no longer deletes `filesystem/*` (it's source now).
- The libdragon toolchain image no longer needs ffmpeg, so
  `Dockerfile.libdragon-ffmpeg` / the `libdragon-ffmpeg` image are now optional.
  Left in place for now; switch `.libdragon/config.json` back to the plain
  image whenever convenient.

**Verified (Claude's workspace).**
- Docker Hub is blocked from Claude's workspace, so the image itself is
  untested there. The workspace is the same OS + ffmpeg package
  (Ubuntu 24.04, ffmpeg 6.1.1-3ubuntu5, x86-64), so the script was run
  natively instead.
- Re-encode is reproducible: `.m1v` sha256 `f583978d…57436`, identical to
  the earlier build.
- ROM built from committed files, 10 loops in ares:
  `skips=6 back=0, held 1:1 2:980 3:638 4+:14`, loop point held 5 every
  loop. Identical to the earlier run. (Superseded: see the evening entry
  above. Now `skips=2, 4+:9` with 14 slices.)

**To check on Nelson's laptop.**
1. `make media` builds the image and reproduces the hashes in
   `media/MANIFEST.txt` (amd64 emulation on Apple Silicon; slower, fine).
   First attempt: m1v/seek mismatch, caused by slice count (evening entry).
2. `make build` + ares gives `skips=2, 4+:9`.

## Reference: SD read timing model (measured 2026-10-14, hardware)

Linear fits, residuals ≤ 1.5 µs:

| | fixed | per 512 B block |
|---|---|---|
| `cmd_send(CMD_SD_READ, n)` (mailbox → card → done) | 342 µs | 52.8 µs |
| PI DMA, cart buffer → RDRAM | 5 µs | 100.3 µs |
| PI DMA in ares (from ROM) | 32 µs | 97.3 µs |

- 52.8 µs/block ≈ 4-bit bus at 20 MHz: blocks stream back to back.
- The 342 µs fixed cost is mostly the card's internal access time; a faster
  SD clock won't reduce it much (card choice might, e.g. A1/A2).
- PI timings are the Mario 64 defaults (`0x80371240`: LAT=64 PWD=18 PGS=7
  RLS=3); faster settings are untested on this cart.
- The first command after idle is slower (card wake-up); model separately.
- Fake card for emulator builds: `T_cmd(n) = 342 + 52.8·n µs`; DMA stays real.
