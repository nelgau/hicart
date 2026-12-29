# A ring oscillator on the ECP5, measured

An experiment toward a seed that needs no EEPROM (PLAN, "a source of the
seed that needs no EEPROM"), and as much a way to learn what yosys and
nextpnr do with a loop made on purpose. Not part of the design.

`ring_probe.py` builds a bitstream of its own for the dev board: a ring of
inverters, one hand-instanced LUT4 each, clocking a counter of its own
cycles; each window of the crystal (about 0.35 s) shows how many cycles
there were since the last. The low bits of that difference that change at
random are bits of entropy. See the file's head for the pins and LEDs.

    cd gateware && uv run --locked python experiments/trng/ring_probe.py [STAGES]
    make send-file FILE=gateware/experiments/trng/build/ring_probe.bit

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
