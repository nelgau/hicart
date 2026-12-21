from amaranth import *
from amaranth.sim import *

from hicart.controller.eeprom import I2CEEPROM, NullEEPROM
from hicart.utils.sim import MultiProcessTestCase

from .eeprom_model import EEPROMModel, attach


async def run_command(ctx, command, *, write, address, w_data=0, timeout=1000):
    """Send one command, as the contract says, and return (cycles, r_data, nack)."""
    ctx.set(command.start, 1)
    ctx.set(command.write, write)
    ctx.set(command.address, address)
    ctx.set(command.w_data, w_data)
    await ctx.tick()
    ctx.set(command.start, 0)

    for cycles in range(1, timeout + 1):
        if ctx.get(command.done):
            r_data, nack = ctx.get(command.r_data), ctx.get(command.nack)
            await ctx.tick()
            # done is a single cycle.
            assert not ctx.get(command.done)
            return cycles, r_data, nack
        await ctx.tick()

    raise AssertionError("no done")


class NullEEPROMTest(MultiProcessTestCase):

    def test_nack_at_once(self):
        dut = NullEEPROM()

        async def testbench(ctx):
            assert not ctx.get(dut.command.done)

            for write in (0, 1):
                cycles, _, nack = await run_command(ctx, dut.command,
                                                    write=write, address=0x12, w_data=0x34)
                assert cycles == 1
                assert nack

            # Nothing without a start.
            for _ in range(10):
                await ctx.tick()
                assert not ctx.get(dut.command.done)

        with self.simulate(dut) as sim:
            sim.add_clock(1.0 / 40e6)
            sim.add_testbench(testbench)


class I2CEEPROMTest(MultiProcessTestCase):

    def run_with(self, model, testbench, *, bus_freq=1e6):
        # 1 MHz keeps the simulations short; one test runs at the real 100 kHz.
        dut = I2CEEPROM(clk_freq=40e6, bus_freq=bus_freq)

        async def eeprom(ctx):
            await attach(ctx, dut.bus, model)

        async def bench(ctx):
            await testbench(ctx, dut)

        with self.simulate(dut) as sim:
            sim.add_clock(1.0 / 40e6)
            sim.add_testbench(eeprom, background=True)
            sim.add_testbench(bench)

    def test_write_then_read(self):
        model = EEPROMModel()

        async def testbench(ctx, dut):
            _, _, nack = await run_command(ctx, dut.command, write=1, address=0x07,
                                           w_data=0x5A, timeout=100_000)
            assert not nack
            assert model.memory[0x07] == 0x5A
            assert model.memory[0x06] == 0xFF and model.memory[0x08] == 0xFF

            _, r_data, nack = await run_command(ctx, dut.command, write=0, address=0x07,
                                                timeout=100_000)
            assert not nack
            assert r_data == 0x5A

        self.run_with(model, testbench)

    def test_read_each_bit(self):
        model = EEPROMModel()
        model.memory[0x10] = 0b1010_0110
        model.memory[0xFF] = 0b0101_1001

        async def testbench(ctx, dut):
            for address, expected in ((0x10, 0b1010_0110), (0xFF, 0b0101_1001), (0x00, 0xFF)):
                _, r_data, nack = await run_command(ctx, dut.command, write=0,
                                                    address=address, timeout=100_000)
                assert not nack
                assert r_data == expected

        self.run_with(model, testbench)

    def test_absent(self):
        model = EEPROMModel(present=False)

        async def testbench(ctx, dut):
            for write in (0, 1):
                _, _, nack = await run_command(ctx, dut.command, write=write, address=0x00,
                                               w_data=0x12, timeout=100_000)
                assert nack
            assert model.memory[0x00] == 0xFF

        self.run_with(model, testbench)

    def test_busy(self):
        # While storing a byte, the chip refuses its address.
        model = EEPROMModel(busy=True)

        async def testbench(ctx, dut):
            _, _, nack = await run_command(ctx, dut.command, write=0, address=0x00,
                                           timeout=100_000)
            assert nack

            model.busy = False
            _, _, nack = await run_command(ctx, dut.command, write=0, address=0x00,
                                           timeout=100_000)
            assert not nack

        self.run_with(model, testbench)

    def test_100khz(self):
        # At the real speed, SCL's period is 10 us: 400 cycles at 40 MHz.
        model = EEPROMModel()
        model.memory[0x42] = 0x99

        async def testbench(ctx, dut):
            rises = []
            last = 1
            cycle = 0

            ctx.set(dut.command.start, 1)
            ctx.set(dut.command.address, 0x42)
            await ctx.tick()
            ctx.set(dut.command.start, 0)

            while not ctx.get(dut.command.done):
                scl = 0 if ctx.get(dut.bus.scl.oe) else 1
                if scl and not last:
                    rises.append(cycle)
                last = scl
                cycle += 1
                await ctx.tick()

            assert ctx.get(dut.command.r_data) == 0x99
            assert not ctx.get(dut.command.nack)

            # Within a byte, rises come one period apart.
            periods = [b - a for a, b in zip(rises, rises[1:])]
            assert periods.count(400) >= 30, periods

        self.run_with(model, testbench, bus_freq=100e3)
