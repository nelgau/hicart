from amaranth import *
from amaranth.lib import wiring
from amaranth.lib.wiring import In, flipped
from amaranth_soc import wishbone
from amaranth_soc.csr.wishbone import WishboneCSRBridge

from hicart.controller.eeprom import CommandSignature, NullEeprom
from hicart.soc.wishbone import WishboneClassicDriver
from hicart.sys.eeprom import EepromPeripheral
from hicart.utils.sim import MultiProcessTestCase


# Word addresses on the 32-bit bus.
ADDRESS, W_DATA, R_DATA, COMMAND, STATUS = range(5)

START = 1 << 0
WRITE = 1 << 1

BUSY = 1 << 0
NACK = 1 << 1


class FakeEEPROM(wiring.Component):
    """A backend the testbench plays by hand."""
    command: In(CommandSignature())

    def elaborate(self, platform):
        return Module()


class DUT(wiring.Component):
    def __init__(self, backend):
        self.eeprom = EepromPeripheral(backend)
        self.bridge = WishboneCSRBridge(self.eeprom.csr_bus, data_width=32)
        super().__init__({
            "bus": In(wishbone.Signature(addr_width=self.bridge.wb_bus.addr_width,
                                         data_width=32, granularity=8)),
        })

    def elaborate(self, platform):
        m = Module()
        m.submodules.eeprom = self.eeprom
        m.submodules.bridge = self.bridge
        wiring.connect(m, flipped(self.bus), self.bridge.wb_bus)
        return m


async def wait_until_idle(ctx, mcu, timeout=100):
    for _ in range(timeout):
        status = await mcu.read_once(ctx, STATUS)
        if not status & BUSY:
            return status
    raise AssertionError("still busy")


class EEPROMPeripheralTest(MultiProcessTestCase):

    def test_null(self):
        dut = DUT(NullEeprom())
        mcu = WishboneClassicDriver(dut.bus)

        async def testbench(ctx):
            await mcu.begin(ctx)

            assert await mcu.read_once(ctx, STATUS) == 0

            for command in (START, START | WRITE):
                await mcu.write_once(ctx, ADDRESS, 0x10)
                await mcu.write_once(ctx, COMMAND, command)
                assert (await wait_until_idle(ctx, mcu)) & NACK

        with self.simulate(dut) as sim:
            sim.add_clock(1.0 / 40e6)
            sim.add_testbench(testbench)

    def test_slow_backend(self):
        backend = FakeEEPROM()
        dut = DUT(backend)
        mcu = WishboneClassicDriver(dut.bus)
        seen = []

        async def eeprom(ctx):
            # Answers each command 20 cycles late: a read gives 0xA5, a write is kept.
            command = backend.command
            while True:
                await ctx.tick()
                if not ctx.get(command.start):
                    continue
                seen.append((ctx.get(command.write), ctx.get(command.address), ctx.get(command.w_data)))
                for _ in range(20):
                    await ctx.tick()
                    # The contract: no start before done.
                    assert not ctx.get(command.start)
                ctx.set(command.r_data, 0xA5)
                ctx.set(command.nack, 0)
                ctx.set(command.done, 1)
                await ctx.tick()
                ctx.set(command.done, 0)
                ctx.set(command.r_data, 0)

        async def testbench(ctx):
            await mcu.begin(ctx)

            # A write: the backend sees what was set, in the start cycle.
            await mcu.write_once(ctx, ADDRESS, 0x07)
            await mcu.write_once(ctx, W_DATA, 0x5A)
            await mcu.write_once(ctx, COMMAND, START | WRITE)
            assert (await mcu.read_once(ctx, STATUS)) & BUSY

            # A second start while busy is ignored.
            await mcu.write_once(ctx, COMMAND, START)

            status = await wait_until_idle(ctx, mcu)
            assert not status & NACK
            assert seen == [(1, 0x07, 0x5A)]

            # A read: r_data is kept after done.
            await mcu.write_once(ctx, ADDRESS, 0x08)
            await mcu.write_once(ctx, COMMAND, START)
            await wait_until_idle(ctx, mcu)
            assert seen[-1][:2] == (0, 0x08)
            await ctx.tick().repeat(10)
            assert await mcu.read_once(ctx, R_DATA) == 0xA5

            # Writing 0 to start does nothing.
            await mcu.write_once(ctx, COMMAND, 0)
            await ctx.tick().repeat(30)
            assert len(seen) == 2

        with self.simulate(dut) as sim:
            sim.add_clock(1.0 / 40e6)
            sim.add_testbench(eeprom, background=True)
            sim.add_testbench(testbench)
