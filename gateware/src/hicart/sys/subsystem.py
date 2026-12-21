from amaranth import *
from amaranth.lib import cdc, wiring
from amaranth.lib.wiring import In, Out, flipped

from hicart.controller import sd
from hicart.controller.eeprom import NullEEPROM
from hicart.n64.cart import CICSignature, CtlSignature
from hicart.sys.sd_buffer import SDBufferWriter
from hicart.n64.cic import CIC
from hicart.sys.console import ConsolePeripheral
from hicart.sys.eeprom import EEPROMPeripheral
from hicart.sys.mcu import MCU


class SysSubsystem(wiring.Component):
    cart_cic: Out(CICSignature)
    cart_ctl: Out(CtlSignature)

    sd_bus: Out(sd.BusSignature())

    def __init__(self, *, crossing):
        self.crossing = crossing
        super().__init__()

        # CIC

        self.cic = CIC()

        # SD

        sd_config = sd.ControllerConfig(clk_freq=40e6)
        self.sd_periph = sd.Peripheral(config=sd_config)
        self.sd_writer = SDBufferWriter(writer_bus=crossing.sd_buffer.writer_bus)

        # Console

        self.console = ConsolePeripheral()

        # EEPROM: none yet, on any board.

        self.eeprom = EEPROMPeripheral(NullEEPROM())

        # MCU

        self.mcu = MCU(csr_buses={
            "mailbox":   crossing.mailbox.sys_bus,
            "sd":        self.sd_periph.csr_bus,
            "sd_writer": self.sd_writer.csr_bus,
            "console":   self.console.csr_bus,
            "cic":       self.cic.csr_bus,
            "eeprom":    self.eeprom.csr_bus,
        })

    def elaborate(self, platform):
        m = Module()

        # The console's /RESET, in our clock, for the CIC and the MCU

        console_reset = Signal()
        m.submodules += cdc.FFSynchronizer(self.cart_ctl.reset, console_reset)

        # CIC

        m.submodules.cic = self.cic
        m.d.comb += self.cic.console_reset.eq(console_reset)

        wiring.connect(m, self.cic.bus, flipped(self.cart_cic))

        # SD Controller

        m.submodules.sd_periph = self.sd_periph
        m.submodules.sd_writer = self.sd_writer

        wiring.connect(m, self.sd_periph.sd_bus, flipped(self.sd_bus))

        wiring.connect(m, self.sd_periph.source, self.sd_writer.sink)
        wiring.connect(m, self.sd_writer.writer_bus, self.crossing.sd_buffer.writer_bus)

        # Console

        m.submodules.console = self.console
        m.d.comb += self.console.reset.eq(console_reset)

        # EEPROM

        m.submodules.eeprom = self.eeprom

        # MCU

        m.submodules.mcu = self.mcu

        return m
