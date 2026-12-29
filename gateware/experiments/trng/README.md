# A ring oscillator on the ECP5, measured

An experiment toward a seed that needs no EEPROM (PLAN, "a source of the
seed that needs no EEPROM"), and as much a way to learn what yosys and
nextpnr do with a loop made on purpose. Not part of the design.

`ring_probe.py` builds a bitstream of its own for the dev board: a ring of
inverters, one hand-instanced LUT4 each, clocking a counter of its own
cycles; each window of the crystal (about 0.35 s) shows how many cycles
there were since the last. The low bits of that difference that change at
random are bits of entropy. See the file's head for the pins and LEDs.

    cd gateware && uv run --locked python experiments/trng/ring_probe.py [STAGES [WINDOW_BITS]]
    make send-file FILE=gateware/experiments/trng/build/ring7-w22.bit

(7 stages and windows of 2^22 ticks, 0.35 s, unless chosen; ring7-1 below
was built as `ring_probe.bit`, the same as ring7-w22.)

Console off: nothing in it answers the console. `make send` afterwards puts
the cart's own bitstream back (it's only in the FPGA's RAM).

## What the tools did (2026-12-29)

- *yosys* kept the loop: the LUT4s are instanced, and kept. Its own loop
  check names it: `Found an SCC: ring.inv6 ... ring.inv0`.
- *nextpnr* places and routes it, but stops at timing analysis by default
  ("Timing analysis failed due to combinational loops"); with
  `--ignore-loops` it builds, and still times everything else.
- *No latch to break the loop.* neoTRNG puts a latch in each stage, which
  also stops the ring when it's not wanted; yosys maps a latch on the ECP5
  to a LUT feeding itself (`lattice/latches_map.v`), another loop, and
  Project Trellis's database has no latch mode for a slice's flops, so
  nextpnr can't make one. So for the real thing: `--ignore-loops`, and a
  check of yosys's loops instead, failing the build on any loop that
  isn't the ring's own cells.
- nextpnr put the ring's output on a global clock net, since it clocks
  the counter, and says the counter keeps up to about 208 MHz.

## What we measured: ring7-1 (2026-12-29, the dev board, room temperature)

Seven stages; a Logic 2 capture of the probes at 250 MS/s for 242 s
(Nelson's `~/Claude/trng/ring7-1.csv`, 50 MB, not in git), read with
`analyze_capture.py` and `analyze_wander.py`.

- *The ring runs at 229.3 MHz*, past the 208 MHz nextpnr promises the
  counter (its worst case: slow silicon, hot, low voltage). D5's periods
  show no sign of lost counts: a carry lost at bit 12 or above would move
  a period by 18 us or more, and they stay within about 0.2 us of the mean.
  A real design wouldn't count at the ring's speed anyway.
- *The low four bits are as good as fair coins* over 693 windows: each bit
  0 or 1 about half the time, flipping about half the time, the 16 values
  even (chi-square 8.3, where 25 would be suspicious), no correlation from
  one window to the next (-0.019). The count wanders by hundreds of cycles
  a window; the LEDs' top bits flicker too.
- *Most of the wander is slow.* Over 65,536 cycles (286 us) the period
  varies by 41 ns; but neighboring periods move together (correlation 0.69
  at the next, 0.41 a hundred later), and the wander of a run of periods
  grows almost in proportion to its length, not its square root: drift and
  flicker noise, mostly, not independent jitter each cycle. No tones: the
  spectrum rises toward the lowest frequencies, with no lines from USB or
  a regulator.
- *So:* plenty of physical randomness for a seed, which only needs to
  differ from launch to launch. Not a cryptographic generator, and not
  claimed to be. For a short collection at boot, what counts is the fast,
  independent part: roughly 23 ns per 65,536 cycles by the correlation,
  enough for a few good bits a millisecond, to be measured before relied on.

## Shorter windows: ring7-w14 and ring7-w12 (2026-12-29)

60 s each at 250 MS/s. The low four bits stay fair coins even in a third
of a millisecond, with nothing passed from one window to the next:

| window  | ring      | windows | each bit 1 | what one window tells of the next |
|---------|-----------|---------|------------|-----------------------------------|
| 0.35 s  | 229.3 MHz | 693     | 0.49-0.51  | nothing measurable                |
| 1.4 ms  | 217.9 MHz | 45,469  | 0.50-0.51  | 0.003 bits (chance: 0.004)        |
| 0.34 ms | 243.1 MHz | 180,900 | 0.50       | 0.0009 bits (chance: 0.0009)      |

In 0.34 ms the ring makes about 82,950 cycles; without noise the count
would only ever be one of two neighbors, two values of the low bits, not
all sixteen evenly. So 32 bits want eight windows: under 3 ms at boot.

The same design ran at 218, 229 and 243 MHz, placed three ways by
nextpnr: a ring's speed is its placement's, not its design's.

## Placing the cells by hand (2026-12-29)

nextpnr takes a `BEL` attribute on a cell (in Amaranth, `a_BEL=` on the
`Instance`), in the form it reports placements in: `X20/Y20/SLICEA.K0`
for a LUT (column, row, slice A-D, LUT 0 or 1), `.FF0`/`.FF1` for a
flop. Found with `pin_try.py`, which edits the placement into the
synthesized netlist and runs nextpnr on it, seconds a try:

- Any of the inverters pins anywhere, except the last: its output feeds
  the sampling flop, and nextpnr's packer welds a LUT to the flop it
  feeds, into one slice, before placing. Pinning the LUT alone crashes
  it (yowasp's WebAssembly nextpnr loses the message: just "thrown Wasm
  exception"). Pin both, in the same slice's matching halves (K0 with
  FF0, K1 with FF1), and it places.
- So the whole ring, in one tile: inv0 `X20/Y20/SLICEA.K0`, inv1
  `X20/Y20/SLICEA.K1`, inv2 `X20/Y20/SLICEB.K0` with the flop at
  `X20/Y20/SLICEB.FF0`.

## Pinned: ring7-w14-pinX20Y20, seeds 1-3 (2026-12-29)

The same 7-stage ring pinned in tile X20/Y20 (`--pin X20/Y20`), built
with nextpnr seeds 1, 2 and 3: the inverters land where pinned in all
three, while what nextpnr places itself moves far (the counter near
column 38, 60 and 25). About 12 s captured each:

| build  | ring        | within a capture |
|--------|-------------|------------------|
| seed 1 | 247.451 MHz | std 0.044 MHz    |
| seed 2 | 247.449 MHz | std 0.046 MHz    |
| seed 3 | 247.479 MHz | std 0.042 MHz    |

Unpinned, three builds spread over 25 MHz (218-243); pinned, 0.03 MHz,
no more than the ring wanders within one capture: the placement is what
set the speed. Packed in one tile, its wires as short as they come, it's
faster than any unpinned build, past the 211-219 MHz nextpnr promises
the counter here, so a real design shouldn't count at the ring's speed.
The low bits stayed fair (each bit 1 between 0.494 and 0.514 of ~9,000
windows; nothing carried from one window to the next).

## The ECP5's own oscillator: oscg2-w14 (2026-12-29)

A ring needs `--ignore-loops`, a check turned off for the whole design,
which Nelson didn't want to rely on. The ECP5 has a free-running
oscillator of its own, OSCG (about 310 MHz divided by DIV), not locked to
the crystal, supported by yosys, Trellis and nextpnr. `--oscg 2` measures
it the same way; its build keeps every check (yosys: 0 SCCs; nextpnr
times the counter against OSCG's 155 MHz, and it makes 224).

124 s at 250 MS/s:

- *It runs at 155.51 MHz*, 310/2 as the datasheet says.
- *It wanders more than the ring:* 186 ns over 65,536 cycles (the pinned
  ring: 41-49 ns), about three times as much for its period. Most of it
  slow (correlation 0.86 with the next period), but the fast part, by the
  same estimate as the ring's, is about 70 ns, three times the ring's 23.
- *The low four bits are fair* over 90,743 windows of 1.4 ms: each bit 1
  between 0.499 and 0.502, the values even (chi-square 11.4), nothing
  carried from one window to the next (+0.001).

So the seed's source is OSCG: as much randomness as a ring, and more,
with no loop of ours, nothing pinned and every check left on. There's
only one on the chip, so no XOR of independent oscillators; for a seed
that need only differ each launch, it isn't needed. The ring stays here
as how we got there.
