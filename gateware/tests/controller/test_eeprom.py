from amaranth import *
from amaranth.sim import *

from hicart.controller.eeprom import NullEEPROM
from hicart.utils.sim import MultiProcessTestCase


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
