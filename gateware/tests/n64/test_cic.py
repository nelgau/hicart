import os
import pytest

from amaranth import *
from amaranth.lib import wiring
from amaranth.lib.wiring import In, Out, flipped
from amaranth.sim import *
from amaranth_soc import wishbone
from amaranth_soc.csr.wishbone import WishboneCSRBridge

from hicart.n64.cart import CICSignature
from hicart.n64.cic import CIC, CICDriver
from hicart.soc.wishbone import WishboneClassicDriver
from hicart.utils.sim import MultiProcessTestCase


CONTROL     = 0x0
RUN             = 1 << 0
REGION_PAL      = 1 << 1
REGION_FAILED   = 1 << 2


class DUT(wiring.Component):
    """The CIC, with its controls reached as the MCU reaches them."""

    def __init__(self, **kwargs):
        self.cic = CIC(clk_freq=40e6, **kwargs)
        self.bridge = WishboneCSRBridge(self.cic.csr_bus, data_width=32)
        super().__init__({
            "bus":      Out(CICSignature()),
            "reset":    In(1),
            "csr":      In(wishbone.Signature(addr_width=self.bridge.wb_bus.addr_width,
                                              data_width=32, granularity=8)),
        })

    def elaborate(self, platform):
        m = Module()
        m.submodules.cic = self.cic
        m.submodules.bridge = self.bridge
        wiring.connect(m, flipped(self.csr), self.bridge.wb_bus)
        wiring.connect(m, self.cic.bus, flipped(self.bus))
        m.d.comb += self.cic.console_reset.eq(self.reset)
        return m


@pytest.mark.skipif(
    not os.getenv('HICART_TEST_CIC', default=False),
    reason="the runtime is too long"
)
class CICTest(MultiProcessTestCase):

    def check_hello(self, control, expected):
        dut = DUT()
        driver = CICDriver(dut.bus, dut.reset)
        mcu = WishboneClassicDriver(dut.csr)

        async def testbench(ctx):
            await mcu.begin(ctx)
            await driver.begin(ctx)
            await mcu.write_once(ctx, CONTROL, control)

            assert await driver.receive_hello(ctx) == expected

        with self.simulate(dut) as sim:
            sim.add_clock(1.0 / 40e6, domain="sync")
            sim.add_testbench(testbench)

    def test_hello_ntsc(self):
        self.check_hello(RUN, expected=0x1)

    def test_hello_pal(self):
        self.check_hello(RUN | REGION_PAL, expected=0x5)

    def test_held_until_run(self):
        # Nothing drives the line, so every bit reads high.
        self.check_hello(REGION_PAL, expected=0xF)

    def test_region_failed(self):
        # The console refuses the region: it stops clocking after the hello.
        # A short timeout keeps the simulation short.
        dut = DUT(seed_timeout=0.2e-3)
        driver = CICDriver(dut.bus, dut.reset)
        mcu = WishboneClassicDriver(dut.csr)

        async def testbench(ctx):
            await mcu.begin(ctx)
            await driver.begin(ctx)
            await mcu.write_once(ctx, CONTROL, RUN | REGION_PAL)

            assert await driver.receive_hello(ctx) == 0x5

            await ctx.delay(0.3e-3)
            control = await mcu.read_once(ctx, CONTROL)
            assert control & REGION_FAILED

            # The MCU flips the region and clears the news in one write.
            await mcu.write_once(ctx, CONTROL, control ^ REGION_PAL)
            assert (await mcu.read_once(ctx, CONTROL)) & 0x7 == RUN

            # Still stalled, but the news was given once.
            await ctx.delay(0.3e-3)
            assert (await mcu.read_once(ctx, CONTROL)) & 0x7 == RUN

        with self.simulate(dut) as sim:
            sim.add_clock(1.0 / 40e6, domain="sync")
            sim.add_testbench(testbench)

    def test_reset(self):
        dut = DUT()
        driver = CICDriver(dut.bus, dut.reset)
        mcu = WishboneClassicDriver(dut.csr)

        async def testbench(ctx):
            await mcu.begin(ctx)
            await mcu.write_once(ctx, CONTROL, RUN)

            await driver.begin(ctx)

            hello1, seed1, checksum1 = await driver.receive_preamble(ctx)

            assert hello1 == 0x1
            assert seed1 == [0xB, 0xD, 0x3, 0x9, 0x3, 0xD]

            assert checksum1 == [
                0x9, 0x0, 0x4, 0x0, 0xA, 0xE, 0xC, 0xB,
                    0xF, 0xD, 0xA, 0xD, 0xB, 0x2, 0x6, 0x5]

            await driver.reset_device(ctx)

            hello2, seed2, checksum2 = await driver.receive_preamble(ctx)

            assert hello2 == 0x1
            assert seed2 == [0xB, 0xD, 0x3, 0x9, 0x3, 0xD]

            assert checksum2 == [
                0x9, 0x0, 0x4, 0x0, 0xA, 0xE, 0xC, 0xB,
                    0xF, 0xD, 0xA, 0xD, 0xB, 0x2, 0x6, 0x5]

        traces = [
            dut.bus.dclk,
            dut.bus.data.i,
            dut.bus.data.o,
            dut.bus.data.oe,
            dut.reset,
        ]

        with self.simulate(dut, traces=traces) as sim:
            sim.add_clock(1.0 / 40e6, domain="sync")
            sim.add_testbench(testbench)

    def test_output(self):
        dut = DUT()
        driver = CICDriver(dut.bus, dut.reset)
        mcu = WishboneClassicDriver(dut.csr)

        async def testbench(ctx):
            await mcu.begin(ctx)
            await mcu.write_once(ctx, CONTROL, RUN)

            hello, seed, checksum = await driver.receive_preamble(ctx)

            assert hello == 0x1
            assert seed == [0xB, 0xD, 0x3, 0x9, 0x3, 0xD]

            assert checksum == [
                    0x9, 0x0, 0x4, 0x0, 0xA, 0xE, 0xC, 0xB,
                        0xF, 0xD, 0xA, 0xD, 0xB, 0x2, 0x6, 0x5]

            # A good boot never raises the news.
            assert not (await mcu.read_once(ctx, CONTROL)) & REGION_FAILED

            await driver.send_initial_values(ctx, 0xA, 0x7)

            # Command 1
            await driver.send_command(ctx, CICDriver.Command.COMPARE)
            cmd1_in_bits = await driver.exchange_for_compare(ctx, [
                    0, 1, 1, 0, 1, 1, 0])
            assert cmd1_in_bits == [
                    1, 1, 1, 0, 1, 0, 1]

            # Command 2
            await driver.send_command(ctx, CICDriver.Command.COMPARE)
            cmd2_in_bits = await driver.exchange_for_compare(ctx, [
                    1, 1, 1, 1, 1, 0, 0, 0, 1, 0, 1, 0, 1, 1, 1])
            assert cmd2_in_bits == [
                    0, 1, 0, 0, 0, 1, 1, 0, 1, 0, 0, 1, 1, 1, 0]

        traces = [
            dut.bus.dclk,
            dut.bus.data.i,
            dut.bus.data.o,
            dut.bus.data.oe,
            dut.reset,
        ]

        with self.simulate(dut, traces=traces) as sim:
            sim.add_clock(1.0 / 40e6, domain="sync")
            sim.add_testbench(testbench)
