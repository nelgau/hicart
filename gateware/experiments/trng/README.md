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
