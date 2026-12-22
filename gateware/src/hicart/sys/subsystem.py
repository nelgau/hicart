from amaranth import *
from amaranth.lib import wiring
from amaranth.lib.wiring import In, Out, flipped

from hicart.controller import i2c, sd
from hicart.controller.eeprom import I2CEeprom, NullEeprom
from hicart.n64.cart import CICSignature
from hicart.sys.sd_buffer import SDBufferWriter
from hicart.n64.cic import CIC
from hicart.sys.console import ConsolePeripheral
from hicart.sys.eeprom import EepromPeripheral
from hicart.sys.mcu import MCU


class SysSubsystem(wiring.Component):

    def __init__(self, *, crossing, has_eeprom):
        self.crossing = crossing
        self.has_eeprom = has_eeprom

        # With an EEPROM, its lines go out to the board; without one, the
        # null backend answers every command with nack, and there's nothing
        # to connect (NOTES, "the EEPROM, in three pieces").
        members = {
            "cart_cic": Out(CICSignature()),
            "console_reset": In(1),
            "sd_bus": Out(sd.BusSignature()),
        }
        if has_eeprom:
            members["eeprom_bus"] = Out(i2c.BusSignature())

        super().__init__(members)

        # CIC

        self.cic = CIC()

        # SD

        sd_config = sd.ControllerConfig(clk_freq=40e6)
        self.sd_periph = sd.Peripheral(config=sd_config)
        self.sd_writer = SDBufferWriter(writer_bus=crossing.sd_buffer.writer_bus)

        # Console

        self.console = ConsolePeripheral()

        # EEPROM

        if has_eeprom:
            # 40 MHz: the cic domain's, assumed here as elsewhere (NOTES,
            # "detecting the wrong region").
            self.eeprom_backend = I2CEeprom(clk_freq=40e6)
        else:
            self.eeprom_backend = NullEeprom()

        self.eeprom = EepromPeripheral(self.eeprom_backend)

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

        # CIC

        m.submodules.cic = self.cic
        m.d.comb += self.cic.console_reset.eq(self.console_reset)

        wiring.connect(m, self.cic.bus, flipped(self.cart_cic))

        # SD Controller

        m.submodules.sd_periph = self.sd_periph
        m.submodules.sd_writer = self.sd_writer

        wiring.connect(m, self.sd_periph.sd_bus, flipped(self.sd_bus))

        wiring.connect(m, self.sd_periph.source, self.sd_writer.sink)
        wiring.connect(m, self.sd_writer.writer_bus, self.crossing.sd_buffer.writer_bus)

        # Console

        m.submodules.console = self.console
        m.d.comb += self.console.reset.eq(self.console_reset)

        # EEPROM

        m.submodules.eeprom = self.eeprom

        if self.has_eeprom:
            wiring.connect(m, flipped(self.eeprom_bus), self.eeprom_backend.bus)

        # MCU

        m.submodules.mcu = self.mcu

        return m
