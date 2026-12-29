from amaranth import *
from amaranth.lib import wiring
from amaranth.lib.wiring import In, flipped
from amaranth_soc import wishbone
from amaranth_soc.csr.wishbone import WishboneCSRBridge

from hicart.soc.wishbone import WishboneClassicDriver
from hicart.sys.entropy import EntropyPeripheral
from hicart.utils.sim import MultiProcessTestCase


# Word addresses on the 32-bit bus.
CONTROL, DATA = range(2)

RUN = 1 << 0
FRESH = 1 << 7
NIBBLE = 0xF

# The MCU's clock, and a stand-in for OSCG: the simulator can't run the
# ECP5's oscillator, and a steady clock can't wander, so these tests check
# the counting, the windows and the register; whether the bits are random
# is the bench's (gateware/experiments/trng/README.md).
SYS_FREQ = 40e6
OSC_FREQ = 155.5e6

# Short windows, so the test is quick: 2^6 ticks of the MCU's clock, in
# which the stand-in makes 64 * 155.5 / 40 = 248.8 cycles: 248 or 249.
WINDOW_BITS = 6
NIBBLES = {248 % 16, 249 % 16}


class DUT(wiring.Component):
    def __init__(self):
        self.entropy = EntropyPeripheral(window_bits=WINDOW_BITS)
        self.bridge = WishboneCSRBridge(self.entropy.csr_bus, data_width=32)
        super().__init__({
            "bus": In(wishbone.Signature(addr_width=self.bridge.wb_bus.addr_width,
                                         data_width=32, granularity=8)),
        })

    def elaborate(self, platform):
        m = Module()
        m.domains.osc = ClockDomain("osc", reset_less=True)
        m.submodules.entropy = self.entropy
        m.submodules.bridge = self.bridge
        wiring.connect(m, flipped(self.bus), self.bridge.wb_bus)
        return m


async def wait_for_fresh(ctx, mcu, timeout=400):
    """Polls data until a window brings a nibble; returns it, and the polls."""
    for polls in range(timeout):
        data = await mcu.read_once(ctx, DATA)
        if data & FRESH:
            return data & NIBBLE, polls
    raise AssertionError("no fresh nibble")


class EntropyPeripheralTest(MultiProcessTestCase):

    def simulate_dut(self, testbench):
        dut = DUT()
        mcu = WishboneClassicDriver(dut.bus)
        with self.simulate(dut) as sim:
            sim.add_clock(1.0 / SYS_FREQ)
            sim.add_clock(1.0 / OSC_FREQ, domain="osc")
            async def bench(ctx):
                await testbench(ctx, mcu)
            sim.add_testbench(bench)

    def test_still_until_run(self):
        async def testbench(ctx, mcu):
            await mcu.begin(ctx)
            assert await mcu.read_once(ctx, CONTROL) == 0
            # Several windows, and nothing.
            for _ in range(200):
                assert not (await mcu.read_once(ctx, DATA)) & FRESH

        self.simulate_dut(testbench)

    def test_windows(self):
        async def testbench(ctx, mcu):
            await mcu.begin(ctx)
            await mcu.write_once(ctx, CONTROL, RUN)
            assert await mcu.read_once(ctx, CONTROL) == RUN

            # The first window is thrown away (run was set partway through
            # it), so the first nibble takes more than one window to come.
            nibble, polls = await wait_for_fresh(ctx, mcu)
            assert nibble in NIBBLES

            # Then one a window, each the cycles counted in it, low 4 bits.
            for _ in range(5):
                nibble, _ = await wait_for_fresh(ctx, mcu)
                assert nibble in NIBBLES

        self.simulate_dut(testbench)

    def test_reading_takes_it(self):
        async def testbench(ctx, mcu):
            await mcu.begin(ctx)
            await mcu.write_once(ctx, CONTROL, RUN)
            await wait_for_fresh(ctx, mcu)
            # Read once, it's taken: not fresh again until the next window.
            assert not (await mcu.read_once(ctx, DATA)) & FRESH

        self.simulate_dut(testbench)

    def test_stops_with_run(self):
        async def testbench(ctx, mcu):
            await mcu.begin(ctx)
            await mcu.write_once(ctx, CONTROL, RUN)
            await wait_for_fresh(ctx, mcu)
            await mcu.write_once(ctx, CONTROL, 0)
            # Run clear: no more windows, however long.
            for _ in range(200):
                assert not (await mcu.read_once(ctx, DATA)) & FRESH

            # Set again: the first window is thrown away again, and the
            # count picks up where it held still, so the nibbles are right.
            await mcu.write_once(ctx, CONTROL, RUN)
            nibble, _ = await wait_for_fresh(ctx, mcu)
            assert nibble in NIBBLES

        self.simulate_dut(testbench)
