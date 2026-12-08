from amaranth import *
from amaranth.sim import *

from hicart.host.isviewer import ISViewer
from hicart.utils.sim import MultiProcessTestCase


# The console's side, as the PI bridge presents it: 16-bit accesses, each
# held until ack. A 32-bit io_write arrives as two, the high half first.

async def wb_access(ctx, dut, adr, *, data=None):
    ctx.set(dut.wb_bus.adr, adr)
    ctx.set(dut.wb_bus.sel, 0b11)
    ctx.set(dut.wb_bus.we, data is not None)
    ctx.set(dut.wb_bus.dat_w, data or 0)
    ctx.set(dut.wb_bus.cyc, 1)
    ctx.set(dut.wb_bus.stb, 1)
    while not ctx.get(dut.wb_bus.ack):
        await ctx.tick()
    result = ctx.get(dut.wb_bus.dat_r)
    ctx.set(dut.wb_bus.cyc, 0)
    ctx.set(dut.wb_bus.stb, 0)
    await ctx.tick()
    return result


async def io_write(ctx, dut, offset, value):
    await wb_access(ctx, dut, offset >> 1, data=(value >> 16) & 0xFFFF)
    await wb_access(ctx, dut, (offset >> 1) + 1, data=value & 0xFFFF)


async def io_read(ctx, dut, offset):
    hi = await wb_access(ctx, dut, offset >> 1)
    lo = await wb_access(ctx, dut, (offset >> 1) + 1)
    return (hi << 16) | lo


async def isviewer_write(ctx, dut, message):
    """What libdragon's isviewer_write does, for one message of at most 512
    bytes: the bytes as 32-bit big-endian words from 0x20, padded, then the
    length to 0x14."""
    padded = message + bytes(-len(message) % 4)
    for i in range(0, len(padded), 4):
        await io_write(ctx, dut, 0x20 + i, int.from_bytes(padded[i:i + 4], "big"))
    await io_write(ctx, dut, 0x14, len(message))


def collect(dut, received, *, every=1):
    """A reader on the stream, taking a byte at most every `every` cycles."""
    async def reader(ctx):
        while True:
            for _ in range(every - 1):
                await ctx.tick()
            # A byte changes hands on the edge where valid and ready are both
            # high, so look before the edge.
            ctx.set(dut.stream.ready, 1)
            valid, payload = ctx.get(dut.stream.valid), ctx.get(dut.stream.payload)
            await ctx.tick()
            if valid:
                received.append(payload)
            ctx.set(dut.stream.ready, 0)
    return reader


class TestISViewer(MultiProcessTestCase):

    def test_detect(self):
        # libdragon's isviewer_init: the inverted magic, then the magic, each
        # written and read back.
        dut = ISViewer()

        async def testbench(ctx):
            for value in (~0x12345678 & 0xFFFFFFFF, 0x12345678):
                await io_write(ctx, dut, 0x00, value)
                assert await io_read(ctx, dut, 0x00) == value

        with self.simulate(dut) as sim:
            sim.add_clock(1.0 / 80e6)
            sim.add_testbench(testbench)

    def test_messages(self):
        # Messages of every length mod 4 come out whole and in order, the
        # padding never sent.
        dut = ISViewer()
        messages = [b"hello, world!\n", b"abc", b"defgh", b"x" * 512, b"!"]
        received = []

        async def testbench(ctx):
            for message in messages:
                await isviewer_write(ctx, dut, message)
                for _ in range(4 * len(message) + 16):
                    await ctx.tick()
            assert bytes(received) == b"".join(messages)
            assert await io_read(ctx, dut, 0x04) == 0

        with self.simulate(dut) as sim:
            sim.add_clock(1.0 / 80e6)
            sim.add_testbench(testbench)
            sim.add_testbench(collect(dut, received), background=True)

    def test_drop(self):
        # With nothing reading, the first message waits in its bank and the
        # second is dropped and counted; once read, the first comes out whole.
        dut = ISViewer()

        async def testbench(ctx):
            await isviewer_write(ctx, dut, b"first\n")
            await isviewer_write(ctx, dut, b"second\n")
            assert await io_read(ctx, dut, 0x04) == 1

            received = []
            ctx.set(dut.stream.ready, 1)
            while len(received) < len(b"first\n"):
                valid, payload = ctx.get(dut.stream.valid), ctx.get(dut.stream.payload)
                await ctx.tick()
                if valid:
                    received.append(payload)
            ctx.set(dut.stream.ready, 0)
            assert bytes(received) == b"first\n"

        with self.simulate(dut) as sim:
            sim.add_clock(1.0 / 80e6)
            sim.add_testbench(testbench)

    def test_flat_out(self):
        # The sizing argument, as a test: the console writing as fast as it
        # possibly can, the FT245 draining at its own pace, and nothing dropped.
        #
        # The console: here every 16-bit access takes a few cycles, far faster
        # than the PI bus allows (an uncached 32-bit write is an address phase
        # plus two transfers, on the order of 2 us at the default timings:
        # ~160 cycles at 80 MHz). The FT245: a byte at most every 20 cycles,
        # slower than FT245Controller's write cycle (setup 8 + pulse 7) at
        # 80 MHz. If either side moves (a faster PI timing, a slower clock for
        # the FT245), this is the test that says whether the banks still keep up.
        dut = ISViewer()
        messages = [bytes([n]) * size for n, size in enumerate([512, 1, 7, 512, 300, 512, 2, 512])]
        received = []

        async def testbench(ctx):
            for message in messages:
                await isviewer_write(ctx, dut, message)
                # The console's pace, slowed to the PI bus's real rate: a
                # 512-byte message is 128 io_writes of ~160 cycles.
                for _ in range(160 * (len(message) // 4 + 1) - 4 * (len(message) // 4 + 1)):
                    await ctx.tick()
            while len(received) < sum(map(len, messages)):
                await ctx.tick()
            assert bytes(received) == b"".join(messages)
            assert await io_read(ctx, dut, 0x04) == 0

        with self.simulate(dut) as sim:
            sim.add_clock(1.0 / 80e6)
            sim.add_testbench(testbench)
            sim.add_testbench(collect(dut, received, every=20), background=True)
