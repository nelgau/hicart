# hi-player: for Claude, at the start of a session

hi-player is Nelson's N64 Vine player for his Home Invader cart: Alex's
Vines, from the source media to the cart in three steps (the top
`Makefile`, and docs/DESIGN.md's "The repo's shape").

## Where the thinking is kept

Everything we've decided, and why, is in `docs/` (its README.md is the
map):

- `docs/NOTES.md`: the working log, newest decisions near the top. Read
  the top of it before changing anything.
- `docs/DESIGN.md`: the player's design. Code comments cite it by name and
  section ("DESIGN.md, 'The crash cut'"): look there.
- `docs/GIFT-BOARD.md`: the board Alex gets.

When this file, NOTES or a comment says "NOTES" or "DESIGN", it means
those files in `docs/`.

## Your workspace

The cloud workspace can be replaced, and loses the toolchain and ares when
it is. If `$N64_INST/bin/mips64-elf-gcc` or ares isn't there, put them back:

    software/player/scripts/workspace-setup.sh   (skips what's done; ares takes a while)
    export N64_INST=/opt/libdragon ARES=$HOME/ares148/build/ares

Then the checks run here as on Nelson's Mac: `make verify`,
`make verify-smoke`, `make verify-full`. Never two verify runs at once;
kill a stray Xvfb by its PID, never `pkill -f` (it can kill your own
shell). The ares here draws nothing: what draws is checked by Nelson's
eyes.

## How we work (Nelson's, standing)

- Commit and push to feature branches; merge only on Nelson's word,
  fast-forward.
- Baselines (`software/player/tests/baselines/`) change only with Nelson's OK,
  after looking at what changed.
- Refactors are proven unchanged (same bytes with `make verify BASE=<ref>`,
  the frame hash) before anything else changes.
- Never commit the egg's song (or any of `media/full/`).
- Commit messages say why. Simple and clear over clever.
