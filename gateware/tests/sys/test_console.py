from amaranth import *
from amaranth.lib import wiring
from amaranth.lib.wiring import In, flipped
from amaranth_soc import wishbone
from amaranth_soc.csr.wishbone import WishboneCSRBridge

from hicart.soc.wishbone import WishboneClassicDriver
from hicart.sys.console import ConsolePeripheral
from hicart.utils.sim import MultiProcessTestCase


class ConsolePeripheralTest(MultiProcessTestCase):

    class DUT(wiring.Component):
        def __init__(self):
            self.console = ConsolePeripheral()
            self.bridge = WishboneCSRBridge(self.console.csr_bus, data_width=32)
            super().__init__({
                "bus": In(wishbone.Signature(addr_width=self.bridge.wb_bus.addr_width,
                                             data_width=32, granularity=8)),
            })

        def elaborate(self, platform):
            m = Module()
            m.submodules.console = self.console
            m.submodules.bridge = self.bridge
            wiring.connect(m, flipped(self.bus), self.bridge.wb_bus)
            return m

    def test_reset_is_visible(self):
        dut = self.DUT()
        driver = WishboneClassicDriver(dut.bus)

        async def testbench(ctx):
            await driver.begin(ctx)

            ctx.set(dut.console.reset, 1)
            assert (await driver.read_once(ctx, 0x0)) & 0x1 == 1

            ctx.set(dut.console.reset, 0)
            assert (await driver.read_once(ctx, 0x0)) & 0x1 == 0

        with self.simulate(dut) as sim:
            sim.add_clock(1.0 / 40e6)
            sim.add_testbench(testbench)
