from amaranth import *
from amaranth.lib import wiring
from amaranth.lib.wiring import In, flipped
from amaranth_soc import csr

from hicart.soc import csr_ext


__all__ = ["ConsolePeripheral"]


class ConsolePeripheral(wiring.Component):
    """What the MCU can see of the console: for now, whether it holds the
    cartridge in reset (NOTES, "the MCU in charge of the CIC")."""

    csr_bus: In(csr.Signature(addr_width=8, data_width=8))
    reset: In(1)

    class Status(csr.Register, access="r"):
        def __init__(self):
            super().__init__({
                "reset":    csr.Field(csr.action.R, unsigned(1)),
                "_0":       csr.Field(csr.action.R, unsigned(7)),
            })

    def __init__(self):
        regs = csr.Builder(addr_width=8, data_width=8)
        self._status_reg = regs.add("status", self.Status())

        self._bridge = csr_ext.Bridge(regs.as_memory_map(), byteorder="little")

        super().__init__()
        self.csr_bus.memory_map = self._bridge.bus.memory_map

    def elaborate(self, platform):
        m = Module()

        m.submodules.bridge = self._bridge
        wiring.connect(m, flipped(self.csr_bus), self._bridge.bus)

        m.d.comb += self._status_reg.f.reset.r_data.eq(self.reset)

        return m
