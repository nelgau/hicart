from enum import IntEnum

from amaranth import *
from amaranth.lib import cdc, wiring
from amaranth.lib.wiring import In, Out, flipped
from amaranth_soc import csr

from hicart.n64.cart import CICSignature
from hicart.soc import csr_ext
from hicart.soc.cpu_block import CpuBlock, CpuBlockConfig


class CIC(wiring.Component):
    """The CIC: a small processor running the CIC's firmware, and the
    controls the MCU uses to run it (NOTES, "the MCU in charge of the CIC").

    The processor is held while run is 0, or while the console holds
    /RESET. Held, it is in reset, and starts from its first instruction
    when let go. The controls are never reset by the hold.

    If the console stops clocking while the CIC writes the seed, the
    region was wrong: region_failed latches until the MCU clears it
    (NOTES, "detecting the wrong region").
    """

    # Cycles at 40 MHz, the cic domain's (NOTES, "detecting the wrong region").
    SEED_TIMEOUT = int(5e-3 * 40e6)

    bus: Out(CICSignature())
    csr_bus: In(csr.Signature(addr_width=8, data_width=8))
    console_reset: In(1)

    # Seen by the MCU.

    class Control(csr.Register, access="rw"):
        def __init__(self):
            super().__init__({
                "run":              csr.Field(csr.action.RW,   unsigned(1)),
                "region":           csr.Field(csr.action.RW,   unsigned(1)),
                "region_failed":    csr.Field(csr.action.RW1C, unsigned(1)),
                "_0":               csr.Field(csr.action.R,    unsigned(5)),
            })

    # Seen by the CIC's processor.

    class Pins(csr.Register, access="r"):
        def __init__(self):
            super().__init__({
                "dclk":     csr.Field(csr.action.R, unsigned(1)),
                "data":     csr.Field(csr.action.R, unsigned(1)),
                "region":   csr.Field(csr.action.R, unsigned(1)),
                "_0":       csr.Field(csr.action.R, unsigned(5)),
            })

    class Drive(csr.Register, access="rw"):
        def __init__(self):
            super().__init__({
                "low":      csr.Field(csr.action.RW, unsigned(1)),
                "_0":       csr.Field(csr.action.R, unsigned(7)),
            })

    class Phase(csr.Register, access="rw"):
        def __init__(self):
            super().__init__({
                "seed":     csr.Field(csr.action.RW, unsigned(1)),
                "_0":       csr.Field(csr.action.R, unsigned(7)),
            })

    def __init__(self, *, seed_timeout=SEED_TIMEOUT):
        self.seed_timeout = seed_timeout

        regs = csr.Builder(addr_width=8, data_width=8)
        self._control_reg = regs.add("control", self.Control())
        self._bridge = csr_ext.Bridge(regs.as_memory_map(), byteorder="little")

        super().__init__()
        self.csr_bus.memory_map = self._bridge.bus.memory_map

        io_regs = csr.Builder(addr_width=8, data_width=8)
        self._pins_reg  = io_regs.add("pins",  self.Pins())
        self._drive_reg = io_regs.add("drive", self.Drive())
        self._phase_reg = io_regs.add("phase", self.Phase())
        self._io_bridge = csr_ext.Bridge(io_regs.as_memory_map(), byteorder="little")

        cpu_config = CpuBlockConfig(rom_size=0x1000, ram_size=0x1000)
        cpu_config.add_csr(self._io_bridge.bus, name="io", addr=0xC000_0000)

        self.cpu = CpuBlock(cpu_config)

    def elaborate(self, platform):
        m = Module()

        # Controls

        m.submodules.bridge = self._bridge
        wiring.connect(m, flipped(self.csr_bus), self._bridge.bus)

        run    = self._control_reg.f.run.data
        region = self._control_reg.f.region.data

        hold = Signal()
        m.d.comb += hold.eq(~run | self.console_reset)

        # Pins

        dclk = Signal()
        data = Signal()
        m.submodules += [
            cdc.FFSynchronizer(self.bus.dclk,   dclk),
            cdc.FFSynchronizer(self.bus.data.i, data),
        ]

        m.submodules.io_bridge = ResetInserter(hold)(self._io_bridge)

        m.d.comb += [
            self._pins_reg.f.dclk.r_data    .eq( dclk                       ),
            self._pins_reg.f.data.r_data    .eq( data                       ),
            self._pins_reg.f.region.r_data  .eq( region                     ),
            # The line is pulled high: the CIC only ever pulls it low.
            self.bus.data.o                 .eq( 0                          ),
            self.bus.data.oe                .eq( self._drive_reg.f.low.data ),
        ]

        # The seed's timer

        seed_timer = Signal(range(self.seed_timeout + 1), init=self.seed_timeout)

        # It runs out once per seed: the news is given once, so that the MCU,
        # having cleared it, doesn't hear it again during the same stall.
        with m.If(~self._phase_reg.f.seed.data):
            m.d.sync += seed_timer.eq(self.seed_timeout)
        with m.Elif(seed_timer != 0):
            m.d.sync += seed_timer.eq(seed_timer - 1)
            with m.If(seed_timer == 1):
                m.d.comb += self._control_reg.f.region_failed.set.eq(1)

        # CPU

        m.submodules.cpu = ResetInserter(hold)(self.cpu)

        with open("../firmware/cic/build/cic.bin", "rb") as f:
            self.cpu.firmware = f.read()

        return m


class CICDriver:
    """The console's side of the CIC bus, timed like the real PIF.

    The timings are measured from the NTSC boot in
    tests/captures/cic-ntsc-on-ntsc. The driver must never be stricter
    than the console: where the PIF waits much longer than a simulation
    can afford (tens of milliseconds), the wait is shortened, but never
    below SHORTENED, the PIF's longest short pause, and the real value is
    noted beside it.
    """

    class Command(IntEnum):
        COMPARE = 0
        DIE = 1
        CIC6105 = 2
        RESET = 3

    # A bit the CIC sends: the PIF holds the clock low, then samples.
    READ_LOW         = 16.4e-6
    READ_HIGH        = 20.5e-6
    # A bit the PIF sends: data with the clock's fall, released after the rise.
    WRITE_LOW        = 14.3e-6
    WRITE_RELEASE    = 0.6e-6
    WRITE_HIGH       = 19.5e-6
    # The extra pause between nibbles.
    READ_NIBBLE_GAP  = 10.2e-6
    WRITE_NIBBLE_GAP = 7.2e-6

    # Pauses between the boot's phases.
    SHORTENED        = 0.6e-3
    START            = SHORTENED    # real: ~300 ms from power-on
    AFTER_HELLO      = 0.5e-3
    BEFORE_CHECKSUM  = SHORTENED    # real: 184 ms
    AFTER_IGNORED    = 0.61e-3
    BEFORE_INITIAL   = 0.54e-3
    BEFORE_COMMAND   = SHORTENED    # real: 91 ms
    BEFORE_COMPARE   = SHORTENED    # real: 6.2 ms

    def __init__(self, bus, reset_signal):
        self.bus = bus
        self.reset_signal = reset_signal

    async def begin(self, ctx):
        ctx.set(self.reset_signal, 0)
        ctx.set(self.bus.dclk, 1)
        ctx.set(self.bus.data.i, 1)

    async def reset_device(self, ctx):
        ctx.set(self.reset_signal, 1)
        await ctx.delay(20e-6)
        ctx.set(self.reset_signal, 0)

    async def receive_hello(self, ctx):
        await ctx.delay(self.START)
        return await self._read_nibble(ctx)

    async def receive_preamble(self, ctx):
        hello = await self.receive_hello(ctx)

        await ctx.delay(self.AFTER_HELLO)
        seed  = await self._read_nibbles(ctx, 6)

        await ctx.delay(self.BEFORE_CHECKSUM)
        _ = await self._read_bit(ctx) # ignored

        await ctx.delay(self.AFTER_IGNORED)
        checksum = await self._read_nibbles(ctx, 16)

        return (hello, seed, checksum)

    async def send_initial_values(self, ctx, n1, n2):
        await ctx.delay(self.BEFORE_INITIAL)
        await self._write_nibble(ctx, n1)
        await self._write_nibble(ctx, n2)

    async def send_command(self, ctx, command):
        await ctx.delay(self.BEFORE_COMMAND)
        await self._write_bit(ctx, command.value & 0x2)
        await self._write_bit(ctx, command.value & 0x1)

    async def exchange_for_compare(self, ctx, out_bits):
        await ctx.delay(self.BEFORE_COMPARE)
        in_bits = []
        for out_bit in out_bits:
            await self._write_bit(ctx, out_bit)
            in_bit = await self._read_bit(ctx)
            in_bits.append(in_bit)
        return in_bits

    async def _read_bit(self, ctx):
        ctx.set(self.bus.dclk, 0)
        await ctx.delay(self.READ_LOW)

        # As the signal is pulled high externally, the bit is low if oe & ~o.
        bit = ctx.get(~self.bus.data.oe | self.bus.data.o)

        ctx.set(self.bus.dclk, 1)
        await ctx.delay(self.READ_HIGH)

        return bit

    async def _read_nibble(self, ctx):
        nibble = 0
        for _ in range(4):
            nibble <<= 1
            nibble |= await self._read_bit(ctx)

        await ctx.delay(self.READ_NIBBLE_GAP)

        return nibble

    async def _read_nibbles(self, ctx, length):
        nibbles = []
        for _ in range(length):
            nibble = await self._read_nibble(ctx)
            nibbles.append(nibble)
        return nibbles

    async def _write_bit(self, ctx, bit):
        if bit == 0:
            ctx.set(self.bus.data.i, 0)

        ctx.set(self.bus.dclk, 0)
        await ctx.delay(self.WRITE_LOW)

        ctx.set(self.bus.dclk, 1)
        await ctx.delay(self.WRITE_RELEASE)

        ctx.set(self.bus.data.i, 1)
        await ctx.delay(self.WRITE_HIGH - self.WRITE_RELEASE)

    async def _write_nibble(self, ctx, nibble):
        await self._write_bit(ctx, nibble & 0x8)
        await self._write_bit(ctx, nibble & 0x4)
        await self._write_bit(ctx, nibble & 0x2)
        await self._write_bit(ctx, nibble & 0x1)
        await ctx.delay(self.WRITE_NIBBLE_GAP)
