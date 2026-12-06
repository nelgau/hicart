# hicart: for Claude, at the start of a session

Home Invader 64 is Nelson's N64 cartridge: an ECP5 FPGA, its design in
Amaranth, built with the open-source toolchain. It's a gift for his friend
Alex: it plays Alex's old Vines from an SD card sealed inside the cart, on
his PAL console as well as on NTSC ones.

## What's where

One level deep on purpose: each folder's own README (or its notes) has the
detail, so things can move without this going stale. If you move or add a
top-level folder, change this list in the same commit.

- `hardware/`: the boards, in KiCad.
- `gateware/`: the FPGA design (the Python package `hicart`) and its tests.
- `firmware/`: code for the soft cores (RISC-V).
- `software/`: code for the N64, its programs side by side, sharing one
  libdragon (Nelson's fork).
- `scripts/`: the bench.
- `docs/`: references and, once hi-player is here, the notes.
- `media/`: the sources of Alex's Vines.
- `roms/`: test ROMs, your own copies (not in git).

## Where the thinking is kept

hi-player, the Vine player, is being moved into this repo with its whole
history. Until it is, the plan and every decision are in hi-player's
`docs/NOTES.md`; its top entry, "The move into hicart, planned", has the
steps and where they stand. Once it's here, all of the notes are in
`docs/` (its README.md is the map): read the top of `docs/NOTES.md` before
changing anything.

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
- Refactors are proven unchanged (the same bytes, built before and after
  against the same toolchain) before anything else changes.
- What runs on the cart is checked by Nelson, on the bench.
- Never commit Alex's full media (or the egg's song).
- Commit messages say why. Simple and clear over clever.
