from amaranth import *
from amaranth.lib import wiring
from amaranth.lib.wiring import In
from amaranth_soc import csr

from hicart.controller.eeprom import CommandSignature
from hicart.soc import csr_ext


__all__ = ["EEPROMPeripheral"]


class EEPROMPeripheral(wiring.Component):
    """The EEPROM as the MCU sees it: set the address (and the data, to
    write), start a command, wait for busy to clear, then read nack and
    r_data. The bytes come from its backend, a real EEPROM or none at all
    (NOTES, "the EEPROM, in three pieces").
    """

    csr_bus: In(csr.Signature(addr_width=8, data_width=8))

    class Command(csr.Register, access="w"):
        def __init__(self):
            super().__init__({
                "start":    csr.Field(csr.action.W, unsigned(1)),
                "write":    csr.Field(csr.action.W, unsigned(1)),
                "_0":       csr.Field(csr.action.W, unsigned(6)),
            })

    class Status(csr.Register, access="r"):
        def __init__(self):
            super().__init__({
                "busy":     csr.Field(csr.action.R, unsigned(1)),
                "nack":     csr.Field(csr.action.R, unsigned(1)),
                "_0":       csr.Field(csr.action.R, unsigned(6)),
            })

    def __init__(self, backend):
        self.backend = backend

        # A word apart, so that the MCU's 32-bit accesses touch one each.
        regs = csr.Builder(addr_width=8, data_width=8)
        self._address_reg = regs.add("address", csr.Register(csr.Field(csr.action.RW, unsigned(8)), access="rw"), offset=0x00)
        self._w_data_reg  = regs.add("w_data",  csr.Register(csr.Field(csr.action.RW, unsigned(8)), access="rw"), offset=0x04)
        self._r_data_reg  = regs.add("r_data",  csr.Register(csr.Field(csr.action.R,  unsigned(8)), access="r"),  offset=0x08)
        self._command_reg = regs.add("command", self.Command(),                                                  offset=0x0C)
        self._status_reg  = regs.add("status",  self.Status(),                                                   offset=0x10)

        self._bridge = csr_ext.Bridge(regs.as_memory_map(), byteorder="little")

        super().__init__()
        self.csr_bus.memory_map = self._bridge.bus.memory_map

    def elaborate(self, platform):
        m = Module()

        m.submodules.bridge = self._bridge
        wiring.connect(m, wiring.flipped(self.csr_bus), self._bridge.bus)

        m.submodules.backend = self.backend
        command = CommandSignature().create()
        wiring.connect(m, command, self.backend.command)

        busy   = Signal()
        r_data = Signal(8)
        nack   = Signal()

        # A start while busy is ignored: the contract allows one command at a time.
        start = self._command_reg.f.start.w_stb & self._command_reg.f.start.w_data & ~busy

        m.d.comb += [
            command.start   .eq( start                              ),
            command.write   .eq( self._command_reg.f.write.w_data   ),
            command.address .eq( self._address_reg.f.data           ),
            command.w_data  .eq( self._w_data_reg.f.data            ),
        ]

        with m.If(start):
            m.d.sync += busy.eq(1)
        with m.If(command.done):
            m.d.sync += [
                busy    .eq( 0                  ),
                r_data  .eq( command.r_data     ),
                nack    .eq( command.nack       ),
            ]

        m.d.comb += [
            self._r_data_reg.f.r_data   .eq( r_data ),
            self._status_reg.f.busy.r_data  .eq( busy   ),
            self._status_reg.f.nack.r_data  .eq( nack   ),
        ]

        return m
