# Lab notebook

Running notes: what we tried, what we measured, what we decided.
Newest entries at the top.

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
  `Dockerfile.ffmpeg` / the `libdragon-ffmpeg` image are now optional.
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
  loop. Identical to the earlier run.

**To check on Nelson's laptop.**
1. `make media` builds the image and reproduces the hashes in
   `media/MANIFEST.txt` (amd64 emulation on Apple Silicon; slower, fine).
2. `make build` + ares gives the numbers above.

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
