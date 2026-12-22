from amaranth import *

from hicart.controller.eeprom import I2CEeprom, NullEeprom
from hicart.utils.sim import MultiProcessTestCase


CLK_FREQ = 40e6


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
        dut = NullEeprom()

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
            sim.add_clock(1.0 / CLK_FREQ)
            sim.add_testbench(testbench)


class DUT(Elaboratable):
    """The controller on an I2C bus with the EEPROM: each line is high
    unless someone pulls it low, as the pull-ups have it."""

    def __init__(self, *, bus_freq):
        self.ctrl = I2CEeprom(clk_freq=CLK_FREQ, bus_freq=bus_freq)
        self.command = self.ctrl.command

        self.scl = Signal()
        self.sda = Signal()
        self.eeprom_pulls_sda = Signal()

    def elaborate(self, platform):
        m = Module()
        m.submodules.ctrl = self.ctrl

        m.d.comb += [
            self.scl                .eq(~self.ctrl.bus.scl.oe),
            self.sda                .eq(~(self.ctrl.bus.sda.oe | self.eeprom_pulls_sda)),
            self.ctrl.bus.scl.i     .eq(self.scl),
            self.ctrl.bus.sda.i     .eq(self.sda),
        ]

        return m


class Start(Exception):
    """SDA fell while SCL was high: a START, beginning a conversation."""


class Stop(Exception):
    """SDA rose while SCL was high: a STOP, ending one."""


class AT24C02:
    """The EEPROM, as its datasheet tells a conversation: a START, its
    address, then either the bytes from where its pointer is (a read),
    or where to put the pointer and the bytes to store there (a write).
    It keeps 256 bytes, blank as 0xFF; what's written is stored at the
    STOP, as the chip begins its write cycle there, and a START instead
    abandons it.

    It can play absent (it never answers) or busy (it refuses its
    address, as while storing a byte)."""

    def __init__(self, dut, *, chip=0x50, present=True, busy=False):
        self.scl = dut.scl
        self.sda = dut.sda
        self.pull_sda = dut.eeprom_pulls_sda

        self.chip = chip
        self.present = present
        self.busy = busy
        self.memory = [0xFF] * 256
        self.pointer = 0
        self.written = {}       # address: byte, stored at the STOP

    async def run(self, ctx):
        """Listens for ever: each START begins a conversation."""
        await self.wait_for_start(ctx)
        while True:
            try:
                await self.conversation(ctx)
                await self.wait_for_start(ctx)
            except Start:
                self.written = {}                   # another conversation, at once
            except Stop:
                self.memory_store()
                await self.wait_for_start(ctx)

    async def conversation(self, ctx):
        address = await self.receive(ctx)
        if not self.answers(address):
            return                                  # no ack: the controller sees a nack
        await self.acknowledge(ctx)

        if address & 1:
            await self.send(ctx)                    # a read, from the pointer on
        else:
            self.pointer = await self.receive(ctx)  # a write: where first,
            await self.acknowledge(ctx)
            while True:                             # then what, until a STOP (or a
                byte = await self.receive(ctx)      # START, to read from there)
                self.written[self.pointer] = byte
                self.pointer = (self.pointer + 1) & 0xFF
                await self.acknowledge(ctx)

    def memory_store(self):
        for address, byte in self.written.items():
            self.memory[address] = byte
        self.written = {}

    def answers(self, address):
        return self.present and not self.busy and address >> 1 == self.chip

    async def wait_for_start(self, ctx):
        """Until SDA falls while SCL is high."""
        while True:
            await ctx.negedge(self.sda)
            if ctx.get(self.scl):
                return

    async def receive(self, ctx):
        """A byte from the controller, its top bit first."""
        byte = 0
        for _ in range(8):
            byte = (byte << 1) | await self.bit_in(ctx)
        return byte

    async def bit_in(self, ctx):
        """One bit: SDA as SCL rises. SDA holds while SCL is high; if it
        moves instead, that's a START or a STOP."""
        await ctx.posedge(self.scl)
        bit = ctx.get(self.sda)
        scl_fell, sda = await ctx.negedge(self.scl).changed(self.sda)
        if not scl_fell:
            raise Stop() if sda else Start()
        return bit

    async def acknowledge(self, ctx):
        """SDA pulled low for the ninth clock: "heard"."""
        ctx.set(self.pull_sda, 1)
        await ctx.posedge(self.scl)
        await ctx.negedge(self.scl)
        ctx.set(self.pull_sda, 0)

    async def send(self, ctx):
        """Bytes from the pointer on, for as long as the controller acks."""
        while True:
            byte = self.memory[self.pointer]
            for i in range(8):
                bit = (byte >> (7 - i)) & 1
                ctx.set(self.pull_sda, not bit)     # SDA changes while SCL is low
                await ctx.posedge(self.scl)
                await ctx.negedge(self.scl)
            ctx.set(self.pull_sda, 0)               # let go, for the controller's answer
            self.pointer = (self.pointer + 1) & 0xFF

            ack = await self.bit_in(ctx) == 0
            if not ack:
                return                              # "that's all"


class I2CEEPROMTest(MultiProcessTestCase):

    def simulate_with_eeprom(self, dut, eeprom, testbench):
        with self.simulate(dut) as sim:
            sim.add_clock(1.0 / CLK_FREQ)
            sim.add_testbench(eeprom.run, background=True)
            sim.add_testbench(testbench)

    # 1 MHz keeps the simulations short; one test runs at the real 100 kHz.

    def test_write_then_read(self):
        dut = DUT(bus_freq=1e6)
        eeprom = AT24C02(dut)

        async def testbench(ctx):
            _, _, nack = await run_command(ctx, dut.command, write=1, address=0x07,
                                           w_data=0x5A, timeout=100_000)
            assert not nack
            assert eeprom.memory[0x07] == 0x5A
            assert eeprom.memory[0x06] == 0xFF and eeprom.memory[0x08] == 0xFF

            _, r_data, nack = await run_command(ctx, dut.command, write=0, address=0x07,
                                                timeout=100_000)
            assert not nack
            assert r_data == 0x5A

        self.simulate_with_eeprom(dut, eeprom, testbench)

    def test_read_each_bit(self):
        dut = DUT(bus_freq=1e6)
        eeprom = AT24C02(dut)
        eeprom.memory[0x10] = 0b1010_0110
        eeprom.memory[0xFF] = 0b0101_1001

        async def testbench(ctx):
            for address, expected in ((0x10, 0b1010_0110), (0xFF, 0b0101_1001), (0x00, 0xFF)):
                _, r_data, nack = await run_command(ctx, dut.command, write=0,
                                                    address=address, timeout=100_000)
                assert not nack
                assert r_data == expected

        self.simulate_with_eeprom(dut, eeprom, testbench)

    def test_absent(self):
        dut = DUT(bus_freq=1e6)
        eeprom = AT24C02(dut, present=False)

        async def testbench(ctx):
            for write in (0, 1):
                _, _, nack = await run_command(ctx, dut.command, write=write, address=0x00,
                                               w_data=0x12, timeout=100_000)
                assert nack
            assert eeprom.memory[0x00] == 0xFF

        self.simulate_with_eeprom(dut, eeprom, testbench)

    def test_busy(self):
        # While storing a byte, the chip refuses its address.
        dut = DUT(bus_freq=1e6)
        eeprom = AT24C02(dut, busy=True)

        async def testbench(ctx):
            _, _, nack = await run_command(ctx, dut.command, write=0, address=0x00,
                                           timeout=100_000)
            assert nack

            eeprom.busy = False
            _, _, nack = await run_command(ctx, dut.command, write=0, address=0x00,
                                           timeout=100_000)
            assert not nack

        self.simulate_with_eeprom(dut, eeprom, testbench)

    def test_100khz(self):
        # At the real speed, SCL's period is 10 us: 400 cycles at 40 MHz.
        dut = DUT(bus_freq=100e3)
        eeprom = AT24C02(dut)
        eeprom.memory[0x42] = 0x99

        async def testbench(ctx):
            rises = []
            last = 1
            cycle = 0

            ctx.set(dut.command.start, 1)
            ctx.set(dut.command.address, 0x42)
            await ctx.tick()
            ctx.set(dut.command.start, 0)

            while not ctx.get(dut.command.done):
                scl = ctx.get(dut.scl)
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

        self.simulate_with_eeprom(dut, eeprom, testbench)
