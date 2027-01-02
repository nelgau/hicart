# hicart: for Claude, at the start of a session

Home Invader 64 is Nelson's N64 cartridge: an ECP5 FPGA, its design in
Amaranth, built with the open-source toolchain. It's a gift for his friend
Alex: it plays Alex's old Vines from an SD card sealed inside the cart, on
his PAL console as well as on NTSC ones. The Vines go from the source media
to the cart in three steps (the top `Makefile`, and docs/VINES.md's "The
repo's shape").

## What's where

One level deep on purpose: each folder's own README (or its notes) has the
detail, so things can move without this going stale. If you move or add a
top-level folder, change this list in the same commit.

- `hardware/`: the boards, in KiCad.
- `gateware/`: the FPGA design (the Python package `hicart`) and its tests.
- `firmware/`: code for the soft cores (RISC-V).
- `software/`: code for the N64, its programs side by side (the player,
  the title screen inside it, the bring-up, the RAM test and the color
  bars), sharing one libdragon
  (Nelson's fork) and Tiny3D.
- `media/`: the sources of Alex's Vines.
- `mastering/`: step 1, the media to masters.
- `cards/`: step 2, the masters to the SD cards.
- `art/`: the drawn things: the title's 3D scenes (`scenes/`), the title's
  layout over them (`composition/`), and the lettering's font.
- `scripts/`: the bench.
- `docs/`: the notes, and references.
- `roms/`: test ROMs, your own copies (not in git).

The front door is the top `Makefile`: `make help` lists everything. Only
it touches the cart (flashing, sending, the console's power), reading the
bench's hardware from a file per bench, `bench-09.env` (the default) or
`bench-03.env`, chosen with `BENCH=` (NOTES, "two benches"); the projects below it only make files
and run their tests (NOTES, "the top level's names, decided"). On the
cart, the console's log (libdragon's `debugf`, through ISViewer) comes out
of the board's FT2232H: `make log`, with `--until`/`--seconds` for a run
that has to end on its own.

## Where the thinking is kept

Everything we've decided, and why, is in `docs/` (its README.md is the
map):

- `docs/NOTES.md`: the working log, newest decisions near the top. Read
  the top of it before changing anything.
- `docs/VINES.md`: the Vines, from Alex to the screen: mastering, the
  cards and the player. Code comments cite it by name and
  section ("VINES.md, 'The crash cut'"): look there.
- `docs/TITLE.md`: the title screen's scenes and what draws them, cited
  the same way ("TITLE.md, 'The behaviors'").
- `docs/GIFT-BOARD.md`: the board Alex gets.

When this file, NOTES or a comment says "NOTES", "VINES" or "TITLE", it means
those files in `docs/` (VINES.md was DESIGN.md until 2026-12-25: older
NOTES entries call it that). The player came from its own repo, hi-player, with
its whole history (NOTES, "The move into hicart, planned").

## Your workspace

The cloud workspace can be replaced, and loses the toolchain and ares when
it is. If `$N64_INST/bin/mips64-elf-gcc` or ares isn't there, put them back:

    software/player/scripts/workspace-setup.sh   (skips what's done; ares takes a while)
    export N64_INST=/opt/libdragon ARES=$HOME/ares148/build/ares

There's no ROM with Nintendo's IPL3 here, so the cart's ROM builds with
`make player IPL3=libdragon` (the tests don't need one). Then the player's
checks run here as on Nelson's Mac, from the top:
`make player-verify`, `make player-verify-smoke`, `make player-verify-full`.
Never two verify runs at once; kill a stray Xvfb by its PID, never `pkill -f` (it can kill your own
shell). The ares here draws, on Mesa's software Vulkan (the setup
installs it): `software/scripts/ares-shot.sh ROM DIR --at 5,10`
takes pictures of a ROM running. What the cart shows is still checked by
Nelson's eyes. The setup is the N64 side only. The gateware builds here too, with
uv (`make gateware`; uv fetches Python 3.10 and the packages, the FPGA
toolchain among them). The firmware builds with apt's `gcc-riscv64-unknown-elf` (an older GCC
than Nelson's). What goes on the cart is built and checked on his Mac.

What a Mac needs, beyond the README's Homebrew lines: Docker Desktop (the
libdragon CLI, through `npx`, and the cards' encoding run in containers),
the ares app (`make player-emulate`), `ykushcmd` in `/usr/local/bin` for
the board's power (NOTES, "the board's power, through the YKUSH"), and
test ROMs in `roms/`, his own copies, not in git: `make flash-testrom` and a gateware test
(`tests/integration/test_read.py`) read `roms/sm64.z64`, and the player's
cart ROM takes its boot from it: it boots with Nintendo's IPL3, not
libdragon's (NOTES, "the stage after Nintendo's IPL3"), and the build stops
without one.

## Commits and who wrote them (Nelson's)

- **Nelson is the author and committer of every commit.** Before
  committing from a new clone, set its identity:

      git config user.name "Nelson Gauthier"
      git config user.email "nelson.gauthier@gmail.com"

- **Claude's work is credited with a trailer** at the end of the message:
  `Co-Authored-By: Claude <noreply@anthropic.com>` (with the model's name,
  as the session gives it).

## How we work (Nelson's, standing)

- Commit and push to feature branches; merge only on Nelson's word,
  fast-forward.
- Refactors are proven unchanged before anything else changes: for the
  player, the same bytes with `make player-verify BASE=<ref>` and the frame
  hash; for the title, the same frames with
  `software/player/scripts/prove-frames.sh` (a hash of the framebuffer, in
  ares); for the Makefiles, the same commands from `make -n`; elsewhere, the same bytes built before and after against the same
  toolchain.
- Baselines (`software/player/tests/baselines/`) change only with Nelson's
  OK, after looking at what changed.
- What runs on the cart is checked by Nelson, on the bench.
- Never commit `media/full/`: the complete set of Vines is hundreds of
  megabytes, too much for a git repo; and the egg's song, in it, is media
  we don't hold the rights to, which stays out whatever its size. A few of
  Alex's frames and photos are fine, as the scenes' references.
- Commit messages say why. Simple and clear over clever.
