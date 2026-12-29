# An experiment, not part of the design: how much does a ring oscillator on
# the ECP5 wander? (PLAN, "a source of the seed that needs no EEPROM";
# experiments/trng/README.md.)
#
# A ring of inverters, one LUT4 each, oscillates at whatever speed its
# gates and wires allow, and that speed wanders with noise in the silicon.
# Count its cycles over a window timed by the board's crystal, and the count
# comes out a little different each window. How different is the question:
# whichever low bits of the count change at random are bits of entropy.
#
# Shown two ways, each window (2^22 ticks of 12 MHz, about 0.35 s, unless
# chosen: the second argument is the power of two):
#   the LEDs     the count's difference from the last window, its low 8 bits
#   the probes   C4: a strobe, toggling each window; C5, C6, C7, D4: the
#                difference's low 4 bits; D5: the ring divided by 2^16, so
#                its speed is (D5's frequency) x 65536
# The probes are the six the EEPROM's adapter passes through, so it runs on
# either dev board.
#
# Build, then send with the console off (nothing here answers the console):
#   cd gateware && uv run --locked python experiments/trng/ring_probe.py [STAGES [WINDOW_BITS]] [--pin X20/Y20] [--seed N]
#   make send-file FILE=gateware/experiments/trng/build/ring7-w22.bit
# and afterwards `make send` puts the cart's own bitstream back.

import os
import sys

# The toolchain is yowasp's, as for the cart's own build (src/hicart/
# platform/base.py), so it runs anywhere uv does, nothing else installed.
os.environ.setdefault("YOSYS", "yowasp-yosys")
os.environ.setdefault("NEXTPNR_ECP5", "yowasp-nextpnr-ecp5")
os.environ.setdefault("ECPPACK", "yowasp-ecppack")

from amaranth import *
from amaranth.build import *
from amaranth.lib.cdc import FFSynchronizer
from amaranth.vendor import LatticeECP5Platform


class ProbePlatform(LatticeECP5Platform):
    """The dev board, just the pins this needs (dev_a's and dev_b's are the
    same for these)."""

    device      = "LFE5U-12F"
    package     = "BG256"
    speed       = "6"
    default_clk = "clk12"
    connectors  = []
    resources   = [
        Resource("clk12", 0, Pins("J16", dir="i"), Clock(12e6), Attrs(IO_TYPE="LVCMOS33")),
        Resource("probes", 0, Pins("C4 C5 C6 C7 D4 D5", dir="o"), Attrs(IO_TYPE="LVCMOS33")),
        Resource("leds", 0, Pins("C16 B16 C15 B15 E15 C14 D14 E14", dir="o"), Attrs(IO_TYPE="LVCMOS33")),
    ]


class Ring(Elaboratable):
    """An odd number of inverters in a loop, each one LUT4 instanced by hand,
    so synthesis can't fold the chain away. nextpnr won't time a loop
    (--ignore-loops, below), and yosys names it: "Found an SCC: ring.inv..."."""

    # A tile's eight LUTs, in the order the ring takes them when pinned.
    SLOTS = ["SLICEA.K0", "SLICEA.K1", "SLICEB.K0", "SLICEB.K1",
             "SLICEC.K0", "SLICEC.K1", "SLICED.K0", "SLICED.K1"]

    def __init__(self, stages, tile=None):
        assert stages % 2 == 1, "a ring needs an odd number of inverters"
        assert tile is None or stages <= len(self.SLOTS), "a pinned ring fits in one tile"
        self.stages = stages
        self.tile = tile            # "X20/Y20": every inverter pinned there
        self.out = Signal()

    def elaborate(self, platform):
        m = Module()
        taps = [Signal(name=f"tap{i}", attrs={"keep": 1}) for i in range(self.stages)]
        for i in range(self.stages):
            # Z = not A: 1 wherever A, the LUT's lowest input, is 0. The table
            # is indexed by DCBA, so that's every even entry: 0x5555.
            # Pinned, the ring's wires are the same in every build
            # (README, "Placing the cells by hand"). No inverter feeds a
            # flop's data here (the last drives the counter's clock), so
            # none needs its flop pinned with it.
            pin = {"a_BEL": f"{self.tile}/{self.SLOTS[i]}"} if self.tile else {}
            m.submodules[f"inv{i}"] = Instance("LUT4",
                a_keep=1,
                **pin,
                p_INIT=C(0x5555, 16),
                i_A=taps[i], i_B=C(0, 1), i_C=C(0, 1), i_D=C(0, 1),
                o_Z=taps[(i + 1) % self.stages])
        m.d.comb += self.out.eq(taps[0])
        return m


class Oscg(Elaboratable):
    """The ECP5's own free-running oscillator (OSCG: about 310 MHz, divided
    by DIV), in place of the ring: no loop of ours, so nothing for the
    tools to forgive."""

    def __init__(self, div):
        self.div = div
        self.out = Signal()

    def elaborate(self, platform):
        m = Module()
        m.submodules.oscg = Instance("OSCG", p_DIV=self.div, o_OSC=self.out)
        return m


class RingProbe(Elaboratable):
    COUNT_BITS = 32

    def __init__(self, stages, window_bits, tile=None, oscg_div=None):
        self.stages = stages
        self.window_bits = window_bits      # a window is 2^this ticks of 12 MHz
        self.tile = tile
        self.oscg_div = oscg_div            # measure OSCG instead of a ring

    def elaborate(self, platform):
        m = Module()
        if self.oscg_div:
            m.submodules.ring = ring = Oscg(self.oscg_div)
        else:
            m.submodules.ring = ring = Ring(self.stages, self.tile)

        # The ring clocks a counter of its own cycles, kept in Gray code: one
        # bit changes a cycle, so the crystal's side can sample it whenever,
        # and get this count or the next, never a mix.
        m.domains.ring = ClockDomain("ring", reset_less=True)
        m.d.comb += ClockSignal("ring").eq(ring.out)
        count = Signal(self.COUNT_BITS)
        gray = Signal(self.COUNT_BITS)
        m.d.ring += [count.eq(count + 1), gray.eq((count + 1) ^ ((count + 1) >> 1))]

        # The crystal's side: the Gray count, synchronized, back to binary.
        gray_sync = Signal(self.COUNT_BITS)
        m.submodules.gray_cdc = FFSynchronizer(gray, gray_sync, o_domain="sync")
        binary = Signal(self.COUNT_BITS)
        for i in reversed(range(self.COUNT_BITS)):
            higher = binary[i + 1] if i + 1 < self.COUNT_BITS else 0
            m.d.comb += binary[i].eq(gray_sync[i] ^ higher)

        # Each window: how many cycles since the last one.
        window = Signal(self.window_bits)
        last = Signal(self.COUNT_BITS)
        diff = Signal(self.COUNT_BITS)
        strobe = Signal()
        m.d.sync += window.eq(window + 1)
        with m.If(window == 0):
            m.d.sync += [
                diff.eq(binary - last),
                last.eq(binary),
                strobe.eq(~strobe),
            ]

        probes = platform.request("probes", 0)
        leds = platform.request("leds", 0)
        m.d.comb += [
            probes.o[0].eq(strobe),
            probes.o[1:5].eq(diff[0:4]),
            probes.o[5].eq(count[15]),      # the ring / 2^16 (its own domain)
            leds.o.eq(diff[0:8]),
        ]
        return m


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="A ring oscillator, measured (README.md).")
    parser.add_argument("stages", nargs="?", type=int, default=7)
    parser.add_argument("window_bits", nargs="?", type=int, default=22,
        help="a window is 2^this ticks of the 12 MHz crystal")
    parser.add_argument("--pin", metavar="X20/Y20",
        help="pin every inverter in this tile")
    parser.add_argument("--oscg", type=int, metavar="DIV",
        help="measure the ECP5's own oscillator (OSCG, ~310 MHz / DIV) instead of a ring")
    parser.add_argument("--seed", type=int,
        help="nextpnr's seed: what it places on its own lands elsewhere")
    args = parser.parse_args()

    name = (f"oscg{args.oscg}" if args.oscg else f"ring{args.stages}") + f"-w{args.window_bits}"
    if args.pin:
        name += "-pin" + args.pin.replace("/", "")
    if args.seed is not None:
        name += f"-s{args.seed}"
    print(f"{name}: {args.stages} stages, windows of 2^{args.window_bits} ticks "
          f"({(1 << args.window_bits) / 12e6 * 1e3:.3f} ms)"
          f"{', pinned at ' + args.pin if args.pin else ''}: experiments/trng/build/{name}.bit")
    # A ring's loop can't be timed; everything else still is. OSCG has no
    # loop of ours, so its build keeps every check.
    nextpnr_opts = "" if args.oscg else "--ignore-loops"
    if args.seed is not None:
        nextpnr_opts += f" --seed {args.seed}"
    ProbePlatform().build(RingProbe(args.stages, args.window_bits, args.pin, args.oscg), name=name,
        build_dir="experiments/trng/build", do_program=False, nextpnr_opts=nextpnr_opts)
