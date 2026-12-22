from amaranth import *
from amaranth.lib import wiring
from amaranth.lib.wiring import In, Out

from hicart.controller.ft245 import FT245Controller
from hicart.utils.sim import MultiProcessTestCase


CLK_FREQ = 80e6


class DUT(wiring.Component):
    """The controller behind two flip-flops on each line from the chip,
    as FT245PHY puts them, with the chip's own pins outside."""

    rd:     Out(1)
    wr:     Out(1)
    d_o:    Out(8)
    d_oe:   Out(1)
    d_i:    In(8)
    rxf:    In(1, init=1)
    txe:    In(1, init=1)

    def __init__(self):
        super().__init__()
        self.ctrl = FT245Controller(clk_freq=CLK_FREQ)

    def elaborate(self, platform):
        m = Module()
        m.submodules.ctrl = ctrl = self.ctrl

        for pin, inside, init in ((self.d_i, ctrl.bus.d.i, 0),
                                  (self.rxf, ctrl.bus.rxf, 1),
                                  (self.txe, ctrl.bus.txe, 1)):
            stages = [Signal.like(pin, init=init) for _ in range(FT245Controller.SYNC_STAGES)]
            for i, o in zip((pin, *stages), stages):
                m.d.sync += o.eq(i)
            m.d.comb += inside.eq(stages[-1])

        m.d.comb += [
            self.rd     .eq(ctrl.bus.rd),
            self.wr     .eq(ctrl.bus.wr),
            self.d_o    .eq(ctrl.bus.d.o),
            self.d_oe   .eq(ctrl.bus.d.oe),
        ]

        return m


class FT2232HModel:
    """The chip, in steps of a nanosecond, by the datasheet's table 4.2
    (FT2232H datasheet, version 2.6, section 4.5). It answers at the
    slowest the table allows (t1, t3, t6 at their maximum, RXF# and TXE#
    high for t2 and t7), and fails on any time the controller breaks."""

    T1_RD_INACTIVE_TO_RXF   = 14    # ns, max
    T2_RXF_INACTIVE         = 49    # ns, min
    T3_RD_TO_DATA           = 14    # ns, max
    T4_RD_PULSE             = 30    # ns, min
    T6_WR_TO_TXE            = 14    # ns, max
    T7_TXE_INACTIVE         = 49    # ns, min
    T8_DATA_SETUP           = 5     # ns, min
    T9_DATA_HOLD            = 5     # ns, min
    T10_WR_PULSE            = 30    # ns, min

    def __init__(self, dut, *, to_fpga=(), receive_room=True):
        self.dut = dut
        self.to_fpga = list(to_fpga)
        self.from_fpga = []
        self.receive_room = receive_room

    async def run(self, ctx):
        dut = self.dut

        rd_low_ns = None        # how long RD# has been low
        rxf_high_ns = None      # how long since RD# rose, then since RXF# rose
        wr_low_ns = None
        txe_high_ns = None      # how long since WR# fell
        hold_ns = None          # how long since WR# rose, while checking t9
        held = None             # (d_oe, d_o) when WR# rose
        stable_ns = 0           # how long the driven data has been unchanged
        last_data = None
        last_rd, last_wr = 1, 1

        ctx.set(dut.rxf, 0 if self.to_fpga else 1)
        ctx.set(dut.txe, 0 if self.receive_room else 1)

        while True:
            await ctx.delay(1e-9)

            rd, wr = ctx.get(dut.rd), ctx.get(dut.wr)
            data = (ctx.get(dut.d_oe), ctx.get(dut.d_o))

            stable_ns = stable_ns + 1 if data == last_data else 0
            before = last_data      # the data a nanosecond ago
            last_data = data

            # Read: the chip's byte to us.

            if last_rd and not rd:
                assert ctx.get(dut.rxf) == 0, "RD# fell while RXF# was high (t5)"
                rd_low_ns = 0
            if rd_low_ns is not None and not rd:
                rd_low_ns += 1
                if rd_low_ns == self.T3_RD_TO_DATA:
                    ctx.set(dut.d_i, self.to_fpga[0])
            if not last_rd and rd:
                assert rd_low_ns >= self.T4_RD_PULSE, \
                    f"RD# low for {rd_low_ns} ns, under t4's {self.T4_RD_PULSE}"
                rd_low_ns = None
                rxf_high_ns = 0
            if rxf_high_ns is not None:
                rxf_high_ns += 1
                if rxf_high_ns == self.T1_RD_INACTIVE_TO_RXF:
                    ctx.set(dut.rxf, 1)
                    ctx.set(dut.d_i, 0)
                    self.to_fpga.pop(0)
                if rxf_high_ns == self.T1_RD_INACTIVE_TO_RXF + self.T2_RXF_INACTIVE:
                    if self.to_fpga:
                        ctx.set(dut.rxf, 0)
                    rxf_high_ns = None

            # Write: our byte to the chip.

            if last_wr and not wr:
                assert ctx.get(dut.txe) == 0, "WR# fell while TXE# was high (t11)"
                assert data[0] == 1, "WR# fell with the data not driven"
                assert stable_ns >= self.T8_DATA_SETUP, \
                    f"data set up {stable_ns} ns before WR#, under t8's {self.T8_DATA_SETUP}"
                self.from_fpga.append(data[1])
                wr_low_ns = 0
                txe_high_ns = 0
            if txe_high_ns is not None:
                txe_high_ns += 1
                if txe_high_ns == self.T6_WR_TO_TXE:
                    ctx.set(dut.txe, 1)
            if wr_low_ns is not None and not wr:
                wr_low_ns += 1
            if not last_wr and wr:
                assert wr_low_ns >= self.T10_WR_PULSE, \
                    f"WR# low for {wr_low_ns} ns, under t10's {self.T10_WR_PULSE}"
                wr_low_ns = None
                hold_ns = 0
                held = before       # what was on the bus as WR# rose
            if hold_ns is not None:
                if hold_ns < self.T9_DATA_HOLD:
                    assert data == held, \
                        f"data let go {hold_ns} ns after WR# rose, under t9's {self.T9_DATA_HOLD}"
                hold_ns += 1
                if hold_ns == self.T7_TXE_INACTIVE:
                    if self.receive_room:
                        ctx.set(dut.txe, 0)
                    txe_high_ns = None
                    hold_ns = None

            last_rd, last_wr = rd, wr


class FT245ControllerTest(MultiProcessTestCase):

    def test_timings_at_80_mhz(self):
        # Worked out from the datasheet's table and the PHY's two stages.
        ctrl = FT245Controller(clk_freq=80e6)
        self.assertEqual(ctrl.rd_pulse, 4)      # t3 14 ns + 2 stages; t4 30 ns
        self.assertEqual(ctrl.rd_wait, 4)       # t1 14 ns + 2 stages
        self.assertEqual(ctrl.wr_setup, 1)      # t8 5 ns
        self.assertEqual(ctrl.wr_pulse, 4)      # t6 14 ns + 2 stages; t10 30 ns
        self.assertEqual(ctrl.wr_hold, 1)       # t9 5 ns

    def test_read(self):
        dut = DUT()
        sent = [0x12, 0xA9, 0x00, 0xFF]
        model = FT2232HModel(dut, to_fpga=sent, receive_room=False)
        received = []

        async def testbench(ctx):
            ctx.set(dut.ctrl.rx.ready, 1)
            while len(received) < len(sent):
                await ctx.tick()
                if ctx.get(dut.ctrl.rx.valid):
                    received.append(ctx.get(dut.ctrl.rx.payload))
            self.assertEqual(received, sent)

        with self.simulate(dut) as sim:
            sim.add_clock(1 / CLK_FREQ, domain="sync")
            sim.add_testbench(model.run, background=True)
            sim.add_testbench(testbench)

    def test_write(self):
        dut = DUT()
        sent = [0xBB, 0x01, 0x80, 0xFF]
        model = FT2232HModel(dut)

        async def testbench(ctx):
            for byte in sent:
                ctx.set(dut.ctrl.tx.payload, byte)
                ctx.set(dut.ctrl.tx.valid, 1)
                await ctx.tick().until(dut.ctrl.tx.ready)
            ctx.set(dut.ctrl.tx.valid, 0)
            # Long enough for the last byte to go out.
            await ctx.tick().repeat(64)
            self.assertEqual(model.from_fpga, sent)

        with self.simulate(dut) as sim:
            sim.add_clock(1 / CLK_FREQ, domain="sync")
            sim.add_testbench(model.run, background=True)
            sim.add_testbench(testbench)

    def test_both_ways(self):
        dut = DUT()
        down = [0x10, 0x20, 0x30]
        up = [0xA1, 0xB2, 0xC3]
        model = FT2232HModel(dut, to_fpga=down)
        received = []

        async def receiver(ctx):
            ctx.set(dut.ctrl.rx.ready, 1)
            while True:
                await ctx.tick()
                if ctx.get(dut.ctrl.rx.valid):
                    received.append(ctx.get(dut.ctrl.rx.payload))

        async def testbench(ctx):
            for byte in up:
                ctx.set(dut.ctrl.tx.payload, byte)
                ctx.set(dut.ctrl.tx.valid, 1)
                await ctx.tick().until(dut.ctrl.tx.ready)
            ctx.set(dut.ctrl.tx.valid, 0)
            await ctx.tick().repeat(128)
            self.assertEqual(model.from_fpga, up)
            self.assertEqual(received, down)

        with self.simulate(dut) as sim:
            sim.add_clock(1 / CLK_FREQ, domain="sync")
            sim.add_testbench(model.run, background=True)
            sim.add_testbench(receiver, background=True)
            sim.add_testbench(testbench)
