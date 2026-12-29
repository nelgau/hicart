from amaranth import *
from amaranth.lib import cdc, wiring
from amaranth.lib.wiring import In
from amaranth_soc import csr

from hicart.soc import csr_ext


__all__ = ["EntropyPeripheral"]


class EntropyPeripheral(wiring.Component):
    """Randomness for the seed, as the MCU sees it (PLAN, "A seed for each
    power-on"): set run, then each window brings a fresh nibble in data;
    clear run when done. Two clocks: `sync`, the MCU's, which times the
    windows, and `osc`, the ECP5's own free-running oscillator (platform/
    base.py), which isn't locked to it and wanders.

    While run is set, a counter counts osc's cycles. At the end of each
    window of the MCU's clock, the count since the last window's end is
    taken, and its low 4 bits kept: those are as fair as coins, and one
    window's tell nothing of the next (gateware/experiments/trng/README.md,
    "The ECP5's own oscillator"). The count is only 8 bits, which is all
    the low bits need, so it keeps up with osc easily.

    The counter holds still while run is clear, and the first window after
    run is set is thrown away: it started partway through.
    """

    csr_bus: In(csr.Signature(addr_width=8, data_width=8))

    # A window: 2^16 ticks of the MCU's 40 MHz, 1.6 ms. The bench measured
    # fair bits at 1.4 ms.
    WINDOW_BITS = 16
    COUNT_BITS = 8
    NIBBLE_BITS = 4

    class Control(csr.Register, access="rw"):
        def __init__(self):
            super().__init__({
                "run":      csr.Field(csr.action.RW, unsigned(1)),
                "_0":       csr.Field(csr.action.ResR0W0, unsigned(7)),
            })

    class Data(csr.Register, access="r"):
        """Reading it takes the nibble: fresh clears until the next window."""
        def __init__(self):
            super().__init__({
                "nibble":   csr.Field(csr.action.R, unsigned(4)),
                "_0":       csr.Field(csr.action.ResR0W0, unsigned(3)),
                "fresh":    csr.Field(csr.action.R, unsigned(1)),
            })

    def __init__(self, *, window_bits=WINDOW_BITS):
        self.window_bits = window_bits

        # A word apart, so that the MCU's 32-bit accesses touch one each.
        regs = csr.Builder(addr_width=8, data_width=8)
        self._control_reg = regs.add("control", self.Control(), offset=0x00)
        self._data_reg    = regs.add("data",    self.Data(),    offset=0x04)

        self._bridge = csr_ext.Bridge(regs.as_memory_map(), byteorder="little")

        super().__init__()
        self.csr_bus.memory_map = self._bridge.bus.memory_map

    def elaborate(self, platform):
        m = Module()

        m.submodules.bridge = self._bridge
        wiring.connect(m, wiring.flipped(self.csr_bus), self._bridge.bus)

        run = self._control_reg.f.run.data

        # In osc: count its cycles while run is set, in Gray code, so the
        # MCU's clock can take it whenever and get this count or the next,
        # never a mix of the two.
        run_osc = Signal()
        m.submodules.run_cdc = cdc.FFSynchronizer(run, run_osc, o_domain="osc")

        count = Signal(self.COUNT_BITS)
        gray  = Signal(self.COUNT_BITS)
        with m.If(run_osc):
            m.d.osc += [
                count.eq(count + 1),
                gray.eq((count + 1) ^ ((count + 1) >> 1)),
            ]

        # In the MCU's clock: the count, synchronized, back to binary.
        gray_sync = Signal(self.COUNT_BITS)
        m.submodules.gray_cdc = cdc.FFSynchronizer(gray, gray_sync, o_domain="sync")
        binary = Signal(self.COUNT_BITS)
        for i in reversed(range(self.COUNT_BITS)):
            higher = binary[i + 1] if i + 1 < self.COUNT_BITS else 0
            m.d.comb += binary[i].eq(gray_sync[i] ^ higher)

        # Each window: what osc counted since the last window's end.
        window = Signal(self.window_bits)
        last   = Signal(self.COUNT_BITS)
        primed = Signal()           # run was set for the whole window
        nibble = Signal(self.NIBBLE_BITS)
        fresh  = Signal()

        m.d.sync += window.eq(window + 1)

        with m.If(self._data_reg.f.fresh.r_stb):
            m.d.sync += fresh.eq(0)

        with m.If(window == 0):
            m.d.sync += [
                last.eq(binary),
                primed.eq(run),
            ]
            with m.If(primed & run):
                m.d.sync += [
                    nibble.eq((binary - last)[:self.NIBBLE_BITS]),
                    fresh.eq(1),
                ]

        with m.If(~run):
            m.d.sync += primed.eq(0)

        m.d.comb += [
            self._data_reg.f.nibble.r_data.eq(nibble),
            self._data_reg.f.fresh.r_data.eq(fresh),
        ]

        return m
