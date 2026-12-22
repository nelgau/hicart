from amaranth import *
from amaranth.lib import wiring

from hicart.controller.ft245 import FT245Controller, SimFT245PHY
from hicart.utils.sim import MultiProcessTestCase


CLK_FREQ = 80e6

# The FT2232H's asynchronous FIFO timings (its datasheet, version 2.6,
# section 4.5, table 4.2), by their numbers there.
T1_RD_INACTIVE_TO_RXF   = 14e-9     # max
T2_RXF_INACTIVE         = 49e-9     # min
T3_RD_TO_DATA           = 14e-9     # max
T4_RD_PULSE             = 30e-9     # min
T6_WR_TO_TXE            = 14e-9     # max
T7_TXE_INACTIVE         = 49e-9     # min
T8_DATA_SETUP           = 5e-9      # min
T9_DATA_HOLD            = 5e-9      # min
T10_WR_PULSE            = 30e-9     # min


class Bench(Elaboratable):
    """The controller and its PHY, connected as in the top."""

    def __init__(self):
        self.ctrl = FT245Controller(clk_freq=CLK_FREQ)
        self.phy = SimFT245PHY()
        self.chip = self.phy.port

    def elaborate(self, platform):
        m = Module()
        m.submodules.ctrl = self.ctrl
        m.submodules.phy = self.phy
        wiring.connect(m, self.ctrl.bus, self.phy.bus)
        return m


class FT2232H:
    """The chip, as table 4.2 draws it. It answers at the slowest the
    table allows, and fails the test on any time the controller breaks."""

    def __init__(self, chip, *, to_fpga=()):
        self.chip = chip
        self.to_fpga = list(to_fpga)
        self.from_fpga = []

    async def sends(self, ctx):
        """The read cycle: a byte from the chip to the FPGA."""
        chip = self.chip
        ctx.set(chip.rxf, 1)

        for byte in self.to_fpga:
            ctx.set(chip.rxf, 0)                    # a byte waiting

            await ctx.negedge(chip.rd)              # the FPGA asks for it
            await ctx.delay(T3_RD_TO_DATA)          # the data, at its latest
            ctx.set(chip.d.i, byte)
            await ctx.delay(T4_RD_PULSE - T3_RD_TO_DATA)
            assert ctx.get(chip.rd) == 0, "RD# shorter than t4"

            await ctx.posedge(chip.rd)
            await ctx.delay(T1_RD_INACTIVE_TO_RXF)  # RXF# rises, at its latest
            ctx.set(chip.rxf, 1)
            ctx.set(chip.d.i, 0)
            await ctx.delay(T2_RXF_INACTIVE)        # and stays up for t2

    async def receives(self, ctx):
        """The write cycle: a byte from the FPGA to the chip."""
        chip = self.chip

        while True:
            ctx.set(chip.txe, 0)                    # room for a byte

            await ctx.posedge(chip.d.oe)            # the FPGA puts its data out
            await ctx.delay(T8_DATA_SETUP)
            assert ctx.get(chip.wr) == 1, "WR# fell before t8's setup"

            await ctx.negedge(chip.wr)              # and writes it
            byte = ctx.get(chip.d.o)
            self.from_fpga.append(byte)
            await ctx.delay(T6_WR_TO_TXE)           # TXE# rises, at its latest
            ctx.set(chip.txe, 1)
            await ctx.delay(T10_WR_PULSE - T6_WR_TO_TXE)
            assert ctx.get(chip.wr) == 0, "WR# shorter than t10"

            await ctx.posedge(chip.wr)
            await ctx.delay(T9_DATA_HOLD)
            assert ctx.get(chip.d.oe) == 1 and ctx.get(chip.d.o) == byte, \
                "the data let go before t9's hold"
            await ctx.delay(T7_TXE_INACTIVE - T9_DATA_HOLD)  # TXE# stays up for t7

    async def rd_only_when_rxf_low(self, ctx):
        """t5: RD# falls only while RXF# says there's a byte."""
        while True:
            await ctx.negedge(self.chip.rd)
            assert ctx.get(self.chip.rxf) == 0, "RD# fell while RXF# was high (t5)"

    async def wr_only_when_txe_low(self, ctx):
        """t11: WR# falls only while TXE# says there's room."""
        while True:
            await ctx.negedge(self.chip.wr)
            assert ctx.get(self.chip.txe) == 0, "WR# fell while TXE# was high (t11)"


class FT245ControllerTest(MultiProcessTestCase):

    def test_timings_at_80_mhz(self):
        # Worked out from table 4.2 and the PHY's two stages.
        ctrl = FT245Controller(clk_freq=80e6)
        self.assertEqual(ctrl.rd_pulse, 4)      # t3 14 ns + 2 stages; t4 30 ns
        self.assertEqual(ctrl.rd_wait, 4)       # t1 14 ns + 2 stages
        self.assertEqual(ctrl.wr_setup, 1)      # t8 5 ns
        self.assertEqual(ctrl.wr_pulse, 4)      # t6 14 ns + 2 stages; t10 30 ns
        self.assertEqual(ctrl.wr_hold, 1)       # t9 5 ns

    def simulate_with_chip(self, bench, chip, testbench):
        with self.simulate(bench) as sim:
            sim.add_clock(1 / CLK_FREQ, domain="sync")
            sim.add_testbench(chip.sends, background=True)
            sim.add_testbench(chip.receives, background=True)
            sim.add_testbench(chip.rd_only_when_rxf_low, background=True)
            sim.add_testbench(chip.wr_only_when_txe_low, background=True)
            sim.add_testbench(testbench)

    def test_read(self):
        bench = Bench()
        sent = [0x12, 0xA9, 0x00, 0xFF]
        chip = FT2232H(bench.chip, to_fpga=sent)

        async def testbench(ctx):
            received = []
            ctx.set(bench.ctrl.rx.ready, 1)
            while len(received) < len(sent):
                await ctx.tick()
                if ctx.get(bench.ctrl.rx.valid):
                    received.append(ctx.get(bench.ctrl.rx.payload))
            self.assertEqual(received, sent)

        self.simulate_with_chip(bench, chip, testbench)

    def test_write(self):
        bench = Bench()
        sent = [0xBB, 0x01, 0x80, 0xFF]
        chip = FT2232H(bench.chip)

        async def testbench(ctx):
            for byte in sent:
                ctx.set(bench.ctrl.tx.payload, byte)
                ctx.set(bench.ctrl.tx.valid, 1)
                await ctx.tick().until(bench.ctrl.tx.ready)
            ctx.set(bench.ctrl.tx.valid, 0)
            await ctx.tick().repeat(64)             # for the last to go out
            self.assertEqual(chip.from_fpga, sent)

        self.simulate_with_chip(bench, chip, testbench)

    def test_both_ways(self):
        bench = Bench()
        down = [0x10, 0x20, 0x30]
        up = [0xA1, 0xB2, 0xC3]
        chip = FT2232H(bench.chip, to_fpga=down)
        received = []

        async def collector(ctx):
            ctx.set(bench.ctrl.rx.ready, 1)
            while True:
                await ctx.tick()
                if ctx.get(bench.ctrl.rx.valid):
                    received.append(ctx.get(bench.ctrl.rx.payload))

        async def testbench(ctx):
            for byte in up:
                ctx.set(bench.ctrl.tx.payload, byte)
                ctx.set(bench.ctrl.tx.valid, 1)
                await ctx.tick().until(bench.ctrl.tx.ready)
            ctx.set(bench.ctrl.tx.valid, 0)
            await ctx.tick().repeat(128)            # for both sides to finish
            self.assertEqual(chip.from_fpga, up)
            self.assertEqual(received, down)

        with self.simulate(bench) as sim:
            sim.add_clock(1 / CLK_FREQ, domain="sync")
            sim.add_testbench(chip.sends, background=True)
            sim.add_testbench(chip.receives, background=True)
            sim.add_testbench(chip.rd_only_when_rxf_low, background=True)
            sim.add_testbench(chip.wr_only_when_txe_low, background=True)
            sim.add_testbench(collector, background=True)
            sim.add_testbench(testbench)
